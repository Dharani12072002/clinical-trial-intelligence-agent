"""
Tests that answers are grounded in retrieved text and that verification catches
numbers and citations that are not supported by the retrieved passages.
"""

from backend.app.core.evidence import (
    citation_segments, extract_numeric_claims, extract_statistics, find_claim_source,
)
from backend.app.core.llm_client import ClinicalLLMClient, ClinicalLLMResponse
import backend.app.agents.workflow as wf

SUSTAIN_Q = "What were the primary MACE outcomes for Semaglutide in SUSTAIN-6?"


def test_extract_statistics_handles_pdf_formatting():
    text = "Hazard ratio, 0.74 (95% CI, 0.58–0.95) P<0.001 for noninferiority P = 0.02"
    stats = {(s["type"], s["value"]) for s in extract_statistics(text)}
    assert ("Hazard Ratio", "0.74") in stats
    assert ("95% CI", "0.58 to 0.95") in stats
    assert ("P value", "P = 0.02") in stats


def test_claim_matching_respects_number_boundaries():
    assert extract_numeric_claims("HR 0.74 (95% CI, 0.58 to 0.95); 6.6% [S1] page 3") == ["0.74", "0.58", "0.95", "6.6%"]
    assert find_claim_source("0.02", [{"text": "P = .02"}])
    assert not find_claim_source("0.7", [{"text": "hazard ratio 0.74"}])


def test_offline_fallback_uses_only_retrieved_text():
    client = ClinicalLLMClient()
    client._models = []
    chunk = {"doc_name": "Doc.pdf", "page_number": 3, "text": "The hazard ratio was 0.91 (95% CI, 0.80 to 1.04)."}
    res = client.generate(prompt="x", question=SUSTAIN_Q, retrieved_context=[chunk])
    assert res.is_fallback
    assert "0.91" in res.content and "0.80 to 1.04" in res.content
    # No built-in trial numbers may leak into the answer.
    assert "0.74" not in res.content and "0.58" not in res.content


def _stub(text):
    class Stub:
        is_live = True

        def generate(self, prompt, system_prompt=None, **kw):
            content = '{"off_topic": false, "queries": []}' if "JSON" in (system_prompt or "") else text
            return ClinicalLLMResponse(content=content, model="stub", prompt_tokens=0,
                                       completion_tokens=0, total_tokens=0, is_fallback=False)
    return Stub()


def test_verification_flags_unsupported_numbers_and_citations(monkeypatch):
    monkeypatch.setattr(wf, "run_tool_agent", lambda *a, **k: None)  # test the verifier with a fixed answer
    monkeypatch.setattr(wf, "_llm_client", _stub(
        "Semaglutide lowered the primary outcome (hazard ratio 0.74; 95% CI, 0.58 to 0.95) [S2]. "
        "Risk fell by 31.7% [S9]."
    ))
    result = wf.clinical_workflow.invoke({"question": SUSTAIN_Q, "workflow_steps": []})
    report = result["verification_report"]
    assert report["status"] == "FLAGGED_DISCREPANCIES"
    assert report["unverified_numbers"] == ["31.7%"]
    assert report["invalid_citations"] == ["S9"]
    assert "Verification warning" in result["final_answer"]


def test_grade_question_is_answered_from_grade_document():
    result = wf.clinical_workflow.invoke({"question": "Which drug kept HbA1c below 7% longest in GRADE?", "workflow_steps": []})
    assert result["evidence_sufficient"] is True
    assert all("Glycemia Reduction" in c["doc_name"] for c in result["retrieved_chunks"])


def test_off_topic_and_unrelated_questions_abstain():
    for q in ["What is Novo Nordisk's stock price?", "How do I bake sourdough bread?"]:
        result = wf.clinical_workflow.invoke({"question": q, "workflow_steps": []})
        assert result["verification_report"]["status"] == "ABSTAINED", q


# --- Cited-source verification ------------------------------------------------

def test_citation_segments_attach_citations_to_their_sentence():
    segs = citation_segments("HR was 0.74 (95% CI, 0.58 to 0.95). [S2] Stroke fell. HR 0.61 [S4].\n| HR | 0.98 | [S1] |")
    assert segs[0][1] == [2]
    assert segs[1][1] == [4] and segs[2][1] == [4]  # uncited sentence inherits the next citation
    assert segs[3][1] == [1]


