"""
Five-Agent Workflow implementation using LangGraph:
1. Planner Agent: Identifies which corpus documents the question is about and writes search queries
   (LLM-written when Gemini is available, rule-based otherwise).
2. Retrieval Agent: Runs hybrid search for every query - BM25, dense embeddings and small-to-big
   parent-document matching, fused with RRF - globally and restricted to the target documents,
   and decides whether the evidence is sufficient to answer.
3. Analysis Agent: Extracts hazard ratios, 95% CIs and P values from the retrieved text.
4. Final Answer Agent: Compresses each passage to its relevant sentences, then writes an answer
   that cites the numbered source passages [S1], [S2], ...
5. Verification Agent: Checks every number and citation in that answer against the retrieved
   passages and flags anything it cannot find.
"""

import json
import re
from typing import Any, Dict, List, Optional

from langgraph.graph import StateGraph, END

from backend.app.agents.state import ClinicalTrialState
from backend.app.agents.tool_agent import run_tool_agent
from backend.app.agents.tools import CALCULATOR_TOOLS, build_search_tool
from backend.app.core.config import settings
from backend.app.core.evidence import (
    citation_segments, extract_numeric_claims, extract_stat_groups, extract_statistics, find_claim_source,
    find_group_source, normalize_citations,
)
from backend.app.core.logging import get_logger
from backend.app.core.llm_client import ClinicalLLMClient
from backend.app.ingestion.advanced_retrievers import ContextualCompressionRetriever, HybridRetriever
from backend.app.ingestion.vector_store import ClinicalVectorStore

logger = get_logger("workflow")

# Shared singletons to conserve memory and avoid re-loading embedding model repeatedly
_vector_store: ClinicalVectorStore = None
_llm_client: ClinicalLLMClient = None
_hybrid_retriever: HybridRetriever = None
_corpus_doc_names: List[str] = None


def get_vector_store() -> ClinicalVectorStore:
    global _vector_store
    if _vector_store is None:
        _vector_store = ClinicalVectorStore()
    return _vector_store


def get_llm_client() -> ClinicalLLMClient:
    global _llm_client
    if _llm_client is None:
        _llm_client = ClinicalLLMClient()
    return _llm_client


def get_hybrid_retriever() -> HybridRetriever:
    """BM25 + dense + parent-document (small-to-big) retriever over every chunk in the store."""
    global _hybrid_retriever
    if _hybrid_retriever is None:
        vs = get_vector_store()
        _hybrid_retriever = HybridRetriever(vs, vs.get_all_chunks(), use_parent_retriever=True)
    return _hybrid_retriever


def get_corpus_doc_names() -> List[str]:
    """Distinct document names stored in the vector store."""
    global _corpus_doc_names
    if _corpus_doc_names is None:
        _corpus_doc_names = sorted({c.doc_name for c in get_hybrid_retriever().chunks if c.doc_name})
    return _corpus_doc_names


# Topics covered by the corpus. Aliases are matched as whole words in the question;
# doc_keywords select the matching documents by name.
CORPUS_TOPICS = [
    {
        "label": "Semaglutide (SUSTAIN-6)",
        "aliases": ["semaglutide", "sustain-6", "sustain 6", "sustain", "ozempic", "pioneer 6"],
        "doc_keywords": ["semaglutide"],
        "query": "semaglutide SUSTAIN-6 cardiovascular outcomes hazard ratio",
    },
    {
        "label": "Liraglutide (LEADER)",
        "aliases": ["liraglutide", "leader", "victoza"],
        "doc_keywords": ["liraglutide"],
        "query": "liraglutide LEADER cardiovascular death MACE hazard ratio",
    },
    {
        "label": "Dapagliflozin (DECLARE-TIMI 58)",
        "aliases": ["dapagliflozin", "declare", "declare-timi", "farxiga"],
        "doc_keywords": ["dapagliflozin"],
        "query": "dapagliflozin DECLARE-TIMI 58 cardiovascular death heart failure hospitalization",
    },
    {
        "label": "GRADE (Glycemia Reduction)",
        "aliases": ["grade", "glimepiride", "sitagliptin", "glargine", "glycemia reduction"],
        "doc_keywords": ["glycemia reduction"],
        "query": "GRADE glycemia reduction glargine glimepiride liraglutide sitagliptin HbA1c",
    },
    {
        "label": "ADA Standards of Care 2026",
        "aliases": ["ada", "guideline", "guidelines", "standards of care", "recommend", "recommendation",
                    "recommendations", "recommended"],
        "doc_keywords": ["ada standards"],
        "query": "ADA Standards of Care recommendation",
    },
    {
        "label": "Obesity",
        "aliases": ["obesity", "obese", "bmi", "body mass index", "body-mass index"],
        "doc_keywords": ["obesity"],
        "query": "obesity body mass index cardiovascular renal outcomes",
    },
    {
        "label": "Primary Prevention",
        # The paper's own terms: a "multiple risk factors" (MRF) cohort without established ASCVD.
        "aliases": ["primary prevention", "primary-prevention", "multiple risk factors", "multiple risk factor", "mrf",
                    "no established cardiovascular disease", "without established cardiovascular disease",
                    "without established atherosclerotic", "no established atherosclerotic", "without ascvd", "no ascvd"],
        "doc_keywords": ["primary prevention"],
        "query": "primary prevention cardiovascular renal metabolic outcomes",
    },
]

