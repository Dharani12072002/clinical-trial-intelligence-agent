from pathlib import Path
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Project root (folder containing backend/, frontend/, data/). Relative paths in the
# settings are resolved against it, so the app and scripts work from any directory.
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"), env_file_encoding="utf-8", extra="ignore"
    )

    # Paths (relative values are resolved against PROJECT_ROOT)
    PROJECT_ROOT: Path = PROJECT_ROOT
    DATA_DIR: Path = Path("data/raw")
    CHROMA_PERSIST_DIR: Path = Path("data/chromadb")
    SCREENSHOTS_DIR: Path = Path("academic_deliverables/screenshots")

    # Ingestion & Embeddings
    EMBEDDING_MODEL_NAME: str = "sentence-transformers/all-MiniLM-L6-v2"
    COLLECTION_NAME: str = "clinical_trials_t2d"
    CHUNK_SIZE: int = 1600
    CHUNK_OVERLAP: int = 160

    # Retrieval: minimum cosine similarity of the best chunk before the workflow will answer
    MIN_EVIDENCE_SIMILARITY: float = 0.40
    # Hybrid retrieval: reciprocal rank fusion. Each ranking adds weight / (RRF_K + rank) to a chunk's score.
    RRF_K: int = 60
    RRF_BM25_WEIGHT: float = 0.5
    RRF_DENSE_WEIGHT: float = 0.5
    RRF_PARENT_WEIGHT: float = 0.5
    # Send only the relevant sentences of each retrieved passage to the LLM
    COMPRESS_CONTEXT: bool = True

    # LLM Settings (Google Gemini via Google AI Studio)
    GEMINI_API_KEY: str = ""
    LLM_MODEL: str = "gemini-3.5-flash-lite"
    LLM_FALLBACK_MODEL: str = "gemini-3.5-flash"
    LLM_TEMPERATURE: float = 0.0
    LLM_MAX_RETRIES: int = 2
    # Seconds before a single LLM request is abandoned (a stalled request otherwise waits forever)
    LLM_TIMEOUT_S: float = 60.0

    # Server
    HOST: str = "127.0.0.1"
    PORT: int = 8000

    @model_validator(mode="after")
    def _resolve_paths(self) -> "Settings":
        for name in ("DATA_DIR", "CHROMA_PERSIST_DIR", "SCREENSHOTS_DIR"):
            path = getattr(self, name)
            if not path.is_absolute():
                setattr(self, name, self.PROJECT_ROOT / path)
        return self


settings = Settings()
