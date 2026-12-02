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
    client._groq_client = None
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


# --- Paths and Groq settings ----------------------------------------------------

def test_paths_resolve_from_any_directory(tmp_path, monkeypatch):
    from backend.app.core.config import settings
    from backend.app.ingestion.pdf_loader import PDFLoader
    monkeypatch.chdir(tmp_path)
    assert settings.DATA_DIR.is_absolute() and settings.CHROMA_PERSIST_DIR.is_absolute()
    assert len(PDFLoader(raw_data_dir="data/raw").load_corpus()) == 9


class _FakeGroq:
    """Stands in for groq.Groq: fails for the listed models, records calls."""
    def __init__(self, fail_models, error):
        self.calls = []
        fake = self

        class Completions:
            def create(self, model, messages, temperature, max_tokens):
                fake.calls.append((model, temperature))
                if model in fail_models:
                    raise error
                msg = type("M", (), {"content": f"answer from {model}"})
                return type("R", (), {"choices": [type("C", (), {"message": msg})], "usage": None})

        self.chat = type("Chat", (), {"completions": Completions()})()


def test_groq_falls_back_to_second_model_with_configured_temperature():
    from backend.app.core.config import settings
    client = ClinicalLLMClient()
    client._groq_client = _FakeGroq({client.model}, RuntimeError("model overloaded"))
    res = client.generate(prompt="hi")
    assert not res.is_fallback and res.model == client.fallback_model
    assert [m for m, _ in client._groq_client.calls] == [client.model, client.fallback_model]
    assert all(t == settings.GROQ_TEMPERATURE for _, t in client._groq_client.calls)


def test_groq_auth_error_switches_to_extractive_mode():
    class AuthenticationError(Exception):
        pass
    client = ClinicalLLMClient()
    fake = _FakeGroq({client.model, client.fallback_model}, AuthenticationError("Invalid API Key"))
    client._groq_client = fake
    res = client.generate(prompt="Question: x", retrieved_context=[{"text": "HR 0.5", "doc_name": "d", "page_number": 1}])
    assert res.is_fallback and len(fake.calls) == 1 and not client.is_live


def test_citation_variants_are_normalized():
    from backend.app.core.evidence import normalize_citations
    assert normalize_citations("HR 0.74\u3010S3\u3011\u3010S5\u3011 and [S1, S2] and [S4; 6]") == \
        "HR 0.74[S3][S5] and [S1][S2] and [S4][S6]"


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
