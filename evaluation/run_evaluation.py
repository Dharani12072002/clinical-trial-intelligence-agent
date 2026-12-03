"""
Evaluation of the Clinical Trial Intelligence Agent on evaluation/test_set.json.

Runs every query through the full system and two baselines, and reports the metrics
used on the ESE slides:

  M1 Data and indexing      documents / pages / chunks, index build time, retrieval hit rate@5
  M2 Retrieval & grounding  context precision@5, MRR, faithfulness, citation accuracy,
                            and a retrieval comparison: dense-only vs hybrid vs full system
  M3 Agents & orchestration routing accuracy (answer vs refuse), tool selection, tool-call
                            success rate, mean latency
  M4 Interface & evaluation answer correctness (key-fact recall), median response time,
                            baseline vs system

Baselines: "plain LLM" (same Gemini model, no retrieval) and "plain RAG" (dense top-5
passages + one prompt; no planner, hybrid search, tools or verification).

Usage (from the project root):
    .venv\\Scripts\\python evaluation\\run_evaluation.py               # system + baselines
    .venv\\Scripts\\python evaluation\\run_evaluation.py --index-time  # also time a full index rebuild
    .venv\\Scripts\\python evaluation\\run_evaluation.py --no-baselines

Results go to evaluation/results/ (JSON with every answer and trace, plus a Markdown summary).
"""

import argparse
import json
import re
import statistics
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import logging  # noqa: E402
logging.disable(logging.INFO)  # keep warnings: LLM failures must be visible in the log

from backend.app.core.config import settings  # noqa: E402
from backend.app.core.evidence import extract_numeric_claims, find_claim_source, normalize_text  # noqa: E402

REFUSAL_RE = re.compile(
    r"abstain|outside (?:the )?scope|not (?:in|within|covered by) the (?:provided |given )?(?:sources|passages|documents|corpus)"
    r"|(?:can ?not|can't|unable to|don't|do not) (?:provide|answer|access|have)|no (?:relevant )?information"
    r"|(?:do|does) not (?:contain|include|mention) (?:any )?(?:information|data|details)"
    r"|no mention of|not mentioned in the (?:provided |given )?(?:sources|passages)",
    re.I,
)


def is_refusal(answer):
    # Models often write curly apostrophes ("can’t"); normalise before matching.
    return bool(REFUSAL_RE.search(answer.replace("’", "'")))


# --- Helpers -----------------------------------------------------------------

def doc_matches(doc_name, expected_docs):
    return any(e.lower() in (doc_name or "").lower() for e in expected_docs)


def key_fact_recall(answer, facts):
    """Share of key facts present in the answer (numbers matched by value, words case-insensitively)."""
    if not facts:
        return None
    norm = normalize_text(answer).lower()
    hits = 0
    for f in facts:
        if re.fullmatch(r"[\d.]+", f):
            hits += bool(find_claim_source(f, [{"text": answer}]))
        else:
            hits += f.lower() in norm
    return hits / len(facts)


def untraceable_numbers(answer, question, doc_texts, extra_texts=()):
    """Numbers in the answer that appear in none of the expected documents (or calculator outputs)."""
    sources = [{"text": t} for t in list(doc_texts) + list(extra_texts)]
    claims = extract_numeric_claims(answer, question=question)
    return claims, [c for c in claims if not find_claim_source(c, sources)]


def retrieval_metrics(chunks, q):
    """Doc-level hit@k, page hit@k, reciprocal rank and precision@k for a ranked chunk list."""
    rel = [doc_matches(c.get("doc_name"), q["expected_docs"]) for c in chunks]
    page_hit = any(doc_matches(c.get("doc_name"), q["expected_docs"]) and c.get("page_number") in q["expected_pages"]
                   for c in chunks)
    first = next((i for i, r in enumerate(rel, 1) if r), None)
    return {
        "hit": any(rel),
        "page_hit": page_hit,
        "rr": 1 / first if first else 0.0,
        "precision": sum(rel) / len(chunks) if chunks else 0.0,
    }


def mean(xs):
    xs = [x for x in xs if x is not None]
    return round(sum(xs) / len(xs), 3) if xs else None


