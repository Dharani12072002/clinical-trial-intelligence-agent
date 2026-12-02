from pathlib import Path
from typing import Dict, List, Optional, Any
import chromadb
from chromadb.config import Settings as ChromaSettings
from sentence_transformers import SentenceTransformer
import numpy as np

from backend.app.core.config import settings
from backend.app.core.logging import get_logger
from backend.app.ingestion.chunking import ChunkData

logger = get_logger("vector_store")

class ClinicalVectorStore:
    """Enterprise persistent ChromaDB vector store using all-MiniLM-L6-v2 embeddings."""

    def __init__(
        self,
        persist_dir: Optional[Path] = None,
        collection_name: Optional[str] = None,
        model_name: Optional[str] = None
    ):
        persist = Path(persist_dir or settings.CHROMA_PERSIST_DIR)
        # Relative paths are resolved against the project root, not the current directory.
        self.persist_dir = persist if persist.is_absolute() else settings.PROJECT_ROOT / persist
        self.persist_dir.mkdir(parents=True, exist_ok=True)
        self.collection_name = collection_name or settings.COLLECTION_NAME
        self.model_name = model_name or settings.EMBEDDING_MODEL_NAME

        logger.info(f"Loading SentenceTransformer model: {self.model_name}...")
        self.embedding_model = SentenceTransformer(self.model_name)
        self.embedding_dim = self.embedding_model.get_sentence_embedding_dimension()
        logger.info(f"Model loaded. Embedding dimension: {self.embedding_dim} (Target: 384)")

        # Initialize ChromaDB persistent client
        self.client = chromadb.PersistentClient(
            path=str(self.persist_dir),
            settings=ChromaSettings(anonymized_telemetry=False)
        )
        
        # Ensure cosine distance space
        self.collection = self.client.get_or_create_collection(
            name=self.collection_name,
            metadata={"hnsw:space": "cosine"}
        )
        logger.info(
            f"ChromaDB collection '{self.collection_name}' ready at {self.persist_dir}. "
            f"Existing items: {self.collection.count()}"
        )

    def index_chunks(self, chunks: List[ChunkData], batch_size: int = 64) -> int:
        """Embeds and upserts chunks into persistent ChromaDB store."""
        if not chunks:
            logger.warning("No chunks provided for indexing.")
            return 0

        logger.info(f"Indexing {len(chunks)} clinical chunks...")
        texts = [c.text for c in chunks]
        
        # Generate 384-dim embeddings
        embeddings = self.embedding_model.encode(
            texts,
            batch_size=batch_size,
            show_progress_bar=False,
            convert_to_numpy=True,
            normalize_embeddings=True
        ).tolist()

        ids = [c.chunk_id for c in chunks]
        metadatas = [c.to_metadata() for c in chunks]

        # Batch upsert to ChromaDB
        total = len(chunks)
        for i in range(0, total, batch_size):
            end_idx = min(i + batch_size, total)
            self.collection.upsert(
                ids=ids[i:end_idx],
                embeddings=embeddings[i:end_idx],
                metadatas=metadatas[i:end_idx],
                documents=texts[i:end_idx]
            )

        indexed_count = self.collection.count()
        logger.info(f"Successfully indexed {len(chunks)} chunks. Total collection count: {indexed_count}")
        return len(chunks)

    def query(
        self,
        query_text: str,
        top_k: int = 5,
        where: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """Queries ChromaDB using cosine distance and computes explicit similarity scores."""
        query_embedding = self.embedding_model.encode(
            [query_text],
            convert_to_numpy=True,
            normalize_embeddings=True
        ).tolist()

        query_kwargs = {
            "query_embeddings": query_embedding,
            "n_results": min(top_k, max(1, self.collection.count())),
            "include": ["metadatas", "documents", "distances"]
        }
        if where:
            query_kwargs["where"] = where

        results = self.collection.query(**query_kwargs)
        
        output: List[Dict[str, Any]] = []
        if not results or not results["ids"] or not results["ids"][0]:
            return output

        for rank, (chunk_id, doc_text, meta, dist) in enumerate(
            zip(results["ids"][0], results["documents"][0], results["metadatas"][0], results["distances"][0]),
            start=1
        ):
            # For Cosine distance space in ChromaDB:
            # Distance d = 1 - cosine_similarity (for normalized vectors, d in [0, 2])
            # Similarity S = 1.0 - d
            cosine_similarity = round(1.0 - dist, 4)

            output.append({
                "rank": rank,
                "chunk_id": chunk_id,
                "doc_name": meta.get("doc_name", ""),
                "doc_id": meta.get("doc_id", ""),
                "category": meta.get("category", ""),
                "page_number": meta.get("page_number", 0),
                "text": doc_text,
                "distance": round(float(dist), 4),
                "similarity": float(cosine_similarity),
                "metric": "cosine"
            })

        return output

    def get_all_chunks(self) -> List[ChunkData]:
        """Load every stored chunk back as ChunkData (used to build the BM25 index)."""
        data = self.collection.get(include=["documents", "metadatas"])
        chunks = []
        for cid, text, meta in zip(data["ids"], data["documents"], data["metadatas"]):
            chunks.append(ChunkData(
                chunk_id=cid,
                doc_id=meta.get("doc_id", ""),
                doc_name=meta.get("doc_name", ""),
                category=meta.get("category", ""),
                page_number=meta.get("page_number", 0),
                chunk_index=meta.get("chunk_index", 0),
                strategy=meta.get("strategy", ""),
                text=text,
                char_count=meta.get("char_count", len(text)),
                word_count=meta.get("word_count", len(text.split())),
            ))
        chunks.sort(key=lambda c: c.chunk_id)
        return chunks

    def cosine_similarities(self, query_text: str, chunk_ids: List[str]) -> Dict[str, float]:
        """Cosine similarity between the query and specific stored chunks."""
        if not chunk_ids:
            return {}
        q = self.embedding_model.encode([query_text], convert_to_numpy=True, normalize_embeddings=True)[0]
        data = self.collection.get(ids=list(chunk_ids), include=["embeddings"])
        out = {}
        for cid, emb in zip(data["ids"], data["embeddings"]):
            v = np.asarray(emb, dtype=float)
            out[cid] = round(float(np.dot(q, v) / (np.linalg.norm(v) or 1.0)), 4)
        return out

    def get_stats(self) -> Dict[str, Any]:
        count = self.collection.count()
        return {
            "collection_name": self.collection_name,
            "persist_dir": str(self.persist_dir),
            "embedding_model": self.model_name,
            "embedding_dimension": self.embedding_dim,
            "total_indexed_chunks": count
        }
