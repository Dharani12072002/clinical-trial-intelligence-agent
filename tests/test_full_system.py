"""
Automated Comprehensive Test Suite for Clinical Trial Intelligence Agent.
Covers:
- Vector Store Persistence & Chunk Count (store matches the chunked corpus)
- Cosine Distance & Similarity Metric Bounds
- Metadata Filtering & Trial Isolation
- Full 5-Agent LangGraph Workflow Execution
- Source Document and Page Citations
- Fact Verification Engine
- FastAPI Health & Query Endpoints
"""

import pytest
from fastapi.testclient import TestClient

from backend.app.core.config import settings
from backend.app.ingestion.chunking import DocumentChunker
from backend.app.ingestion.pdf_loader import PDFLoader
from backend.app.ingestion.vector_store import ClinicalVectorStore
from backend.app.agents.workflow import clinical_workflow
from backend.app.main import app

@pytest.fixture(scope="session")
def vector_store():
    return ClinicalVectorStore()

def test_vector_store_persistence(vector_store):
    # The store must hold exactly the chunks the current PDFs and chunk settings produce,
    # with matching IDs, so it is never stale after the corpus or settings change.
    docs = PDFLoader().load_corpus()
    expected = DocumentChunker(settings.CHUNK_SIZE, settings.CHUNK_OVERLAP).chunk_corpus(
        docs, strategy="recursive", chunk_size=settings.CHUNK_SIZE, chunk_overlap=settings.CHUNK_OVERLAP
    )
    stored_ids = set(vector_store.collection.get(include=[])["ids"])
    assert len(expected) > 0
    assert stored_ids == {c.chunk_id for c in expected}, (
        f"Vector store is out of date: {len(stored_ids)} stored vs {len(expected)} expected chunks. "
        "Re-run: python -m backend.app.ingestion.ingest_pipeline --reingest"
    )
    assert vector_store.embedding_dim == 384, f"Expected 384 dimensions, got {vector_store.embedding_dim}"

def test_similarity_score_bounds(vector_store):
    res = vector_store.query("semaglutide cardiovascular outcomes", top_k=3)
    assert len(res) > 0
    for r in res:
        assert -1.0 <= r["similarity"] <= 1.0, f"Similarity {r['similarity']} out of [-1, 1]"
        assert r["distance"] >= 0.0, f"Distance {r['distance']} negative"
        assert "doc_name" in r and "page_number" in r and "chunk_id" in r

def test_metadata_filtering(vector_store):
    res = vector_store.query(
        "hazard ratio MACE",
        top_k=3,
        where={"category": "Clinical Trial"}
    )
    assert len(res) > 0
    for r in res:
        assert r["category"] == "Clinical Trial"

def test_langgraph_workflow_execution():
    state_in = {
        "question": "What were the primary MACE outcomes for Semaglutide in SUSTAIN-6?",
        "pico_elements": {},
        "search_queries": [],
        "retrieved_chunks": [],
        "evidence_sufficient": False,
        "synthesized_findings": [],
        "verification_report": {},
        "final_answer": "",
        "workflow_steps": [],
        "error": None
    }
    result = clinical_workflow.invoke(state_in)
    
    assert result["evidence_sufficient"] is True
    assert len(result["retrieved_chunks"]) > 0
    assert len(result["workflow_steps"]) >= 5
    assert result["verification_report"]["status"] in ["PASSED", "FLAGGED_DISCREPANCIES"]
    assert "Disclaimer" in result["final_answer"]
    assert "Page" in result["final_answer"]

def test_empty_question_is_rejected_with_a_reason():
    client = TestClient(app)
    for question in ("", "   "):
        res = client.post("/api/query", json={"question": question})
        assert res.status_code == 400
        assert "empty" in res.json()["detail"].lower()  # the UI shows this detail to the user


def test_fastapi_endpoints():
    client = TestClient(app)
    
    # 1. Health check
    h_res = client.get("/api/health")
    assert h_res.status_code == 200
    assert h_res.json()["status"] == "HEALTHY"
    
    # 2. Frontend index
    idx_res = client.get("/")
    assert idx_res.status_code == 200
    assert "Clinical Trial Intelligence Agent" in idx_res.text
    
    # 3. Clinical query
    q_res = client.post("/api/query", json={"question": "Did Liraglutide reduce mortality in LEADER?"})
    assert q_res.status_code == 200
    data = q_res.json()
    assert data["evidence_sufficient"] is True
    assert len(data["retrieved_chunks"]) > 0
    assert len(data["workflow_steps"]) >= 4
    assert len(data["final_answer"]) > 50