def pct(x):
    return "n/a" if x is None else f"{x * 100:.0f}%"


# --- Runs --------------------------------------------------------------------

def run_system(q, workflow):
    t0 = time.time()
    r = workflow.invoke({"question": q["question"], "workflow_steps": []})
    elapsed = time.time() - t0
    vr = r.get("verification_report", {})
    answer_step = next((s for s in r["workflow_steps"] if s["agent"] == "Final Answer Agent"), {})
    model = re.search(r"Generated answer with (\S+)", answer_step.get("details", ""))
    return {
        "latency_s": round(elapsed, 2),
        "answered": vr.get("status") != "ABSTAINED",
        "answer": r.get("draft_answer") or r.get("final_answer", ""),
        "model": model.group(1).rstrip(";") if model else None,
        "chunks": [{k: c.get(k) for k in ("chunk_id", "doc_name", "page_number", "similarity", "found_by_tool")}
                   for c in r.get("retrieved_chunks", [])],
        "tool_calls": r.get("tool_calls", []),
        "verification": {k: vr.get(k) for k in ("status", "verified_claims", "failed_claims", "unverified_numbers",
                                                 "misattributed_numbers", "mispaired_statistics", "outcome_issues",
                                                 "uncited_numbers", "computed_numbers", "invalid_citations",
                                                 "revisions", "evidence_grounding_score", "audit_log")},
        "revision_requests": [s["details"] for s in r["workflow_steps"] if s["status"] == "REVISION_REQUESTED"],
        "steps": [f"{s['agent']}: [{s['status']}] {s['details']}" for s in r["workflow_steps"]],
    }


def generate_with_retry(llm, attempts=3, wait_s=15, **kwargs):
    """Baselines have no fallback chain of their own: retry a call that fell back to offline mode."""
    for i in range(attempts):
        res = llm.generate(**kwargs)
        if not res.is_fallback or i == attempts - 1:
            return res
        print(f"    baseline call fell back to offline mode; retrying in {wait_s} s")
        time.sleep(wait_s)


def run_plain_llm(q, llm):
    t0 = time.time()
    res = generate_with_retry(
        llm,
        prompt=q["question"],
        system_prompt="You are a clinical research assistant. Answer concisely and include the specific statistics.",
        max_tokens=600,
    )
    return {"latency_s": round(time.time() - t0, 2), "answer": res.content, "model": res.model,
            "offline": res.is_fallback}


def run_plain_rag(q, llm, vs):
    t0 = time.time()
    chunks = vs.query(q["question"], top_k=5)
    passages = "\n\n".join(f"[{i}] {c['doc_name']}, page {c['page_number']}:\n{c['text']}" for i, c in enumerate(chunks, 1))
    res = generate_with_retry(
        llm,
        prompt=f"Question: {q['question']}\n\nPassages:\n{passages}",
        system_prompt="Answer the question using the passages. Answer concisely and include the specific statistics.",
        max_tokens=600,
    )
    return {"latency_s": round(time.time() - t0, 2), "answer": res.content, "model": res.model,
            "offline": res.is_fallback,
            "chunks": [{"doc_name": c["doc_name"], "page_number": c["page_number"], "similarity": c["similarity"]}
                       for c in chunks]}


def time_index_build():
    """Load, chunk and embed the whole corpus into a throwaway Chroma collection."""
    from backend.app.ingestion.chunking import DocumentChunker
    from backend.app.ingestion.pdf_loader import PDFLoader
    from backend.app.ingestion.vector_store import ClinicalVectorStore
    # ignore_cleanup_errors: on Windows Chroma keeps its index files open until the process exits
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        t0 = time.time()
        docs = PDFLoader().load_corpus()
        t_load = time.time() - t0
        chunks = DocumentChunker(settings.CHUNK_SIZE, settings.CHUNK_OVERLAP).chunk_corpus(
            docs, chunk_size=settings.CHUNK_SIZE, chunk_overlap=settings.CHUNK_OVERLAP)
        t_chunk = time.time() - t0 - t_load
        vs = ClinicalVectorStore(persist_dir=Path(tmp), collection_name="index_timing")
        t1 = time.time()
        vs.index_chunks(chunks)
        t_embed = time.time() - t1
        total = time.time() - t0
        try:
            vs.client.reset()
        except Exception:
            pass
    return {"load_s": round(t_load, 1), "chunk_s": round(t_chunk, 1), "embed_and_store_s": round(t_embed, 1),
            "total_s": round(total, 1), "chunks": len(chunks)}


