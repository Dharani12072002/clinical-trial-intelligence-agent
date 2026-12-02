"""
Pydantic API schemas for Clinical Trial Intelligence Agent.
"""

from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field

class ClinicalQueryRequest(BaseModel):
    question: str = Field(..., description="The clinical trial query (e.g., regarding MACE-3, HR, semaglutide).")

class WorkflowStep(BaseModel):
    agent: str
    action: str
    status: str
    details: str

class ClinicalQueryResponse(BaseModel):
    question: str
    final_answer: str
    evidence_sufficient: bool
    retrieved_chunks: List[Dict[str, Any]]
    synthesized_findings: List[Dict[str, Any]]
    verification_report: Dict[str, Any]
    workflow_steps: List[WorkflowStep]
    tool_calls: List[Dict[str, Any]] = []
    elapsed_seconds: float