OFF_TOPIC_TERMS = ["stock price", "wholesale cost", "commercial price", "market cap", "shares", "nasdaq", "ticker"]

SOURCES_HEADER = "\n\n### Sources"
DISCLAIMER = (
    "\n\n---\n*Disclaimer: For clinical research and educational support only; "
    "not for diagnostic or medical treatment decisions.*"
)


def _match_topics(question: str) -> List[Dict[str, Any]]:
    q = question.lower()
    return [
        t for t in CORPUS_TOPICS
        if any(re.search(r"(?<![\w-])" + re.escape(a) + r"(?![\w-])", q) for a in t["aliases"])
    ]


def _plan_with_llm(question: str) -> Dict[str, Any]:
    """Ask the LLM for search queries and an off-topic judgement. Returns {} if unavailable or invalid."""
    llm = get_llm_client()
    if not llm.is_live:
        return {}
    system = (
        "You plan searches over a small corpus: clinical trials and ADA 2026 guidelines on type 2 diabetes "
        "therapy (semaglutide/SUSTAIN-6, liraglutide/LEADER, dapagliflozin/DECLARE-TIMI 58, the GRADE "
        "glycemia study, obesity and primary-prevention analyses). Reply with JSON only."
    )
    prompt = (
        f"Question: {question}\n\n"
        'Return {"off_topic": true|false, "queries": ["...", "..."]} where off_topic is true only if the '
        "question is not about diabetes treatment, clinical outcomes or clinical guidelines (for example "
        "finance, pricing or general trivia), and queries are up to 3 short search queries that would find "
        "the passages answering it."
    )
    res = llm.generate(prompt=prompt, system_prompt=system, max_tokens=200)
    if res.is_fallback:
        return {}
    m = re.search(r"\{.*\}", res.content, re.S)
    try:
        data = json.loads(m.group(0)) if m else {}
    except json.JSONDecodeError:
        return {}
    queries = [q.strip() for q in data.get("queries", []) if isinstance(q, str) and q.strip()][:3]
    return {"off_topic": bool(data.get("off_topic", False)), "queries": queries}


# --- Agent 1: Planner Agent ---
def planner_agent(state: ClinicalTrialState) -> Dict[str, Any]:
    logger.info("Executing Planner Agent...")
    question = state.get("question", "")
    q_lower = question.lower()

    topics = _match_topics(question)
    doc_names = get_corpus_doc_names()
    target_docs = [
        d for d in doc_names
        if any(k in d.lower() for t in topics for k in t["doc_keywords"])
    ]

    queries = [question] + [t["query"] for t in topics]
    off_topic = any(term in q_lower for term in OFF_TOPIC_TERMS)

    llm_plan = _plan_with_llm(question)
    if llm_plan:
        off_topic = off_topic or llm_plan["off_topic"]
        queries += llm_plan["queries"]
    queries = list(dict.fromkeys(queries))  # dedupe, keep order

    focus = ", ".join(t["label"] for t in topics) or "Whole corpus"
    pico = {
        "population": "Type 2 Diabetes Mellitus",
        "intervention": "Off-topic query" if off_topic else focus,
        "comparison": "As reported in the retrieved sources",
        "outcome": "As asked in the question",
    }

    step = {
        "agent": "Planner Agent",
        "action": "Clinical Question Decomposition",
        "status": "COMPLETED",
        "details": (
            f"Focus: {focus}. {len(target_docs)} target document(s), {len(queries)} search queries "
            f"({'LLM + rules' if llm_plan else 'rules'})."
            + (" Flagged as off-topic." if off_topic else "")
        ),
    }
    steps = list(state.get("workflow_steps", []))
    steps.append(step)

    return {
        "pico_elements": pico,
        "search_queries": queries,
        "target_docs": target_docs,
        "off_topic": off_topic,
        "workflow_steps": steps,
    }


