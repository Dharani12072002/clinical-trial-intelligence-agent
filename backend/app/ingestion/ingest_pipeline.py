"""
Ingestion Pipeline — Phase 2
Loads 9 T2D clinical trial PDFs, chunks with Recursive(1600,160),
embeds with all-MiniLM-L6-v2 (384-dim), and upserts to persistent ChromaDB.
"""

import sys
import time
from pathlib import Path

# Ensure project root is on path
PROJECT_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PROJECT_ROOT))

def run_ingestion(force_reingest: bool = False) -> dict:
    from backend.app.core.logging import get_logger
    from backend.app.core.config import settings
    from backend.app.ingestion.pdf_loader import PDFLoader
    from backend.app.ingestion.chunking import ClinicalChunker
    from backend.app.ingestion.vector_store import ClinicalVectorStore

    logger = get_logger("ingest_pipeline")
    start_time = time.time()
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    print("=" * 65)
    print("   CLINICAL TRIAL INTELLIGENCE — INGESTION PIPELINE")
    print("   Phase 2: Embedding Generation & ChromaDB Indexing")
    print("=" * 65)

    # ── 1. Load PDFs ──────────────────────────────────────────────
    loader = PDFLoader(raw_data_dir=settings.DATA_DIR)
    docs = loader.load_all()
    print(f"\n[1/4] PDF Loading Complete")
    print(f"      Documents loaded : {len(docs)}")
    total_pages = sum(d.total_pages for d in docs)
    print(f"      Total pages      : {total_pages}")

    # ── 2. Chunk ──────────────────────────────────────────────────
    chunker = ClinicalChunker(
        chunk_size=settings.CHUNK_SIZE,
        chunk_overlap=settings.CHUNK_OVERLAP
    )
    all_chunks = []
    for doc in docs:
        chunks = chunker.chunk_document(doc, strategy="recursive")
        all_chunks.extend(chunks)

    print(f"\n[2/4] Chunking Complete")
    print(f"      Strategy         : RecursiveCharacterTextSplitter")
    print(f"      Chunk size       : {settings.CHUNK_SIZE}")
    print(f"      Chunk overlap    : {settings.CHUNK_OVERLAP}")
    print(f"      Chunks produced  : {len(all_chunks)}")
    print(f"      Baseline target  : ~614  (Delta = {len(all_chunks) - 614:+d})")

    # ── 3. Build Vector Store ─────────────────────────────────────
    vs = ClinicalVectorStore(
        persist_dir=settings.CHROMA_PERSIST_DIR,
        collection_name=settings.COLLECTION_NAME,
        model_name=settings.EMBEDDING_MODEL_NAME
    )

    # Check if already indexed
    existing = vs.collection.count()
    print(f"\n[3/4] Vector Store Initialization")
    print(f"      Persist directory: {vs.persist_dir}")
    print(f"      Collection name  : {settings.COLLECTION_NAME}")
    print(f"      Embedding model  : {settings.EMBEDDING_MODEL_NAME}")
    print(f"      Embedding dim    : {vs.embedding_dim}")
    print(f"      Pre-existing docs: {existing}")

    if existing == len(all_chunks) and not force_reingest:
        print(f"\n  [SKIP] Collection already contains {existing} chunks.")
        print(f"         Set force_reingest=True to re-index.")
    else:
        if force_reingest and existing > 0:
            print(f"\n  [RESET] Clearing existing {existing} chunks...")
            vs.client.delete_collection(settings.COLLECTION_NAME)
            import chromadb
            from chromadb.config import Settings as ChromaSettings
            vs.collection = vs.client.get_or_create_collection(
                name=settings.COLLECTION_NAME,
                metadata={"hnsw:space": "cosine"}
            )

        print(f"\n  Embedding {len(all_chunks)} chunks...")
        t_embed = time.time()
        indexed = vs.index_chunks(all_chunks, batch_size=64)
        embed_time = time.time() - t_embed
        print(f"  Embedding time   : {embed_time:.1f}s")
        print(f"  Chunks indexed   : {indexed}")

    # ── 4. Verification ───────────────────────────────────────────
    final_count = vs.collection.count()
    elapsed = time.time() - start_time

    print(f"\n[4/4] Verification")
    print(f"      Collection count : {final_count}")
    print(f"      Expected         : {len(all_chunks)} (one per chunk)  ({'PASS' if final_count == len(all_chunks) else 'FAIL'})")
    print(f"      Total elapsed    : {elapsed:.1f}s")

    # Quick sanity query
    sample_results = vs.query(
        "MACE-3 composite outcome liraglutide cardiovascular",
        top_k=3
    )
    print(f"\n  Sanity Query: 'MACE-3 liraglutide cardiovascular'")
    for r in sample_results:
        print(f"    Rank {r['rank']}: {r['doc_name'][:50]}")
        print(f"             Page {r['page_number']} | Dist={r['distance']:.4f} | Sim={r['similarity']:.4f}")

    print("\n" + "=" * 65)
    print("  INGESTION PIPELINE COMPLETE")
    print("=" * 65)

    return {
        "documents": len(docs),
        "chunks": len(all_chunks),
        "indexed": final_count,
        "embedding_dim": vs.embedding_dim,
        "elapsed_seconds": round(elapsed, 1)
    }


if __name__ == "__main__":
    result = run_ingestion(force_reingest="--reingest" in sys.argv)
    print(f"\nResult: {result}")