def test_verification_flags_number_cited_to_wrong_source(monkeypatch):
    # Find a real hazard ratio, then cite it to a different retrieved passage.
    monkeypatch.setattr(wf, "run_tool_agent", lambda *a, **k: None)  # test the verifier with a fixed answer
    monkeypatch.setattr(wf, "_llm_client", _stub("placeholder"))
    base = wf.clinical_workflow.invoke({"question": SUSTAIN_Q, "workflow_steps": []})
    chunks = base["retrieved_chunks"]
    value, home = next(
        (s["value"], i) for i, c in enumerate(chunks, 1)
        for s in extract_statistics(c["text"]) if s["type"] == "Hazard Ratio"
        and not any(find_claim_source(s["value"], [o]) for j, o in enumerate(chunks, 1) if j != i)
    )
    wrong = 1 if home != 1 else 2
    monkeypatch.setattr(wf, "run_tool_agent", lambda *a, **k: None)  # test the verifier with a fixed answer
    monkeypatch.setattr(wf, "_llm_client", _stub(f"The hazard ratio was {value} [S{wrong}]."))
    report = wf.clinical_workflow.invoke({"question": SUSTAIN_Q, "workflow_steps": []})["verification_report"]
    assert report["status"] == "FLAGGED_DISCREPANCIES"
    assert report["misattributed_numbers"] == [f"{value} (cited S{wrong}, found in S{home})"]


# --- Hybrid retrieval -----------------------------------------------------------

def test_retrieval_uses_hybrid_bm25_and_dense():
    result = wf.clinical_workflow.invoke({"question": SUSTAIN_Q, "workflow_steps": []})
    chunks = result["retrieved_chunks"]
    assert all(c["strategy"] == "hybrid_bm25_dense_parent_rrf" and c["rrf_score"] > 0 for c in chunks)
    assert any(c["parent_rank"] is not None for c in chunks)
    assert all(-1.0 <= c["similarity"] <= 1.0 for c in chunks)
    assert any(c["bm25_rank"] is not None for c in chunks)


# --- Paths and LLM (Gemini) settings ----------------------------------------------------

def test_paths_resolve_from_any_directory(tmp_path, monkeypatch):
    from backend.app.core.config import settings
    from backend.app.ingestion.pdf_loader import PDFLoader
    monkeypatch.chdir(tmp_path)
    assert settings.DATA_DIR.is_absolute() and settings.CHROMA_PERSIST_DIR.is_absolute()
    assert len(PDFLoader(raw_data_dir="data/raw").load_corpus()) == 9


class _FakeChat:
    """Stands in for a LangChain chat model: fails with `error` or answers; records calls."""
    def __init__(self, model, error=None, calls=None):
        self.model, self.error, self.calls = model, error, calls if calls is not None else []

    def invoke(self, messages, **kwargs):
        self.calls.append(self.model)
        if self.error:
            raise self.error
        return type("AI", (), {"text": f"answer from {self.model}", "usage_metadata": None,
                               "response_metadata": {"model_name": self.model}})()


def test_llm_falls_back_to_second_gemini_model():
    client = ClinicalLLMClient()
    calls = []
    client._models = [_FakeChat(client.model, RuntimeError("503 UNAVAILABLE: high demand"), calls),
                      _FakeChat(client.fallback_model, None, calls)]
    res = client.generate(prompt="hi")
    assert not res.is_fallback and res.model == client.fallback_model
    assert calls == [client.model, client.fallback_model]


def test_rejected_api_key_switches_to_extractive_mode():
    client = ClinicalLLMClient()
    calls = []
    err = RuntimeError("400 INVALID_ARGUMENT: API key not valid. Please pass a valid API key. API_KEY_INVALID")
    client._models = [_FakeChat(client.model, err, calls), _FakeChat(client.fallback_model, err, calls)]
    res = client.generate(prompt="Question: x", retrieved_context=[{"text": "HR 0.5", "doc_name": "d", "page_number": 1}])
    assert res.is_fallback and calls == [client.model] and not client.is_live