# --- Agent 2: Retrieval Agent ---
def retrieval_agent(state: ClinicalTrialState) -> Dict[str, Any]:
    logger.info("Executing Retrieval Agent...")
    question = state.get("question", "")
    target_docs = state.get("target_docs", [])

    hybrid = get_hybrid_retriever()
    queries = state.get("search_queries", []) or [question]

    # Hybrid BM25 + dense search for every query. Fused (RRF) scores are summed across
    # queries, so a chunk that several queries agree on ranks higher.
    candidates: Dict[str, Dict[str, Any]] = {}
    fused: Dict[str, float] = {}

    def collect(results: List[Dict[str, Any]]) -> None:
        for r in results:
            cid = r["chunk_id"]
            fused[cid] = fused.get(cid, 0.0) + r["rrf_score"]
            if cid not in candidates or r["similarity"] > candidates[cid]["similarity"]:
                candidates[cid] = r

    for q in queries:
        collect(hybrid.retrieve(q, top_k=4))
    if target_docs:
        for q in queries[:2]:
            collect(hybrid.retrieve(q, top_k=4, doc_names=target_docs))

    # Passages from the documents the question names come first, then by fused score.
    ranked = sorted(
        candidates.values(),
        key=lambda c: (c.get("doc_name") in target_docs, fused[c["chunk_id"]]),
        reverse=True,
    )
    top_evidence = []
    for i, c in enumerate(ranked[:5], 1):
        top_evidence.append({**c, "rank": i, "rrf_score": round(fused[c["chunk_id"]], 5)})

    max_sim = max((c.get("similarity", 0) for c in top_evidence), default=0.0)
    off_topic = state.get("off_topic", False)
    sufficient = bool(top_evidence) and not off_topic and max_sim >= settings.MIN_EVIDENCE_SIMILARITY

    if off_topic:
        reason = "question is outside the clinical scope of the corpus"
    elif not sufficient:
        reason = f"best similarity {max_sim:.4f} is below the {settings.MIN_EVIDENCE_SIMILARITY} threshold"
    else:
        reason = f"best similarity {max_sim:.4f}"

    step = {
        "agent": "Retrieval Agent",
        "action": "Hybrid BM25 + Dense + Parent-Document Retrieval (RRF)",
        "status": "COMPLETED" if sufficient else "INSUFFICIENT_EVIDENCE",
        "details": f"Kept {len(top_evidence)} of {len(candidates)} candidate chunks; {reason}.",
    }
    steps = list(state.get("workflow_steps", []))
    steps.append(step)

    return {
        "retrieved_chunks": top_evidence,
        "evidence_sufficient": sufficient,
        "workflow_steps": steps,
    }


# --- Routing Gate ---
def evidence_routing(state: ClinicalTrialState) -> str:
    if state.get("evidence_sufficient", False):
        return "analysis_agent"
    return "insufficient_evidence_handler"


