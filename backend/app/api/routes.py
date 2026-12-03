"""
FastAPI Routes for Clinical Trial Intelligence Agent.
"""

import time
from fastapi import APIRouter, HTTPException
from backend.app.api.schemas import ClinicalQueryRequest, ClinicalQueryResponse
from backend.app.agents.workflow import clinical_workflow
from backend.app.core.logging import get_logger

logger = get_logger("api_routes")
router = APIRouter()

@router.post("/query", response_model=ClinicalQueryResponse)
async def process_clinical_query(req: ClinicalQueryRequest):
    if not req.question or not req.question.strip():
        raise HTTPException(status_code=400, detail="Question cannot be empty.")
        
    start_time = time.time()
    initial_state = {
        "question": req.question.strip(),
        "pico_elements": {},
        "search_queries": [],
        "target_docs": [],
        "off_topic": False,
        "retrieved_chunks": [],
        "evidence_sufficient": False,
        "synthesized_findings": [],
        "verification_report": {},
        "draft_answer": "",
        "tool_calls": [],
        "needs_revision": False,
        "revisions": 0,
        "revision_feedback": "",
        "final_answer": "",
        "workflow_steps": [],
        "error": None
    }
    
    try:
        result_state = clinical_workflow.invoke(initial_state)
        elapsed = round(time.time() - start_time, 2)
        
        return ClinicalQueryResponse(
            question=result_state["question"],
            final_answer=result_state.get("final_answer", "No answer generated."),
            evidence_sufficient=result_state.get("evidence_sufficient", False),
            retrieved_chunks=result_state.get("retrieved_chunks", []),
            synthesized_findings=result_state.get("synthesized_findings", []),
            verification_report=result_state.get("verification_report", {}),
            workflow_steps=result_state.get("workflow_steps", []),
            tool_calls=result_state.get("tool_calls", []),
            elapsed_seconds=elapsed
        )
    except Exception as e:
        logger.error(f"Error during workflow execution: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Internal agent error: {str(e)}")

@router.get("/health")
async def health_check():
    return {"status": "HEALTHY", "system": "Clinical Trial Intelligence Agent", "version": "2.0"}
