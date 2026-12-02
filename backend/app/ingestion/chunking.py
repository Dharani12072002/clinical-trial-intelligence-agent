from dataclasses import dataclass
from typing import Dict, List, Optional
from langchain_text_splitters import CharacterTextSplitter, RecursiveCharacterTextSplitter

from backend.app.core.logging import get_logger
from backend.app.ingestion.pdf_loader import DocumentData

logger = get_logger("chunking")

@dataclass
class ChunkData:
    chunk_id: str
    doc_id: str
    doc_name: str
    category: str
    page_number: int
    chunk_index: int
    strategy: str
    text: str
    char_count: int
    word_count: int

    def to_metadata(self) -> Dict:
        return {
            "chunk_id": self.chunk_id,
            "doc_id": self.doc_id,
            "doc_name": self.doc_name,
            "category": self.category,
            "page_number": self.page_number,
            "chunk_index": self.chunk_index,
            "strategy": self.strategy,
            "char_count": self.char_count,
            "word_count": self.word_count,
        }

class DocumentChunker:
    """Enterprise chunking engine supporting Fixed-Size and Recursive Character strategies."""

    def __init__(self, chunk_size: int = 1600, chunk_overlap: int = 160):
        self.default_chunk_size = chunk_size
        self.default_chunk_overlap = chunk_overlap

    def chunk_document(
        self,
        doc: DocumentData,
        strategy: str = "recursive",
        chunk_size: Optional[int] = None,
        chunk_overlap: Optional[int] = None
    ) -> List[ChunkData]:
        effective_chunk_size = chunk_size if chunk_size is not None else self.default_chunk_size
        effective_overlap = chunk_overlap if chunk_overlap is not None else self.default_chunk_overlap

        if strategy == "recursive":
            splitter = RecursiveCharacterTextSplitter(
                chunk_size=effective_chunk_size,
                chunk_overlap=effective_overlap,
                separators=["\n\n", "\n", ". ", "; ", ", ", " "]
            )
        elif strategy == "fixed":
            splitter = CharacterTextSplitter(
                chunk_size=effective_chunk_size,
                chunk_overlap=effective_overlap,
                separator=" "
            )
        else:
            raise ValueError(f"Unknown chunking strategy: {strategy}")

        chunks: List[ChunkData] = []
        global_chunk_idx = 0

        for page in doc.pages:
            if not page.text:
                continue
            
            raw_splits = splitter.split_text(page.text)
            for split_idx, split_text in enumerate(raw_splits):
                chunk_id = f"{doc.doc_id}_p{page.page_number:02d}_c{split_idx:02d}"
                chunks.append(ChunkData(
                    chunk_id=chunk_id,
                    doc_id=doc.doc_id,
                    doc_name=doc.doc_name,
                    category=doc.category,
                    page_number=page.page_number,
                    chunk_index=global_chunk_idx,
                    strategy=strategy,
                    text=split_text,
                    char_count=len(split_text),
                    word_count=len(split_text.split())
                ))
                global_chunk_idx += 1

        return chunks

    def chunk_corpus(
        self,
        documents: List[DocumentData],
        strategy: str = "recursive",
        chunk_size: int = 1600,
        chunk_overlap: int = 160
    ) -> List[ChunkData]:
        all_chunks: List[ChunkData] = []
        for doc in documents:
            doc_chunks = self.chunk_document(
                doc=doc,
                strategy=strategy,
                chunk_size=chunk_size,
                chunk_overlap=chunk_overlap
            )
            all_chunks.extend(doc_chunks)
        
        logger.info(
            f"Chunked corpus with strategy='{strategy}', size={chunk_size}, overlap={chunk_overlap}: "
            f"{len(all_chunks)} total chunks."
        )
        return all_chunks

    def evaluate_configurations(self, documents: List[DocumentData]) -> List[Dict]:
        """Compares fixed-size and recursive chunking across multiple parameter grids."""
        configs = [
            ("Recursive", 1000, 200, "Fine-grained semantic splits"),
            ("Recursive", 1000, 100, "Fine-grained low overlap"),
            ("Recursive", 1200, 150, "Medium chunk balance"),
            ("Recursive", 1400, 200, "Coarse semantic splits"),
            ("Recursive", 1600, 160, "Baseline reproduction candidate (~614 target)"),
            ("Fixed-Size", 1000, 200, "Uniform token estimate"),
            ("Fixed-Size", 1000, 100, "Uniform token low overlap"),
            ("Fixed-Size", 1200, 200, "Uniform medium chunks"),
            ("Fixed-Size", 1400, 200, "Uniform coarse chunks"),
        ]

        results = []
        for strategy, size, overlap, notes in configs:
            strat_key = "recursive" if strategy.lower().startswith("rec") else "fixed"
            chunks = self.chunk_corpus(
                documents,
                strategy=strat_key,
                chunk_size=size,
                chunk_overlap=overlap
            )
            lengths = [c.char_count for c in chunks]
            avg_len = sum(lengths) / len(lengths) if lengths else 0
            results.append({
                "strategy": strategy,
                "chunk_size": size,
                "chunk_overlap": overlap,
                "total_chunks": len(chunks),
                "avg_char_length": round(avg_len, 1),
                "min_char_length": min(lengths) if lengths else 0,
                "max_char_length": max(lengths) if lengths else 0,
                "notes": notes,
                "delta_from_614_target": len(chunks) - 614
            })
        return results


# Alias for backwards compatibility
ClinicalChunker = DocumentChunker