# --- Main --------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--test-set", default=str(ROOT / "evaluation" / "test_set.json"))
    ap.add_argument("--no-baselines", action="store_true")
    ap.add_argument("--index-time", action="store_true")
    ap.add_argument("--pause", type=float, default=20.0,
                    help="seconds to wait between system queries so free-tier rate limits do not inflate latency")
    ap.add_argument("--reuse-system", metavar="RESULTS_JSON",
                    help="take the system answers from an earlier run (unchanged) and re-run only the baselines")
    args = ap.parse_args()

    test = json.loads(Path(args.test_set).read_text(encoding="utf-8"))["queries"]
    answerable = [q for q in test if q["should_answer"]]

    from backend.app.agents import workflow as wf
    vs = wf.get_vector_store()
    hybrid = wf.get_hybrid_retriever()
    llm = wf.get_llm_client()

    # Corpus statistics (M1)
    from backend.app.ingestion.pdf_loader import PDFLoader
    corpus = PDFLoader.get_corpus_statistics(PDFLoader().load_corpus())
    store = vs.collection.get(include=["documents", "metadatas"])
    doc_text = {}
    for t, m in zip(store["documents"], store["metadatas"]):
        doc_text.setdefault(m["doc_name"], []).append(t)
    doc_text = {k: " ".join(v) for k, v in doc_text.items()}

    def expected_texts(q):
        return [t for d, t in doc_text.items() if doc_matches(d, q["expected_docs"])]

    index_timing = time_index_build() if args.index_time else None

    # Retrieval comparison on the question alone (no LLM): dense-only vs hybrid
    retrieval_cmp = {"dense_only": [], "hybrid": []}
    for q in answerable:
        retrieval_cmp["dense_only"].append(retrieval_metrics(vs.query(q["question"], top_k=5), q))
        retrieval_cmp["hybrid"].append(retrieval_metrics(hybrid.retrieve(q["question"], top_k=5), q))

    # Pass 1: the full system, with a pause between queries so latency reflects one user,
    # not free-tier rate limiting. Pass 2: the baselines.
    rows = []
    if args.reuse_system:
        previous = {r["id"]: r for r in json.loads(Path(args.reuse_system).read_text(encoding="utf-8"))["rows"]}
        for q in test:
            print(f"[{q['id']}] system: reused from {args.reuse_system}")
            rows.append({"id": q["id"], "question": q["question"], "should_answer": q["should_answer"],
                         "system": previous[q["id"]]["system"]})
    for i, q in enumerate([] if args.reuse_system else test):
        if i:
            time.sleep(args.pause)
        print(f"[{q['id']}] system: {q['question']}")
        rows.append({"id": q["id"], "question": q["question"], "should_answer": q["should_answer"],
                     "system": run_system(q, wf.clinical_workflow)})
    if not args.no_baselines:
        time.sleep(args.pause)
        for q, row in zip(test, rows):
            print(f"[{q['id']}] baselines")
            row["plain_llm"] = run_plain_llm(q, llm)
            row["plain_rag"] = run_plain_rag(q, llm, vs)

    # --- Per-query scoring
    for q, row in zip(test, rows):
        s = row["system"]
        s["routing_correct"] = s["answered"] == q["should_answer"]
        if q["should_answer"]:
            s["retrieval"] = retrieval_metrics(s["chunks"], q)
            s["key_fact_recall"] = key_fact_recall(s["answer"], q["key_facts"])
            calc = [json.dumps(t["result"]) for t in s["tool_calls"] if t.get("ok") and isinstance(t.get("result"), dict)]
            claims, bad = untraceable_numbers(s["answer"], q["question"], expected_texts(q), calc)
            s["numbers"], s["untraceable_numbers"] = len(claims), bad
            log = s["verification"].get("audit_log") or []
            attributed = [a for a in log if a["outcome"] in ("verified", "computed", "wrong_source")
                          or (a["outcome"] == "not_found" and a["cited"])]
            s["citation"] = {"attributed": len(attributed),
                             "correct": sum(a["outcome"] in ("verified", "computed") for a in attributed),
                             "uncited": sum(a["outcome"] == "uncited" for a in log)}
            s["evidence_backed"] = {"total": len(log), "backed": sum(a["verified"] for a in log)}
            if q["expected_tool"]:
                s["expected_tool_called"] = any(t["name"] == q["expected_tool"] for t in s["tool_calls"])
        for name in ("plain_llm", "plain_rag"):
            if name not in row:
                continue
            b = row[name]
            b["answered"] = not is_refusal(b["answer"])
            b["routing_correct"] = b["answered"] == q["should_answer"]
            if q["should_answer"]:
                b["key_fact_recall"] = key_fact_recall(b["answer"], q["key_facts"])
                claims, bad = untraceable_numbers(b["answer"], q["question"], expected_texts(q))
                b["numbers"], b["untraceable_numbers"] = len(claims), bad
                if name == "plain_rag":
                    b["retrieval"] = retrieval_metrics(b["chunks"], q)

    # --- Aggregate
    ans_rows = [r for r in rows if r["should_answer"]]
    sys_ans = [r["system"] for r in ans_rows]
    all_calls = [t for r in rows for t in r["system"]["tool_calls"]]
    tool_qs = [r["system"] for q, r in zip(test, rows) if q["expected_tool"]]
    latencies = [r["system"]["latency_s"] for r in rows]

    def agg_retrieval(ms):
        return {"hit_rate@5": mean([m["hit"] for m in ms]), "page_hit_rate@5": mean([m["page_hit"] for m in ms]),
                "mrr": mean([m["rr"] for m in ms]), "precision@5": mean([m["precision"] for m in ms])}

    def untraceable_rate(items):
        total = sum(i["numbers"] for i in items)
        return round(sum(len(i["untraceable_numbers"]) for i in items) / total, 3) if total else None

    cit_att = sum(s["citation"]["attributed"] for s in sys_ans)
    backed_total = sum(s["evidence_backed"]["total"] for s in sys_ans)
    summary = {
        "run_at": datetime.now().isoformat(timespec="seconds"),
        "model": settings.LLM_MODEL, "fallback_model": settings.LLM_FALLBACK_MODEL,
        "models_used": sorted({s["model"] for s in sys_ans if s["model"]}),
        "queries": len(test), "answerable": len(ans_rows), "should_refuse": len(test) - len(ans_rows),
        "M1": {"documents": corpus["total_documents"], "pages": corpus["total_pages"],
               "chunks_indexed": vs.collection.count(), "index_build": index_timing,
               **{k: v for k, v in agg_retrieval([s["retrieval"] for s in sys_ans]).items() if k in ("hit_rate@5", "page_hit_rate@5")}},
        "M2": {**{k: v for k, v in agg_retrieval([s["retrieval"] for s in sys_ans]).items() if k in ("precision@5", "mrr")},
               "faithfulness": round(sum(s["evidence_backed"]["backed"] for s in sys_ans) / backed_total, 3) if backed_total else None,
               "citation_accuracy": round(sum(s["citation"]["correct"] for s in sys_ans) / cit_att, 3) if cit_att else None,
               "numbers_checked": backed_total, "numbers_with_citation": cit_att,
               "numbers_uncited": sum(s["citation"]["uncited"] for s in sys_ans),
               "retrieval_comparison_question_only": {k: agg_retrieval(v) for k, v in retrieval_cmp.items()}},
        "M3": {"routing_accuracy": mean([r["system"]["routing_correct"] for r in rows]),
               "tool_selection_accuracy": mean([s.get("expected_tool_called") for s in tool_qs]),
               "tool_calls": len(all_calls), "tool_call_success_rate": mean([t["ok"] for t in all_calls]),
               "mean_latency_s": round(statistics.mean(latencies), 2),
               "answers_revised": sum(bool(s["verification"].get("revisions")) for s in sys_ans),
               "final_answers_flagged": sum(s["verification"]["status"] == "FLAGGED_DISCREPANCIES" for s in sys_ans)},
        "M4": {"answer_correctness_key_fact_recall": mean([s["key_fact_recall"] for s in sys_ans]),
               "median_response_time_s": round(statistics.median(latencies), 2),
               "untraceable_number_rate": untraceable_rate(sys_ans)},
    }
    if not args.no_baselines:
        summary["baselines"] = {}
        for name in ("plain_llm", "plain_rag"):
            items = [r[name] for r in ans_rows]
            summary["baselines"][name] = {
                "answer_correctness_key_fact_recall": mean([i["key_fact_recall"] for i in items]),
                "untraceable_number_rate": untraceable_rate(items),
                "routing_accuracy": mean([r[name]["routing_correct"] for r in rows]),
                "median_response_time_s": round(statistics.median([r[name]["latency_s"] for r in rows]), 2),
                **({"hit_rate@5": agg_retrieval([i["retrieval"] for i in items])["hit_rate@5"]} if name == "plain_rag" else {}),
            }

    # --- Validity: a rate-limited run silently falls back to another model or to offline mode,
    # which makes the comparison meaningless. Record it so nobody quotes such a run by mistake.
    problems = []
    sys_models = {r["system"]["model"] for r in ans_rows}
    # The configured fallback is the same model family and counts as a real LLM answer; offline mode does not.
    allowed = {settings.LLM_MODEL, settings.LLM_FALLBACK_MODEL}
    if sys_models - allowed:
        problems.append(f"system answers came from {sorted(m for m in sys_models if m)} instead of {sorted(allowed)}")
    summary["fallback_model_answers"] = sum(r["system"]["model"] == settings.LLM_FALLBACK_MODEL for r in ans_rows)
    for name in ("plain_llm", "plain_rag"):
        offline = sum(r[name]["offline"] for r in rows if name in r)
        if offline:
            problems.append(f"{offline} {name} answers fell back to offline mode (no LLM)")
    summary["valid"] = not problems
    summary["validity_problems"] = problems
    if problems:
        print("\nWARNING: this run is NOT valid for reporting:\n  - " + "\n  - ".join(problems)
              + "\n  Usually an API rate limit or quota on the free tier. Re-run later.")

    # --- Save
    out_dir = ROOT / "evaluation" / "results"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "latest.json").write_text(json.dumps({"summary": summary, "rows": rows}, indent=2, default=str),
                                         encoding="utf-8")
    (out_dir / "latest_summary.md").write_text(render_markdown(summary, test, rows), encoding="utf-8")
    print(render_markdown(summary, test, rows))
    print(f"\nSaved: {out_dir / 'latest.json'} and latest_summary.md")