def insufficient_evidence_handler(state: ClinicalTrialState) -> Dict[str, Any]:
    logger.warning("Routing to Insufficient Evidence Handler.")
    off_topic = state.get("off_topic", False)
    step = {
        "agent": "Fallback Handler",
        "action": "Abstention on Insufficient Evidence",
        "status": "ABSTAINED",
        "details": (
            "Question is outside the scope of the clinical corpus."
            if off_topic else
            "No retrieved passage was similar enough to the question to support an answer."
        ),
    }
    steps = list(state.get("workflow_steps", []))
    steps.append(step)

    answer = (
        "### Evidence Insufficiency Notice\n\n"
        "**Status**: **ABSTAINED** (No Grounded Evidence Found)\n\n"
        + (
            "This question is outside the scope of the clinical trial corpus, so it is not answered.\n\n"
            if off_topic else
            "The clinical trial corpus does not contain passages that reliably answer this question. "
            "Per clinical safety protocols, ungrounded or speculative responses are withheld.\n\n"
        )
        + "*Disclaimer: For clinical research and educational support only; not for diagnostic or medical treatment decisions.*"
    )

    return {
        "final_answer": answer,
        "workflow_steps": steps,
        "synthesized_findings": [],
        "verification_report": {
            "status": "ABSTAINED",
            "verified_claims": 0,
            "failed_claims": 0,
            "audit_log": [],
            "evidence_grounding_score": 0.0,
        },
    }


# --- Agent 3: Analysis Agent ---
def analysis_agent(state: ClinicalTrialState) -> Dict[str, Any]:
    logger.info("Executing Analysis Agent...")
    chunks = state.get("retrieved_chunks", [])
    target_docs = state.get("target_docs", [])

    # Keep findings to the documents the question names, so trials are not mixed.
    targeted = [c for c in chunks if c.get("doc_name") in target_docs]
    analysis_chunks = targeted or chunks

    findings = []
    for c in analysis_chunks:
        findings.append({
            "chunk_id": c.get("chunk_id", ""),
            "doc_name": c.get("doc_name", ""),
            "page_number": c.get("page_number", 0),
            "extracted_statistics": extract_statistics(c.get("text", ""), limit=6),
            "key_text": c.get("text", "")[:350],
        })

    n_stats = sum(len(f["extracted_statistics"]) for f in findings)
    step = {
        "agent": "Analysis Agent",
        "action": "Clinical Parameter Extraction",
        "status": "COMPLETED",
        "details": (
            f"Extracted {n_stats} statistics from {len(analysis_chunks)} chunks"
            + (" in the target documents." if targeted else ".")
        ),
    }
    steps = list(state.get("workflow_steps", []))
    steps.append(step)

    return {"synthesized_findings": findings, "workflow_steps": steps}


# --- Agent 4: Final Answer Agent ---
ANSWER_SYSTEM_PROMPT = """You are a clinical evidence assistant. Answer ONLY from the numbered source passages provided.
Rules:
1. End every factual sentence, and every table row, with the source it came from, written exactly as [S1], [S2], etc. (square brackets, one source per bracket).
2. Copy every number (hazard ratios, confidence intervals, P values, percentages, counts) exactly as it appears in the sources. Never use a number that is not in the sources.
3. Do not use outside knowledge. If the sources do not answer the question, say so plainly and stop.
4. Say whether a result is a primary or secondary endpoint only if the source says so.
5. Be concise: at most about 250 words, using a short markdown table for statistics if helpful.
5b. Report statistics for exactly the outcome and population the question asks about. When the question asks for a
   trial's main result, use the primary outcome in the overall trial population, not a component outcome, subgroup
   or secondary analysis. Passages often list several outcomes with similar numbers; check which one each value is for.
6. Any table must end with a Source column giving the [S#] for that row, for example:
| Outcome | Hazard ratio (95% CI) | P value | Source |
| --- | --- | --- | --- |
| Death from any cause | 0.85 (0.74 to 0.97) | 0.02 | [S2] |"""

TOOL_RULES = """
Tools:
7. Never do arithmetic yourself. For absolute or relative risk reduction, number needed to treat, or "% lower risk",
   call calculate_risk_reduction or hazard_ratio_to_risk_reduction with numbers copied from the sources, then copy the
   tool's results exactly and cite them as [Calc] (and the [S#] the inputs came from).
8. If the passages do not contain what the question asks, call search_trial_evidence (optionally naming the trial)
   before saying the sources do not answer it. Cite new passages by the [S#] the tool returns."""


def _format_sources(chunks: List[Dict[str, Any]], text_key: str = "text") -> str:
    return "\n\n".join(
        f"[S{i}] {c.get('doc_name')}, page {c.get('page_number')}:\n{c.get(text_key) or c.get('text', '')}"
        for i, c in enumerate(chunks, 1)
    )