def test_citation_variants_are_normalized():
    from backend.app.core.evidence import normalize_citations
    assert normalize_citations("HR 0.74\u3010S3\u3011\u3010S5\u3011 and [S1, S2] and [S4; 6]") == \
        "HR 0.74[S3][S5] and [S1][S2] and [S4][S6]"
    # Mixed source + calculator citations (Q5 in the final evaluation run) must keep the source.
    assert normalize_citations("26% (HR 0.74) [S1, Calc] and 【Calc, S2】") == \
        "26% (HR 0.74) [S1][Calc] and [Calc][S2]"


def test_citation_ranges_are_expanded():
    from backend.app.core.evidence import normalize_citations
    assert normalize_citations("HR 0.74 [S1-S3].") == "HR 0.74 [S1][S2][S3]."
    assert normalize_citations("see [S2–4] and [S1, S4-S5, Calc]") == "see [S2][S3][S4] and [S1][S4][S5][Calc]"
    # Not citations: plain numeric brackets and confidence intervals are left alone.
    assert normalize_citations("(HR 0.74 [0.58-0.95]) [1-3]") == "(HR 0.74 [0.58-0.95]) [1-3]"
    # Implausibly wide or reversed ranges are not expanded into dozens of sources.
    assert normalize_citations("[S1-S30]") == "[S1][S30]"


def _toy_hybrid():
    """Hybrid retriever over 6 toy chunks with a stub dense store (no ChromaDB, no model)."""
    from backend.app.ingestion.advanced_retrievers import HybridRetriever
    from backend.app.ingestion.chunking import ChunkData

    def chunk(cid, text):
        return ChunkData(chunk_id=cid, doc_id="d", doc_name="D.pdf", category="Clinical Trial", page_number=1,
                         chunk_index=0, strategy="recursive", text=text, char_count=len(text),
                         word_count=len(text.split()))

    chunks = [chunk("bm25_only", "liraglutide liraglutide leader trial outcome"),
              chunk("both", "leader liraglutide cardiovascular results"),
              chunk("dense_only", "glucagon-like peptide agonist heart events"),
              chunk("f1", "glycated hemoglobin target"), chunk("f2", "metformin dose"),
              chunk("f3", "renal function decline")]

    class StubStore:
        def query(self, query, top_k=5, where=None):
            return [{"chunk_id": "dense_only", "rank": 1, "similarity": 0.8},
                    {"chunk_id": "both", "rank": 2, "similarity": 0.7}]

        def cosine_similarities(self, query, ids):
            return {i: 0.1 for i in ids}

    return HybridRetriever(StubStore(), chunks)


def test_rrf_ranks_chunks_found_by_both_retrievers_first():
    from backend.app.core.config import settings
    hits = _toy_hybrid().retrieve("liraglutide leader", top_k=3)
    ranked = [h["chunk_id"] for h in hits]
    # "both" is BM25 #2 and dense #2: 0.5/62 + 0.5/62 beats a single first place (0.5/61).
    assert ranked[0] == "both" and set(ranked[1:]) == {"bm25_only", "dense_only"}
    k, w = settings.RRF_K, settings.RRF_BM25_WEIGHT
    assert hits[0]["rrf_score"] == round(w / (k + 2) + settings.RRF_DENSE_WEIGHT / (k + 2), 5)
    assert hits[0]["bm25_rank"] == 2 and hits[0]["dense_rank"] == 2
    # BM25-only hits still get a cosine similarity for the evidence gate.
    assert next(h for h in hits if h["chunk_id"] == "bm25_only")["similarity"] == 0.1


def test_rrf_weights_come_from_settings_and_can_be_overridden(monkeypatch):
    from backend.app.core.config import settings
    monkeypatch.setattr(settings, "RRF_DENSE_WEIGHT", 0.0)
    hits = _toy_hybrid().retrieve("liraglutide leader", top_k=3)
    # Dense ranking switched off via settings: dense-only hits score 0 and BM25's first place wins.
    assert hits[0]["chunk_id"] == "bm25_only"
    assert next(h for h in hits if h["chunk_id"] == "dense_only")["rrf_score"] == 0
    ranked = [h["chunk_id"] for h in _toy_hybrid().retrieve("liraglutide leader", top_k=3, dense_weight=0.5)]
    assert ranked[0] == "both"  # an explicit argument still wins over the setting


