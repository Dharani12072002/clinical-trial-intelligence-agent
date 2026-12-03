"""
Workflow State for Clinical Trial Intelligence Agent.
"""

from typing import List, Dict, Any, Optional
from typing_extensions import TypedDict

class ClinicalTrialState(TypedDict):
    question: str
    pico_elements: Dict[str, str]
    search_queries: List[str]
    target_docs: List[str]
    off_topic: bool
    retrieved_chunks: List[Dict[str, Any]]
    evidence_sufficient: bool
    synthesized_findings: List[Dict[str, Any]]
    verification_report: Dict[str, Any]
    draft_answer: str
    tool_calls: List[Dict[str, Any]]
    needs_revision: bool
    revisions: int
    revision_feedback: str
    final_answer: str
    workflow_steps: List[Dict[str, str]]
    error: Optional[str]