def final_answer_agent(state: ClinicalTrialState) -> Dict[str, Any]:
    logger.info("Executing Final Answer Agent...")
    question = state["question"]
    chunks = state.get("retrieved_chunks", [])
    findings = state.get("synthesized_findings", [])

    stats_lines = [
        f"- {s['type']} {s['value']} ({f['doc_name']}, page {f['page_number']})"
        for f in findings for s in f["extracted_statistics"]
    ]
    # Contextual compression: send only the relevant sentences of each passage to the LLM.
    # Verification still checks the answer against the full passages.
    if settings.COMPRESS_CONTEXT:
        prompt_chunks = ContextualCompressionRetriever().compress_chunks(
            " ".join([question] + state.get("search_queries", [])[1:]), chunks
        )
        text_key = "compressed_text"
        original = sum(c["original_char_count"] for c in prompt_chunks)
        compressed = sum(c["compressed_char_count"] for c in prompt_chunks)
        compression_note = f" Context compressed {original:,} -> {compressed:,} chars."
    else:
        prompt_chunks, text_key, compression_note = chunks, "text", ""

    prompt = (
        f"Question: {question}\n\n"
        "Source passages (excerpts; '...' marks omitted text):\n"
        f"{_format_sources(prompt_chunks, text_key)}\n\n"
        "Statistics automatically extracted from these passages (may include values for other outcomes; "
        "use only those that answer the question):\n"
        + ("\n".join(stats_lines) or "- none found")
    )
    revising = bool(state.get("needs_revision"))
    if revising:
        prompt += (
            f"\n\nYour previous answer:\n{state.get('draft_answer', '')}\n\n"
            f"A reviewer checked it against the sources and found these problems:\n{state.get('revision_feedback', '')}\n\n"
            "Write a corrected answer that fixes every problem, following all the rules. "
            "Use only statistics the sources report for the outcome and population asked about."
        )

    # LangChain tool-calling agent (calculators + extra search). The search tool appends any new
    # passages to `sources`, so they are cited and verified like the original ones.
    sources = list(chunks)
    agent_result = None
    llm = get_llm_client()
    if llm.is_live:
        search_tool = build_search_tool(
            sources,
            retrieve=lambda q, docs: get_hybrid_retriever().retrieve(q, top_k=4, doc_names=docs),
            resolve_docs=_resolve_docs,
        )
        agent_result = run_tool_agent(ANSWER_SYSTEM_PROMPT + TOOL_RULES, prompt, CALCULATOR_TOOLS + [search_tool])

    if agent_result is not None:
        body, model_name, is_fallback = agent_result["content"], agent_result["model"], False
        tool_calls = agent_result["tool_calls"]
    else:  # no LLM, or the agent failed: plain generation / offline extractive mode
        response = llm.generate(
            prompt=prompt, system_prompt=ANSWER_SYSTEM_PROMPT, retrieved_context=chunks, question=question,
        )
        body, model_name, is_fallback, tool_calls = response.content, response.model, response.is_fallback, []
        sources = list(chunks)
    chunks = sources
    body = normalize_citations(body.strip())

    cited = sorted({int(n) for n in re.findall(r"\[S(\d+)\]", body) if 1 <= int(n) <= len(chunks)})
    listed = cited or list(range(1, len(chunks) + 1))
    citations = SOURCES_HEADER + "\n" + "\n".join(
        f"[S{i}] **{chunks[i - 1].get('doc_name')}**, Page {chunks[i - 1].get('page_number')} "
        f"(Chunk ID: `{chunks[i - 1].get('chunk_id')}`, Cosine Sim: {chunks[i - 1].get('similarity', 0):.4f})"
        for i in listed
    )

    if tool_calls:
        failed = sum(not t["ok"] for t in tool_calls)
        tool_note = f" Tool calls: {', '.join(t['name'] for t in tool_calls)}" + (f" ({failed} failed)." if failed else ".")
    else:
        tool_note = " No tools called." if agent_result is not None else ""

    step = {
        "agent": "Final Answer Agent",
        "action": ("Revision: " if revising else "") + ("LangChain Tool-Calling Agent & Cited Synthesis" if agent_result is not None
                  else "Cited Synthesis & Output Generation"),
        "status": "COMPLETED",
        "details": (
            f"Generated answer with {model_name}"
            + (" (offline extractive mode)" if is_fallback else "")
            + f"; cites {len(cited)} of {len(chunks)} sources." + compression_note + tool_note
        ),
    }
    steps = list(state.get("workflow_steps", []))
    steps.append(step)

    return {
        "draft_answer": body,
        "final_answer": body + citations + DISCLAIMER,
        "retrieved_chunks": chunks,
        # Keep calculator results from the first attempt so the verifier can still check them.
        "tool_calls": (list(state.get("tool_calls", [])) if revising else []) + tool_calls,
        "workflow_steps": steps,
    }


