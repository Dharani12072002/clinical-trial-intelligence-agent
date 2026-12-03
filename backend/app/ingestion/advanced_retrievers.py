from typing import Dict, List, Optional, Any
from rank_bm25 import BM25Okapi
import re

from backend.app.core.config import settings
from backend.app.core.evidence import query_terms
from backend.app.core.logging import get_logger
from backend.app.ingestion.vector_store import ClinicalVectorStore
from backend.app.ingestion.chunking import ChunkData

logger = get_logger("advanced_retrievers")

class HybridRetriever:
    """Combines BM25 lexical keyword search with ChromaDB dense semantic search via RRF.

    With use_parent_retriever=True, small-to-big parent-document matches are fused in
    as a third ranking.
    """

    def __init__(self, vector_store: ClinicalVectorStore, chunks: List[ChunkData], use_parent_retriever: bool = False):
        self.vector_store = vector_store
        self.chunks = chunks
        self.parent_retriever = ParentDocumentRetriever(chunks) if use_parent_retriever else None
        self.chunk_map = {c.chunk_id: c for c in chunks}

        # Tokenize chunks for BM25
        self.corpus_tokens = [self._tokenize(c.text) for c in chunks]
        self.bm25 = BM25Okapi(self.corpus_tokens)
        logger.info(f"Initialized BM25 on {len(self.chunks)} chunks.")

    @staticmethod
    def _tokenize(text: str) -> List[str]:
        return re.findall(r"\b[a-zA-Z0-9_\-\.\%]+\b", text.lower())

    def retrieve(
        self,
        query: str,
        top_k: int = 5,
        bm25_weight: Optional[float] = None,
        dense_weight: Optional[float] = None,
        rrf_k: Optional[int] = None,
        parent_weight: Optional[float] = None,
        doc_names: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """Fuse BM25 and dense rankings with RRF.

        doc_names restricts both searches to those documents. Every result carries its
        cosine similarity to the query, including chunks found only by BM25. Weights and
        rrf_k default to the RRF_* settings (config.py / .env).
        """
        bm25_weight = settings.RRF_BM25_WEIGHT if bm25_weight is None else bm25_weight
        dense_weight = settings.RRF_DENSE_WEIGHT if dense_weight is None else dense_weight
        parent_weight = settings.RRF_PARENT_WEIGHT if parent_weight is None else parent_weight
        rrf_k = settings.RRF_K if rrf_k is None else rrf_k
        allowed = set(doc_names) if doc_names else None

        # 1. BM25 Search (chunks with no matching term are skipped)
        q_tokens = self._tokenize(query)
        bm25_scores = self.bm25.get_scores(q_tokens)
        eligible = [
            i for i in range(len(bm25_scores))
            if bm25_scores[i] > 0 and (allowed is None or self.chunks[i].doc_name in allowed)
        ]
        bm25_top_indices = sorted(eligible, key=lambda i: bm25_scores[i], reverse=True)[:top_k * 2]

        bm25_ranked = []
        for rank, idx in enumerate(bm25_top_indices, start=1):
            chunk = self.chunks[idx]
            bm25_ranked.append((chunk.chunk_id, rank, float(bm25_scores[idx])))

        # 2. Dense Semantic Search
        where = None
        if allowed:
            names = sorted(allowed)
            where = {"doc_name": names[0]} if len(names) == 1 else {"doc_name": {"$in": names}}
        dense_results = self.vector_store.query(query, top_k=top_k * 2, where=where)
        dense_ranked = [(r["chunk_id"], r["rank"], r["similarity"]) for r in dense_results]
        similarity = {r["chunk_id"]: r["similarity"] for r in dense_results}

        # 3. Small-to-big parent-document search (optional)
        parent_ranked = []
        if self.parent_retriever is not None:
            for r in self.parent_retriever.search_parent(query, top_k=top_k * 2, doc_names=doc_names):
                parent_ranked.append((r["parent_chunk_id"], r["rank"], r["child_score"]))

        # 4. Reciprocal Rank Fusion (RRF)
        rrf_scores: Dict[str, float] = {}
        for chunk_id, rank, _ in parent_ranked:
            rrf_scores[chunk_id] = rrf_scores.get(chunk_id, 0.0) + parent_weight * (1.0 / (rrf_k + rank))
        for chunk_id, rank, _ in bm25_ranked:
            rrf_scores[chunk_id] = rrf_scores.get(chunk_id, 0.0) + bm25_weight * (1.0 / (rrf_k + rank))
        for chunk_id, rank, _ in dense_ranked:
            rrf_scores[chunk_id] = rrf_scores.get(chunk_id, 0.0) + dense_weight * (1.0 / (rrf_k + rank))

        # Sort by fused RRF score
        sorted_chunks = sorted(rrf_scores.items(), key=lambda item: item[1], reverse=True)[:top_k]

        missing = [cid for cid, _ in sorted_chunks if cid not in similarity]
        similarity.update(self.vector_store.cosine_similarities(query, missing))
        bm25_rank = {cid: rank for cid, rank, _ in bm25_ranked}
        dense_rank = {cid: rank for cid, rank, _ in dense_ranked}
        parent_rank = {cid: rank for cid, rank, _ in parent_ranked}
        strategy = "hybrid_bm25_dense_parent_rrf" if self.parent_retriever else "hybrid_bm25_dense_rrf"

        fused_output = []
        for rank, (chunk_id, rrf_score) in enumerate(sorted_chunks, start=1):
            c = self.chunk_map[chunk_id]
            fused_output.append({
                "rank": rank,
                "chunk_id": chunk_id,
                "doc_id": c.doc_id,
                "doc_name": c.doc_name,
                "category": c.category,
                "page_number": c.page_number,
                "rrf_score": round(rrf_score, 5),
                "similarity": similarity.get(chunk_id, 0.0),
                "bm25_rank": bm25_rank.get(chunk_id),
                "dense_rank": dense_rank.get(chunk_id),
                "parent_rank": parent_rank.get(chunk_id),
                "text": c.text,
                "strategy": strategy
            })

        return fused_output


class ContextualCompressionRetriever:
    """Keeps only the sentences of a chunk that are relevant to the query, to cut prompt size."""

    def __init__(self, vector_store: Optional[ClinicalVectorStore] = None):
        self.vector_store = vector_store

    @staticmethod
    def compress_text(query: str, text: str, max_sentences: int = 6, keep_below_chars: int = 600) -> str:
        """Return the most relevant sentences in their original order, joined with " ... ".

        Sentences score by overlap with the query's content words, plus a boost for
        clinical statistics (hazard ratios, CIs, P values, percentages). Short chunks
        are returned whole.
        """
        if len(text) <= keep_below_chars:
            return text
        terms = query_terms(query)
        sentences = re.split(r"(?<=[.!?;])\s+", text)
        scored = []
        for idx, s in enumerate(sentences):
            words = set(re.findall(r"[a-z0-9][a-z0-9\-]+", s.lower()))
            overlap = len(terms & words)
            has_stat = bool(re.search(r"hazard ratio|HR|95\s*%\s*(?:CI|confidence)|P\s*[<=>]|\d+(?:\.\d+)?\s?%", s, re.I))
            score = overlap + (2 if has_stat else 0)
            if score > 0:
                scored.append((score, idx))
        keep = sorted(idx for _, idx in sorted(scored, key=lambda x: (-x[0], x[1]))[:max_sentences])
        return " ... ".join(sentences[i].strip() for i in keep) or text[:300]

    def compress_chunks(self, query: str, chunks: List[Dict[str, Any]], max_sentences: int = 6) -> List[Dict[str, Any]]:
        """Compress already-retrieved chunks (dicts with "text"); originals are not modified."""
        out = []
        for c in chunks:
            compressed = self.compress_text(query, c.get("text", ""), max_sentences=max_sentences)
            out.append({
                **c,
                "compressed_text": compressed,
                "original_char_count": len(c.get("text", "")),
                "compressed_char_count": len(compressed),
                "compression_ratio": round(len(compressed) / max(len(c.get("text", "")), 1), 2),
            })
        return out

    def retrieve_and_compress(self, query: str, top_k: int = 3) -> List[Dict[str, Any]]:
        if self.vector_store is None:
            raise ValueError("retrieve_and_compress needs a vector_store")
        return self.compress_chunks(query, self.vector_store.query(query, top_k=top_k), max_sentences=3)


class ParentDocumentRetriever:
    """Small-to-big retrieval: search 50-word child windows, return their full parent chunks.

    Child windows are ranked with BM25, so a precise local match (e.g. one sentence that
    names the outcome and the drug) can surface a parent chunk the full-chunk rankers miss.
    """

    def __init__(self, parent_chunks: List[ChunkData], window: int = 50, step: int = 35):
        self.parent_map = {c.chunk_id: c for c in parent_chunks}
        self.child_to_parent: Dict[str, str] = {}
        self.child_chunks: List[Dict[str, Any]] = []

        for parent in parent_chunks:
            words = parent.text.split()
            for i in range(0, max(len(words), 1), step):
                child_text = " ".join(words[i:i + window])
                child_id = f"{parent.chunk_id}_child_{i // step}"
                self.child_chunks.append({
                    "child_id": child_id,
                    "parent_id": parent.chunk_id,
                    "text": child_text,
                    "doc_name": parent.doc_name,
                    "page_number": parent.page_number
                })
                self.child_to_parent[child_id] = parent.chunk_id

        self.bm25 = BM25Okapi([HybridRetriever._tokenize(c["text"]) or ["_"] for c in self.child_chunks])
        logger.info(f"Generated {len(self.child_chunks)} child chunks from {len(parent_chunks)} parent chunks.")

    def search_parent(self, query: str, top_k: int = 3, doc_names: Optional[List[str]] = None) -> List[Dict[str, Any]]:
        allowed = set(doc_names) if doc_names else None
        scores = self.bm25.get_scores(HybridRetriever._tokenize(query))
        order = sorted(
            (i for i in range(len(scores))
             if scores[i] > 0 and (allowed is None or self.child_chunks[i]["doc_name"] in allowed)),
            key=lambda i: scores[i], reverse=True,
        )

        seen_parents = set()
        results = []
        for i in order:
            child = self.child_chunks[i]
            parent_id = child["parent_id"]
            if parent_id in seen_parents:
                continue
            seen_parents.add(parent_id)
            parent = self.parent_map[parent_id]
            results.append({
                "rank": len(results) + 1,
                "matched_child_id": child["child_id"],
                "parent_chunk_id": parent_id,
                "doc_name": parent.doc_name,
                "page_number": parent.page_number,
                "child_score": round(float(scores[i]), 4),
                "child_snippet": child["text"][:150] + "...",
                "parent_full_text": parent.text
            })
            if len(results) >= top_k:
                break

        return results