def test_outcome_reviewer_sees_calculator_inputs_and_checks_calc_sentences(monkeypatch):
    """The reviewer gets each calculator call's inputs and is not told to skip [Calc] sentences."""
    seen = {}

    class Reviewer:
        is_live = True

        def generate(self, prompt, system_prompt=None, **kw):
            seen["prompt"] = prompt
            return ClinicalLLMResponse(
                content='{"problems": [{"claim": "0.74 (0.51 to 1.08)", "issue": "CI is for nonfatal MI"}]}',
                model="stub", prompt_tokens=0, completion_tokens=0, total_tokens=0, is_fallback=False)

    monkeypatch.setattr(wf, "_llm_client", Reviewer())
    calls = [{"name": "hazard_ratio_to_risk_reduction", "ok": True,
              "args": {"hazard_ratio": 0.74, "ci_lower": 0.51, "ci_upper": 1.08}, "result": {"x": 1}},
             {"name": "search_trial_evidence", "ok": True, "args": {"query": "q"}, "result": "text"}]
    issues = wf._check_outcomes(
        "By what percentage did semaglutide lower the primary outcome?",
        "Risk fell by 26% (HR 0.74; 95% CI, 0.51 to 1.08) [S1][Calc].",
        [{"doc_name": "SUSTAIN-6.pdf", "page_number": 1, "text": "nonfatal MI 0.74 (0.51-1.08)"}], calls)
    assert issues and issues[0]["claim"].startswith("0.74")
    assert '"ci_lower": 0.51' in seen["prompt"] and "search_trial_evidence" not in seen["prompt"]
    assert "Ignore values cited as [Calc]" not in seen["prompt"]


def test_numbers_match_equivalent_spellings_and_skip_question_values():
    claims = extract_numeric_claims(
        "Kept HbA1c below 7 % [S3]. RMST 882 days; n=1,262; 2022 trial; see page 12; 4 drugs.",
        question="Which drug kept HbA1c below 7%?",
    )
    assert claims == ["882", "1,262"]
    assert find_claim_source("7%", [{"text": "less than 7.0%"}])
    assert find_claim_source("1,262", [{"text": "(N = 1262)"}])
    assert find_claim_source("0.95", [{"text": "0.58,0.95"}])
    assert not find_claim_source("82", [{"text": "882"}])
    assert not find_claim_source("262", [{"text": "1,262"}])


# --- LangChain tool calling ---------------------------------------------------

def test_calculator_tools_compute_correct_values():
    from backend.app.agents.tools import calculate_risk_reduction, hazard_ratio_to_risk_reduction
    # LEADER primary outcome: 608/4668 liraglutide vs 694/4672 placebo
    r = calculate_risk_reduction.invoke(
        {"control_events": 694, "control_total": 4672, "treatment_events": 608, "treatment_total": 4668})
    assert r["absolute_risk_reduction_percentage_points"] == 1.83
    assert r["number_needed_to_treat"] == 55
    h = hazard_ratio_to_risk_reduction.invoke({"hazard_ratio": 0.74, "ci_lower": 0.58, "ci_upper": 0.95})
    assert (h["relative_hazard_reduction_percent"], h["ci_reduction_percent_low"], h["ci_reduction_percent_high"]) == (26.0, 5.0, 42.0)


def test_calculator_rejects_invalid_input():
    import pytest
    from backend.app.agents.tools import risk_reduction
    with pytest.raises(ValueError):
        risk_reduction(10, 0, 5, 100)
    with pytest.raises(ValueError):
        risk_reduction(200, 100, 5, 100)


def test_search_tool_appends_new_sources_with_labels():
    from backend.app.agents.tools import build_search_tool
    sources = [{"chunk_id": "a", "doc_name": "A.pdf", "page_number": 1, "text": "x"}]
    found = [{"chunk_id": "a", "doc_name": "A.pdf", "page_number": 1, "text": "x"},
             {"chunk_id": "b", "doc_name": "B.pdf", "page_number": 2, "text": "y"}]
    tool = build_search_tool(sources, retrieve=lambda q, d: found, resolve_docs=lambda t: [])
    out = tool.invoke({"query": "anything"})
    assert "[S1] A.pdf" in out and "[S2] B.pdf" in out
    assert [s["chunk_id"] for s in sources] == ["a", "b"] and sources[1]["found_by_tool"]