def _resolve_docs(trial: str) -> List[str]:
    """Corpus documents matching a trial/drug name, for the search tool."""
    return [
        d for d in get_corpus_doc_names()
        if any(k in d.lower() for t in _match_topics(trial) for k in t["doc_keywords"])
    ]


# --- Agent 5: Verification Agent ---
def verification_agent(state: ClinicalTrialState) -> Dict[str, Any]:
    """Check every number and [S#] citation in the generated answer against the retrieved passages."""
    logger.info("Executing Verification Agent...")
    body = state.get("draft_answer", "")
    chunks = state.get("retrieved_chunks", [])

    # Results of successful calculator calls count as a source of derived numbers.
    calc_sources = [
        {"chunk_id": "calc", "doc_name": f"{t['name']} tool", "page_number": None, "text": json.dumps(t["result"])}
        for t in state.get("tool_calls", []) if t.get("ok") and isinstance(t.get("result"), dict)
    ]

    def label(c: Dict[str, Any]) -> str:
        return "Calc" if c.get("chunk_id") == "calc" else f"S{chunks.index(c) + 1}"

    audit_log = []
    seen = set()
    for sentence, cites in citation_segments(body):
        cited_chunks = [chunks[n - 1] for n in cites if 1 <= n <= len(chunks)]
        for claim in extract_numeric_claims(sentence, question=state.get("question", "")):
            key = (claim, tuple(cites))
            if key in seen:
                continue
            seen.add(key)

            src = find_claim_source(claim, cited_chunks) if cited_chunks else {}
            if src:
                outcome = "verified"
            elif calc_sources and (src := find_claim_source(claim, calc_sources)):
                outcome = "computed"  # derived by a calculator tool from source numbers
            else:
                src = find_claim_source(claim, chunks)
                if not src:
                    outcome = "not_found"
                elif cited_chunks:
                    outcome = "wrong_source"  # real number, but not in the passage it cites
                else:
                    outcome = "uncited"
            audit_log.append({
                "claim": claim,
                "outcome": outcome,
                "verified": outcome in ("verified", "computed", "uncited"),
                "cited": [f"S{n}" for n in cites],
                "found_in": label(src) if src else None,
                "chunk_id": src.get("chunk_id"),
                "doc_name": src.get("doc_name"),
                "page_number": src.get("page_number"),
            })

    def claims_with(outcome: str) -> List[Dict[str, Any]]:
        return [a for a in audit_log if a["outcome"] == outcome]

    unverified = [a["claim"] for a in claims_with("not_found")]
    misattributed = [
        f"{a['claim']} (cited {', '.join(a['cited'])}, found in {a['found_in']})" for a in claims_with("wrong_source")
    ]
    uncited = [a["claim"] for a in claims_with("uncited")]
    computed = [a["claim"] for a in claims_with("computed")]

    cited = [int(n) for n in re.findall(r"\[S(\d+)\]", body)]
    bad_citations = sorted({n for n in cited if not 1 <= n <= len(chunks)})

    # Pairing check: an estimate and its CI must appear together in a source, not just separately.
    mispaired = []
    for sentence, cites in citation_segments(body):
        cited_chunks = [chunks[n - 1] for n in cites if 1 <= n <= len(chunks)]
        for est, lo, hi in extract_stat_groups(sentence):
            if not find_group_source((est, lo, hi), cited_chunks or chunks) and not find_group_source((est, lo, hi), chunks):
                text = f"{est} ({lo} to {hi})"
                if text not in mispaired:
                    mispaired.append(text)

    # Outcome check (LLM reviewer): is each statistic reported for the outcome the answer says?
    revisions = state.get("revisions", 0)
    outcome_issues = _check_outcomes(state.get("question", ""), body, chunks, state.get("tool_calls", []))

    verified_count = sum(a["verified"] for a in audit_log)
    failed_count = len(unverified) + len(misattributed) + len(bad_citations) + len(mispaired) + len(outcome_issues)

    problems = []
    if unverified:
        problems.append("these numbers do not appear in any retrieved passage: " + ", ".join(unverified))
    if misattributed:
        problems.append("these numbers are not in the source they cite: " + "; ".join(misattributed))
    if bad_citations:
        problems.append("these citations point to sources that do not exist: "
                        + ", ".join(f"[S{n}]" for n in bad_citations))
    if mispaired:
        problems.append("these estimates are paired with a confidence interval that the sources do not report "
                        "for them: " + "; ".join(mispaired))
    if outcome_issues:
        problems.append("the reviewer found statistics attributed to the wrong outcome or population: "
                        + "; ".join(f"{i['claim']}: {i['issue']}" for i in outcome_issues))

    # Evaluator-optimizer: send the answer back once with the problems listed.
    if problems and revisions < MAX_REVISIONS and get_llm_client().is_live:
        steps = list(state.get("workflow_steps", []))
        steps.append({
            "agent": "Verification Agent",
            "action": "Numerical, Citation & Outcome Fact-Checking",
            "status": "REVISION_REQUESTED",
            "details": f"Found {failed_count} problem(s); sending the answer back for revision "
                       f"{revisions + 1} of {MAX_REVISIONS}: " + "; ".join(problems)[:400],
        })
        return {"needs_revision": True, "revisions": revisions + 1,
                "revision_feedback": "\n".join(f"- {p}" for p in problems), "workflow_steps": steps}

    if problems:
        status = "FLAGGED_DISCREPANCIES"
    elif audit_log:
        status = "PASSED"
    else:
        status = "NO_NUMERIC_CLAIMS"
    score = round(verified_count / len(audit_log), 2) if audit_log else 0.0

    report = {
        "status": status,
        "verified_claims": verified_count,
        "failed_claims": failed_count,
        "unverified_numbers": unverified,
        "misattributed_numbers": misattributed,
        "mispaired_statistics": mispaired,
        "outcome_issues": outcome_issues,
        "uncited_numbers": uncited,
        "computed_numbers": computed,
        "invalid_citations": [f"S{n}" for n in bad_citations],
        "revisions": revisions,
        "audit_log": audit_log[:25],
        "evidence_grounding_score": score,
    }

    final_answer = state.get("final_answer", "")
    if problems:
        warning = "\n\n> **Verification warning:** " + "; ".join(problems) + ". Treat them as unverified."
        final_answer = final_answer.replace(SOURCES_HEADER, warning + SOURCES_HEADER, 1)

    step = {
        "agent": "Verification Agent",
        "action": "Numerical, Citation & Outcome Fact-Checking",
        "status": status,
        "details": (
            f"Checked {len(audit_log)} numbers against the sources they cite: "
            f"{len(claims_with('verified'))} in the cited source, {len(computed)} computed by a calculator tool, "
            f"{len(uncited)} uncited but in a retrieved "
            f"passage, {len(misattributed)} in the wrong source, {len(unverified)} not found; "
            f"{len(bad_citations)} invalid citations; {len(mispaired)} mis-paired estimate/CI; "
            f"{len(outcome_issues)} outcome issue(s) from the reviewer"
            + (f" after {revisions} revision(s)." if revisions else ".")
        ),
    }
    steps = list(state.get("workflow_steps", []))
    steps.append(step)

    return {"verification_report": report, "final_answer": final_answer, "workflow_steps": steps,
            "needs_revision": False}


