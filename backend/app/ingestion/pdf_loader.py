from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional
import os
import pymupdf

from backend.app.core.config import settings
from backend.app.core.logging import get_logger

logger = get_logger("pdf_loader")

CLINICAL_CATEGORIES = {
    "Dapagliflozin and Cardiovascular Outcomes in Type 2 Diabetes.pdf": "Clinical Trial",
    "Glycemia Reduction in Type 2 Diabetes \u2014 Glycemic Outcomes.pdf": "Clinical Trial",
    "Glycemia Reduction in Type 2 Diabetes - Glycemic Outcomes.pdf": "Clinical Trial",
    "Liraglutide and Cardiovascular Outcomes in Type 2 Diabetes.pdf": "Clinical Trial",
    "Semaglutide and Cardiovascular Outcomes in Patients with Type 2 Diabetes.pdf": "Clinical Trial",
    "ADA Standards of Care 2026 \u2014 Cardiovascular Disease and Risk Management.pdf": "Guideline",
    "ADA Standards of Care 2026 - Cardiovascular Disease and Risk Management.pdf": "Guideline",
    "ADA Standards of Care 2026 \u2014 Pharmacologic Approaches to Glycemic Treatment.pdf": "Guideline",
    "ADA Standards of Care 2026 - Pharmacologic Approaches to Glycemic Treatment.pdf": "Guideline",
    "Cardiovascular Safety and Benefits of Semaglutide.pdf": "Supporting Paper",
    "Cardiovascular, Renal and Metabolic Outcomes in Primary Prevention.pdf": "Supporting Paper",
    "Obesity and Effects of Dapagliflozin on Cardiovascular and Renal Outcomes.pdf": "Supporting Paper",
}

@dataclass
class PageData:
    page_number: int
    text: str
    char_count: int
    word_count: int

@dataclass
class DocumentData:
    doc_id: str
    doc_name: str
    file_path: str
    file_size_bytes: int
    category: str
    total_pages: int
    total_chars: int
    total_words: int
    pages: List[PageData] = field(default_factory=list)

    @property
    def full_text(self) -> str:
        return "\n\n".join(page.text for page in self.pages if page.text)

class PDFLoader:
    """Enterprise PyMuPDF Document Loader for Clinical Trial Documents."""

    def __init__(self, raw_data_dir: Optional[str] = None, data_dir: Optional[str] = None):
        target = Path(data_dir or raw_data_dir or settings.DATA_DIR)
        # Relative paths are resolved against the project root, not the current directory.
        self.raw_data_dir = target if target.is_absolute() else settings.PROJECT_ROOT / target

    def load_document(self, file_path: Path) -> DocumentData:
        doc_name = file_path.name
        doc_id = file_path.stem.lower().replace(" ", "_").replace("-", "_")
        category = CLINICAL_CATEGORIES.get(doc_name, "Clinical Document")
        file_size = file_path.stat().st_size

        pages: List[PageData] = []
        doc = pymupdf.open(str(file_path))
        
        try:
            total_pages = len(doc)
            for page_idx in range(total_pages):
                page = doc[page_idx]
                text = page.get_text("text").strip()
                pages.append(PageData(
                    page_number=page_idx + 1,
                    text=text,
                    char_count=len(text),
                    word_count=len(text.split())
                ))
        finally:
            doc.close()

        total_chars = sum(p.char_count for p in pages)
        total_words = sum(p.word_count for p in pages)

        logger.info(f"Loaded '{doc_name}': {total_pages} pages, {total_chars:,} chars, {total_words:,} words.")
        return DocumentData(
            doc_id=doc_id,
            doc_name=doc_name,
            file_path=str(file_path),
            file_size_bytes=file_size,
            category=category,
            total_pages=total_pages,
            total_chars=total_chars,
            total_words=total_words,
            pages=pages
        )

    def load_corpus(self) -> List[DocumentData]:
        if not self.raw_data_dir.exists():
            raise FileNotFoundError(f"Raw data directory does not exist: {self.raw_data_dir}")

        pdf_files = sorted(list(self.raw_data_dir.glob("*.pdf")))
        if not pdf_files:
            raise FileNotFoundError(f"No PDF files found in {self.raw_data_dir}")

        logger.info(f"Found {len(pdf_files)} PDF files in {self.raw_data_dir}. Beginning extraction...")
        documents: List[DocumentData] = []
        for pdf_file in pdf_files:
            documents.append(self.load_document(pdf_file))
        
        logger.info(f"Successfully loaded complete corpus: {len(documents)} documents.")
        return documents

    load_all = load_corpus

    @staticmethod
    def get_corpus_statistics(documents: List[DocumentData]) -> Dict:
        total_docs = len(documents)
        total_pages = sum(d.total_pages for d in documents)
        total_chars = sum(d.total_chars for d in documents)
        total_words = sum(d.total_words for d in documents)
        categories = {}
        for d in documents:
            categories[d.category] = categories.get(d.category, 0) + 1

        return {
            "total_documents": total_docs,
            "total_pages": total_pages,
            "total_characters": total_chars,
            "total_words": total_words,
            "categories": categories,
            "documents": [
                {
                    "name": d.doc_name,
                    "category": d.category,
                    "pages": d.total_pages,
                    "characters": d.total_chars,
                    "words": d.total_words,
                    "size_kb": round(d.file_size_bytes / 1024, 2)
                }
                for d in documents
            ]
        }