def test_numbers_from_calculator_are_verified_as_computed(monkeypatch):
    """A derived number cited to [Calc] passes only if a calculator call produced it."""
    from backend.app.agents.tools import risk_reduction
    calls = [{"name": "calculate_risk_reduction", "ok": True, "args": {},
              "result": risk_reduction(694, 4672, 608, 4668)}]
    monkeypatch.setattr(wf, "run_tool_agent", lambda *a, **k: {
        "content": "Absolute risk reduction was 1.83% and NNT 55 [Calc]; invented reduction 9.99% [Calc].",
        "model": "stub", "tool_calls": calls})
    monkeypatch.setattr(wf, "_llm_client", _stub("unused"))
    report = wf.clinical_workflow.invoke(
        {"question": "What was the absolute risk reduction in LEADER?", "workflow_steps": []})["verification_report"]
    assert report["computed_numbers"] == ["1.83%", "55"]
    assert report["unverified_numbers"] == ["9.99%"]


# --- Pairing check, evaluator-optimizer loop, planner wording ----------------

def test_estimate_and_ci_must_appear_together_in_source():
    from backend.app.core.evidence import extract_stat_groups, find_group_source
    src = [{"text": "primary outcome (hazard ratio, 0.74; 95% confidence interval [CI], 0.58 to 0.95). "
                    "Nonfatal stroke: hazard ratio, 0.61 (95% CI, 0.38\u20130.99)"}]
    assert extract_stat_groups("HR 0.74 (0.58 \u2013 0.95) and 26% (5%-42%)") == [("0.74", "0.58", "0.95")]
    assert find_group_source(("0.74", "0.58", "0.95"), src)
    assert find_group_source(("0.61", "0.38", "0.99"), src)
    assert not find_group_source(("0.74", "0.38", "0.99"), src)  # real numbers, wrong pairing


def test_evaluator_optimizer_revises_a_mispaired_answer(monkeypatch):
    """First draft pairs a real HR with another outcome's CI; the verifier sends it back once."""
    drafts = iter([
        "Semaglutide lowered the primary outcome: hazard ratio 0.74 (0.38 to 0.99).",
        "Semaglutide lowered the primary outcome: hazard ratio 0.74 (0.58 to 0.95).",
    ])
    monkeypatch.setattr(wf, "run_tool_agent", lambda *a, **k: {"content": next(drafts), "model": "stub", "tool_calls": []})
    monkeypatch.setattr(wf, "_llm_client", _stub("unused"))
    result = wf.clinical_workflow.invoke({"question": SUSTAIN_Q, "workflow_steps": []})
    statuses = [s["status"] for s in result["workflow_steps"] if s["agent"] == "Verification Agent"]
    assert statuses == ["REVISION_REQUESTED", "PASSED"]
    assert result["verification_report"]["revisions"] == 1
    assert "0.58 to 0.95" in result["draft_answer"]


def test_revision_happens_at_most_once(monkeypatch):
    monkeypatch.setattr(wf, "run_tool_agent", lambda *a, **k: {
        "content": "Hazard ratio 0.74 (0.38 to 0.99).", "model": "stub", "tool_calls": []})
    monkeypatch.setattr(wf, "_llm_client", _stub("unused"))
    result = wf.clinical_workflow.invoke({"question": SUSTAIN_Q, "workflow_steps": []})
    report = result["verification_report"]
    assert report["status"] == "FLAGGED_DISCREPANCIES" and report["revisions"] == 1
    assert report["mispaired_statistics"] == ["0.74 (0.38 to 0.99)"]


def test_planner_recognises_multiple_risk_factor_wording():
    labels = [t["label"] for t in wf._match_topics(
        "Effect of dapagliflozin in patients with multiple risk factors but no established cardiovascular disease")]
    assert "Primary Prevention" in labels


def test_pairing_check_tolerates_manuscript_line_numbers():
    from backend.app.core.evidence import find_group_source
    assert find_group_source(("0.83", "0.73", "0.95"), [{"text": "(HHF/CVD; HR 0.83, 95% CI 0.73- 78 0.95), driven by"}])