MAX_REVISIONS = 1

OUTCOME_CHECK_SYSTEM = (
    "You audit answers about clinical trials against the source passages they cite. "
    "You check meaning, not formatting. Reply with JSON only."
)


def _check_outcomes(
    question: str, answer: str, chunks: List[Dict[str, Any]], tool_calls: Optional[List[Dict[str, Any]]] = None
) -> List[Dict[str, str]]:
    """Ask the LLM whether each statistic in the answer belongs to the outcome/population it is attributed to.

    Calculator calls are shown with their inputs, so a calculation run on a statistic from the wrong
    outcome is reported too.

    Returns a list of {"claim", "issue"}. Empty when everything is correct, when the answer has no
    statistics, or when no LLM is available (the rule-based checks still run).
    """
    llm = get_llm_client()
    if not llm.is_live or not extract_numeric_claims(answer, question=question):
        return []
    cited = sorted({int(n) for n in re.findall(r"\[S(\d+)\]", answer) if 1 <= int(n) <= len(chunks)})
    sources = "\n\n".join(
        f"[S{i}] {chunks[i - 1].get('doc_name')}, page {chunks[i - 1].get('page_number')}:\n{chunks[i - 1].get('text', '')}"
        for i in (cited or range(1, len(chunks) + 1))
    )
    calcs = "\n".join(
        f"- {t['name']}({json.dumps(t.get('args', {}))}) -> {json.dumps(t.get('result'))}"
        for t in (tool_calls or []) if t.get("name") != "search_trial_evidence"
    )
    calc_block = f"Calculator calls made for this answer ([Calc]):\n{calcs}\n\n" if calcs else ""
    prompt = (
        f"Question: {question}\n\nAnswer to audit:\n{answer}\n\n{calc_block}Source passages:\n{sources}\n\n"
        "For every statistic in the answer (hazard ratio, confidence interval, P value, event rate or count), "
        "check the passage it cites. Report a problem only if the value is attributed to a different outcome or "
        "population than the one the passage reports it for, or if the answer presents a component, subgroup or "
        "secondary result as the result the question asks about (for example as the trial's primary outcome). "
        "Values cited as [Calc] come from a calculator: do not re-check its arithmetic, but do check every "
        "source statistic in the same sentence, and report a calculator call whose inputs (for example a hazard "
        "ratio or confidence interval) come from a different outcome or population than the answer states. "
        'Return {"problems": [{"claim": "<statistic as written>", "issue": "<what the passage actually reports>"}]}, '
        'or {"problems": []} if every statistic is correctly attributed.'
    )
    res = llm.generate(prompt=prompt, system_prompt=OUTCOME_CHECK_SYSTEM, max_tokens=1500)
    if res.is_fallback:
        return []
    m = re.search(r"\{.*\}", res.content, re.S)
    try:
        problems = json.loads(m.group(0)).get("problems", []) if m else []
    except (json.JSONDecodeError, AttributeError):
        return []
    return [
        {"claim": str(p.get("claim", ""))[:120], "issue": str(p.get("issue", ""))[:300]}
        for p in problems if isinstance(p, dict) and p.get("claim")
    ][:5]


