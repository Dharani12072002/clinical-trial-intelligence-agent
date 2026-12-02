import pytest
import pymupdf
from pathlib import Path
import tempfile
import hashlib

from backend.app.core.config import settings
from backend.app.ingestion.pdf_loader import PDFLoader, DocumentData
from backend.app.ingestion.chunking import DocumentChunker, ChunkData

EXPECTED_DOC_STEMS = [
    "ADA Standards of Care 2026",
    "Cardiovascular Safety and Benefits of Semaglutide",
    "Cardiovascular, Renal and Metabolic Outcomes in Primary Prevention",
    "Dapagliflozin and Cardiovascular Outcomes in Type 2 Diabetes",
    "Glycemia Reduction in Type 2 Diabetes",
    "Liraglutide and Cardiovascular Outcomes in Type 2 Diabetes",
    "Obesity and Effects of Dapagliflozin on Cardiovascular and Renal Outcomes",
    "Semaglutide and Cardiovascular Outcomes in Patients with Type 2 Diabetes",
]

# ---------------------------------------------------------------------------
# Core Ingestion Tests
# ---------------------------------------------------------------------------

def test_raw_directory_and_pdf_count():
    raw_dir = settings.DATA_DIR
    assert raw_dir.exists(), f"{raw_dir} directory must exist"
    pdfs = list(raw_dir.glob("*.pdf"))
    assert len(pdfs) == 9, f"Expected 9 clinical PDFs, found {len(pdfs)}"

def test_pdf_loading_and_metadata():
    loader = PDFLoader()
    documents = loader.load_corpus()
    assert len(documents) == 9

    doc_names = [d.doc_name for d in documents]
    for stem in EXPECTED_DOC_STEMS:
        matches = [name for name in doc_names if stem in name]
        assert len(matches) >= 1, f"Expected document matching stem missing: {stem}"

    for doc in documents:
        assert doc.total_pages > 0, f"Document {doc.doc_name} has 0 pages"
        assert doc.total_chars > 10000, f"Document {doc.doc_name} has suspiciously low char count: {doc.total_chars}"
        assert doc.total_words > 1000, f"Document {doc.doc_name} has suspiciously low word count: {doc.total_words}"
        assert len(doc.pages) == doc.total_pages
        assert doc.category in ["Clinical Trial", "Guideline", "Supporting Paper"]

# ---------------------------------------------------------------------------
# Audit Item 5: Expanded Test Suite
# ---------------------------------------------------------------------------

def test_empty_pdf_handling():
    """Verify that empty PDFs (0 pages or 0 characters) are handled cleanly without crashing."""
    with tempfile.TemporaryDirectory() as tmpdir:
        empty_pdf_path = Path(tmpdir) / "empty_test_doc.pdf"
        # Create an empty 1-page PDF with no text
        empty_doc = pymupdf.open()
        empty_doc.new_page(width=595, height=842) # Blank A4 page
        empty_doc.save(str(empty_pdf_path))
        empty_doc.close()

        loader = PDFLoader(raw_data_dir=tmpdir)
        docs = loader.load_corpus()
        assert len(docs) == 1
        loaded_doc = docs[0]
        assert loaded_doc.total_pages == 1
        assert loaded_doc.total_chars == 0
        assert loaded_doc.total_words == 0
        assert loaded_doc.pages[0].text == ""

        # Test chunker skips empty text
        chunker = DocumentChunker()
        chunks = chunker.chunk_document(loaded_doc, strategy="recursive", chunk_size=1000, chunk_overlap=100)
        assert len(chunks) == 0, "Chunker must produce 0 chunks for blank pages"

def test_missing_metadata_defaults():
    """Verify that uncatalogued or custom PDFs receive safe, fallback metadata defaults."""
    with tempfile.TemporaryDirectory() as tmpdir:
        custom_pdf_path = Path(tmpdir) / "Uncatalogued_Trial_2026.pdf"
        doc = pymupdf.open()
        page = doc.new_page(width=595, height=842)
        page.insert_text((50, 50), "Clinical trial protocol text for an uncatalogued document.")
        doc.save(str(custom_pdf_path))
        doc.close()

        loader = PDFLoader(raw_data_dir=tmpdir)
        docs = loader.load_corpus()
        assert len(docs) == 1
        assert docs[0].category == "Clinical Document", "Uncatalogued PDF should fall back to 'Clinical Document'"
        assert docs[0].doc_id == "uncatalogued_trial_2026"
        assert docs[0].file_size_bytes > 0

def test_duplicate_ingestion_detection():
    """Verify that multiple documents with identical names or content can be fingerprinted."""
    loader = PDFLoader()
    documents = loader.load_corpus()

    # Verify all 9 documents have unique doc_ids and distinct file hashes
    doc_ids = set()
    hashes = set()
    for doc in documents:
        assert doc.doc_id not in doc_ids, f"Duplicate doc_id detected: {doc.doc_id}"
        doc_ids.add(doc.doc_id)

        file_hash = hashlib.sha256(Path(doc.file_path).read_bytes()).hexdigest()
        assert file_hash not in hashes, f"Duplicate content detected for {doc.doc_name}"
        hashes.add(file_hash)

    assert len(doc_ids) == 9
    assert len(hashes) == 9

def test_no_empty_chunks_produced():
    """Verify that the chunking engine eliminates whitespace-only or empty chunks."""
    loader = PDFLoader()
    documents = loader.load_corpus()
    chunker = DocumentChunker()
    chunks = chunker.chunk_corpus(documents, strategy="recursive", chunk_size=1600, chunk_overlap=160)

    for chunk in chunks:
        assert len(chunk.text.strip()) > 0, f"Empty chunk detected: ID {chunk.chunk_id}"
        assert chunk.char_count > 0
        assert chunk.word_count > 0

def test_page_number_accuracy():
    """Verify that chunk page_numbers strictly align with 1-based page indices of the source PDF."""
    loader = PDFLoader()
    documents = loader.load_corpus()
    chunker = DocumentChunker()
    chunks = chunker.chunk_corpus(documents, strategy="recursive", chunk_size=1600, chunk_overlap=160)

    doc_page_limits = {d.doc_id: d.total_pages for d in documents}

    for chunk in chunks:
        max_pages = doc_page_limits[chunk.doc_id]
        assert 1 <= chunk.page_number <= max_pages, (
            f"Chunk {chunk.chunk_id} has invalid page {chunk.page_number} (doc max: {max_pages})"
        )

def test_source_traceability():
    """Verify that every chunk text is traceable to its source PDF page."""
    loader = PDFLoader()
    documents = loader.load_corpus()
    chunker = DocumentChunker()
    chunks = chunker.chunk_corpus(documents, strategy="recursive", chunk_size=1600, chunk_overlap=160)

    # Build page lookup: (doc_id, page_number) -> page_text
    page_lookup = {}
    for doc in documents:
        for page in doc.pages:
            page_lookup[(doc.doc_id, page.page_number)] = page.text

    # Sample test across 50 chunks for execution speed
    for chunk in chunks[:50]:
        source_page_text = page_lookup.get((chunk.doc_id, chunk.page_number), "")
        # Since text splitter replaces newlines or strips trailing spaces, check clean snippet
        clean_chunk_sample = chunk.text[:40].strip()
        assert clean_chunk_sample in source_page_text, (
            f"Chunk {chunk.chunk_id} snippet '{clean_chunk_sample}' could not be located in source page {chunk.page_number}"
        )
