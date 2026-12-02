"""
FastAPI Main Application Entrypoint for Clinical Trial Intelligence Agent.
"""

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pathlib import Path

from backend.app.api.routes import router as api_router
from backend.app.core.config import settings
from backend.app.core.logging import get_logger

logger = get_logger("main")

app = FastAPI(
    title="Clinical Trial Intelligence Agent",
    description="Multi-Agent LangGraph RAG system for Type-2 Diabetes Clinical Trials",
    version="2.0"
)

# Include API routes
app.include_router(api_router, prefix="/api")

# Mount frontend static directory
frontend_dir = settings.PROJECT_ROOT / "frontend" / "static"
if frontend_dir.exists():
    app.mount("/static", StaticFiles(directory=str(frontend_dir)), name="static")

    @app.get("/")
    async def serve_index():
        return FileResponse(str(frontend_dir / "index.html"))

logger.info("Clinical Trial Intelligence Application configured and ready.")