def render_markdown(s, test, rows):
    m1, m2, m3, m4 = s["M1"], s["M2"], s["M3"], s["M4"]
    L = [f"# Evaluation results ({s['run_at']})", ""]
    if not s.get("valid", True):
        L += ["> **NOT VALID FOR REPORTING:** " + "; ".join(s["validity_problems"])
              + ". Usually an API rate limit or quota; re-run when it has recovered.", ""]
    L += [
         f"Test set: {s['queries']} queries ({s['answerable']} answerable, {s['should_refuse']} should be refused). "
         f"Model: {s['model']} (fallback {s['fallback_model']}); models that answered: {', '.join(s['models_used']) or 'n/a'}.", "",
         "## Module metrics", "", "| Module | Metric | Value |", "|---|---|---|",
         f"| M1 | Documents / pages / chunks indexed | {m1['documents']} / {m1['pages']} / {m1['chunks_indexed']} |"]
    if m1["index_build"]:
        ib = m1["index_build"]
        L.append(f"| M1 | Index build time (load + chunk + embed) | {ib['total_s']} s (embedding {ib['embed_and_store_s']} s) |")
    L += [f"| M1 | Retrieval hit rate@5 (expected document) | {pct(m1['hit_rate@5'])} |",
          f"| M1 | Page hit rate@5 (expected page) | {pct(m1['page_hit_rate@5'])} |",
          f"| M2 | Context precision@5 (chunks from expected document) | {pct(m2['precision@5'])} |",
          f"| M2 | MRR | {m2['mrr']} |",
          f"| M2 | Faithfulness (numbers backed by evidence) | {pct(m2['faithfulness'])} of {m2['numbers_checked']} numbers |",
          f"| M2 | Citation accuracy (cited numbers found in cited source or calculator) | {pct(m2['citation_accuracy'])} of {m2['numbers_with_citation']} |",
          f"| M3 | Routing accuracy (answer vs refuse) | {pct(m3['routing_accuracy'])} |",
          f"| M3 | Tool selection (expected tool called) | {pct(m3['tool_selection_accuracy'])} |",
          f"| M3 | Tool-call success rate | {pct(m3['tool_call_success_rate'])} of {m3['tool_calls']} calls |",
          f"| M3 | Mean latency per query | {m3['mean_latency_s']} s |",
          f"| M3 | Answers revised by the evaluator-optimizer loop | {m3.get('answers_revised', 'n/a')} of {s['answerable']} |",
          f"| M3 | Final answers still flagged by verification | {m3.get('final_answers_flagged', 'n/a')} of {s['answerable']} |",
          f"| M4 | Answer correctness (key-fact recall) | {pct(m4['answer_correctness_key_fact_recall'])} |",
          f"| M4 | Median response time | {m4['median_response_time_s']} s |",
          f"| M4 | Numbers not traceable to the source document | {pct(m4['untraceable_number_rate'])} |", ""]
    rc = m2["retrieval_comparison_question_only"]
    L += ["## Retrieval comparison (question text only, top 5)", "",
          "| Retriever | Hit rate@5 | Page hit@5 | MRR | Precision@5 |", "|---|---|---|---|---|"]
    for k, v in rc.items():
        L.append(f"| {k} | {pct(v['hit_rate@5'])} | {pct(v['page_hit_rate@5'])} | {v['mrr']} | {pct(v['precision@5'])} |")
    L.append(f"| full system (planner queries + target docs) | {pct(m1['hit_rate@5'])} | {pct(m1['page_hit_rate@5'])} | {m2['mrr']} | {pct(m2['precision@5'])} |")
    if "baselines" in s:
        b = s["baselines"]
        L += ["", "## Baseline vs system", "",
              "| Metric | Plain LLM | Plain RAG | Our system |", "|---|---|---|---|",
              f"| Answer correctness (key-fact recall) | {pct(b['plain_llm']['answer_correctness_key_fact_recall'])} | {pct(b['plain_rag']['answer_correctness_key_fact_recall'])} | {pct(m4['answer_correctness_key_fact_recall'])} |",
              f"| Numbers not traceable to source | {pct(b['plain_llm']['untraceable_number_rate'])} | {pct(b['plain_rag']['untraceable_number_rate'])} | {pct(m4['untraceable_number_rate'])} |",
              f"| Routing accuracy (refuses off-topic) | {pct(b['plain_llm']['routing_accuracy'])} | {pct(b['plain_rag']['routing_accuracy'])} | {pct(m3['routing_accuracy'])} |",
              f"| Citations to source passages | none | none | yes, checked |",
              f"| Median response time | {b['plain_llm']['median_response_time_s']} s | {b['plain_rag']['median_response_time_s']} s | {m4['median_response_time_s']} s |"]
    L += ["", "## Per query", "", "| ID | Routing | Key facts | Hit@5 | Verification | Revised | Tools | Latency |", "|---|---|---|---|---|---|---|---|"]
    for q, r in zip(test, rows):
        sy = r["system"]
        L.append(f"| {q['id']} | {'ok' if sy['routing_correct'] else 'WRONG'} | {pct(sy.get('key_fact_recall'))} | "
                 f"{('yes' if sy['retrieval']['hit'] else 'no') if 'retrieval' in sy else '-'} | {sy['verification']['status']} | "
                 f"{'yes' if sy['verification'].get('revisions') else '-'} | "
                 f"{', '.join(t['name'] for t in sy['tool_calls']) or '-'} | {sy['latency_s']} s |")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
