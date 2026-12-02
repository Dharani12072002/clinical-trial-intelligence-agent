"""
U2_T09 — Introduction to Vector Databases
Demonstrates ChromaDB initialization, persistent storage, collection
statistics, and a basic semantic query using 384-dim embeddings.
Topic: Unit 2, Topic 9 | PPT Slide: 15
"""

import sys
import os
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))
os.chdir(PROJECT_ROOT)

def main():
    sys.stdout.reconfigure(encoding="utf-8")

    from backend.app.ingestion.vector_store import ClinicalVectorStore
    from academic_deliverables.utils.screenshot_capturer import capture_output

    lines = []

    def out(s=""):
        print(s)
        lines.append(s)

    out("=" * 68)
    out("  U2_T09 — Introduction to Vector Databases")
    out("  Course: 24DSC009 | RAG and Agentic AI Systems | Slide 15")
    out("=" * 68)
    out()
    out("CONCEPT: A vector database stores high-dimensional numerical")
    out("representations (embeddings) of text, enabling semantic search")
    out("by measuring geometric distance between vectors rather than")
    out("exact keyword matching.")
    out()
    out("[1/4] ChromaDB Architecture Overview")
    out("  ┌─────────────────────────────────────────┐")
    out("  │  ChromaDB Persistent Store               │")
    out("  │  ┌─────────────────────────────────────┐ │")
    out("  │  │  Collection: clinical_trials_t2d    │ │")
    out("  │  │  ┌──────────────┬──────────────┐    │ │")
    out("  │  │  │  HNSW Index  │  Metadata    │    │ │")
    out("  │  │  │  (cosine)    │  (JSON)      │    │ │")
    out("  │  │  └──────────────┴──────────────┘    │ │")
    out("  │  │  Embedding dim: 384                  │ │")
    out("  │  │  Distance space: cosine              │ │")
    out("  │  └─────────────────────────────────────┘ │")
    out("  └─────────────────────────────────────────┘")
    out()
    out("[2/4] Initializing ClinicalVectorStore...")

    t0 = time.time()
    vs = ClinicalVectorStore(
        persist_dir=Path("data/chromadb"),
        collection_name="clinical_trials_t2d",
        model_name="sentence-transformers/all-MiniLM-L6-v2"
    )
    init_time = time.time() - t0

    stats = vs.get_stats()
    out(f"  Collection name  : {stats['collection_name']}")
    out(f"  Persist directory: {stats['persist_dir']}")
    out(f"  Embedding model  : {stats['embedding_model']}")
    out(f"  Embedding dim    : {stats['embedding_dimension']}  [Target: 384]")
    out(f"  Total chunks     : {stats['total_indexed_chunks']}")
    out(f"  Init time        : {init_time:.2f}s")
    out()

    if stats["total_indexed_chunks"] < 100:
        out("  [INFO] Collection appears empty or sparse.")
        out("         Run: python backend/app/ingestion/ingest_pipeline.py")
        out("         to build the full ChromaDB index first.")
        out()

    out("[3/4] Performing Semantic Query (no keyword matching)")
    out("  Query: 'cardiovascular mortality liraglutide LEADER trial'")
    results = vs.query(
        "cardiovascular mortality liraglutide LEADER trial",
        top_k=3
    )
    if results:
        out()
        out(f"  {'Rank':<4} {'Similarity':>10} {'Distance':>9}  {'Source Document':<40} {'Pg':>3}")
        out("  " + "-" * 72)
        for r in results:
            doc = r["doc_name"][:38]
            out(f"  {r['rank']:<4} {r['similarity']:>10.4f} {r['distance']:>9.4f}  {doc:<40} {r['page_number']:>3}")
        out()
        out("  Note: ChromaDB cosine space: d in [0,2], Similarity S = 1.0 - d")
        out()
        out("  Top result excerpt:")
        top_text = results[0]["text"][:300].replace("\n", " ")
        out(f"  \"{top_text}...\"")
    else:
        out("  No results — collection may be empty. Run ingest_pipeline.py first.")

    out()
    out("[4/4] Key Vector DB Concepts Demonstrated")
    out("  ✓ Persistent storage (data survives process restarts)")
    out("  ✓ HNSW index (Hierarchical Navigable Small World)")
    out("  ✓ Cosine distance space (d ∈ [0,2])")
    out("  ✓ Metadata filtering (doc_name, page_number, chunk_id)")
    out("  ✓ 384-dimensional all-MiniLM-L6-v2 embeddings")
    out()
    out("=" * 68)
    out("  U2_T09 COMPLETE — Vector DB Introduction Demonstrated")
    out("=" * 68)

    # Capture screenshot
    ss_path = Path("academic_deliverables/screenshots/unit2/U2_T09_Vector_DB_Intro.png")
    capture_output("\n".join(lines), str(ss_path))
    print(f"\n[SCREENSHOT] Saved: {ss_path}")
    sz = ss_path.stat().st_size
    print(f"             Size: {sz:,} bytes")


if __name__ == "__main__":
    main()