def verification_routing(state: ClinicalTrialState) -> str:
    return "final_answer_agent" if state.get("needs_revision") else END


# --- Workflow Graph Builder ---
def build_clinical_trial_workflow():
    builder = StateGraph(ClinicalTrialState)

    builder.add_node("planner_agent", planner_agent)
    builder.add_node("retrieval_agent", retrieval_agent)
    builder.add_node("insufficient_evidence_handler", insufficient_evidence_handler)
    builder.add_node("analysis_agent", analysis_agent)
    builder.add_node("final_answer_agent", final_answer_agent)
    builder.add_node("verification_agent", verification_agent)

    builder.set_entry_point("planner_agent")
    builder.add_edge("planner_agent", "retrieval_agent")

    builder.add_conditional_edges(
        "retrieval_agent",
        evidence_routing,
        {
            "analysis_agent": "analysis_agent",
            "insufficient_evidence_handler": "insufficient_evidence_handler",
        },
    )

    builder.add_edge("insufficient_evidence_handler", END)
    builder.add_edge("analysis_agent", "final_answer_agent")
    builder.add_edge("final_answer_agent", "verification_agent")
    # Evaluator-optimizer cycle: the verifier can send the answer back once for revision.
    builder.add_conditional_edges(
        "verification_agent",
        verification_routing,
        {"final_answer_agent": "final_answer_agent", END: END},
    )

    return builder.compile()


# Compiled singleton graph
clinical_workflow = build_clinical_trial_workflow()
