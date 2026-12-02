"""
LangChain tools used by the Final Answer agent.

- calculate_risk_reduction: absolute/relative risk reduction and NNT from event counts.
- hazard_ratio_to_risk_reduction: converts a hazard ratio (and CI) to "% lower risk".
- search_trial_evidence: fetches extra passages when the retrieved ones are not enough.

The calculators are plain functions wrapped as tools, so they can be unit-tested and
their outputs checked by the Verification agent. The search tool is built per request
so new passages are appended to that request's source list as [S6], [S7], ...
"""

from typing import Any, Callable, Dict, List, Optional

from langchain_core.tools import StructuredTool, tool


# --- Calculators (pure functions) ---------------------------------------------

def risk_reduction(control_events: int, control_total: int, treatment_events: int, treatment_total: int) -> Dict[str, Any]:
    """Event rates, absolute risk reduction (percentage points), relative risk reduction (%) and NNT."""
    if min(control_total, treatment_total) <= 0:
        raise ValueError("group sizes must be positive")
    if not (0 <= control_events <= control_total and 0 <= treatment_events <= treatment_total):
        raise ValueError("event counts must be between 0 and the group size")
    control_rate = control_events / control_total
    treatment_rate = treatment_events / treatment_total
    arr = control_rate - treatment_rate
    return {
        "control_event_rate_percent": round(control_rate * 100, 2),
        "treatment_event_rate_percent": round(treatment_rate * 100, 2),
        "absolute_risk_reduction_percentage_points": round(arr * 100, 2),
        "relative_risk_reduction_percent": round(arr / control_rate * 100, 1) if control_rate else None,
        "number_needed_to_treat": round(1 / arr) if arr > 0 else None,
        "note": "Crude rates from event counts (not time-to-event); NNT is over the trial's follow-up.",
    }


def hr_to_relative_reduction(hazard_ratio: float, ci_lower: Optional[float] = None, ci_upper: Optional[float] = None) -> Dict[str, Any]:
    """Convert a hazard ratio to a relative reduction in the hazard, with its 95% CI if given."""
    if hazard_ratio <= 0:
        raise ValueError("hazard ratio must be positive")
    out: Dict[str, Any] = {"relative_hazard_reduction_percent": round((1 - hazard_ratio) * 100, 1)}
    if ci_lower is not None and ci_upper is not None:
        # A lower HR bound gives a larger reduction, so the bounds swap.
        out["ci_reduction_percent_low"] = round((1 - ci_upper) * 100, 1)
        out["ci_reduction_percent_high"] = round((1 - ci_lower) * 100, 1)
    out["note"] = "Negative values mean higher hazard than the comparator."
    return out


@tool
def calculate_risk_reduction(control_events: int, control_total: int, treatment_events: int, treatment_total: int) -> Dict[str, Any]:
    """Compute event rates, absolute risk reduction, relative risk reduction and number needed to treat.

    Use event counts copied exactly from the sources, e.g. "608 of 4668" (treatment) and "694 of 4672" (control).
    """
    return risk_reduction(control_events, control_total, treatment_events, treatment_total)


@tool
def hazard_ratio_to_risk_reduction(hazard_ratio: float, ci_lower: Optional[float] = None, ci_upper: Optional[float] = None) -> Dict[str, Any]:
    """Convert a hazard ratio (and optional 95% CI bounds) copied from the sources into a % reduction in hazard."""
    return hr_to_relative_reduction(hazard_ratio, ci_lower, ci_upper)


CALCULATOR_TOOLS = [calculate_risk_reduction, hazard_ratio_to_risk_reduction]


# --- Search tool (built per request) ------------------------------------------

def build_search_tool(
    sources: List[Dict[str, Any]],
    retrieve: Callable[[str, Optional[List[str]]], List[Dict[str, Any]]],
    resolve_docs: Callable[[str], List[str]],
    max_new: int = 4,
) -> StructuredTool:
    """Search tool that appends newly found passages to `sources` (labelled [S{n}])."""

    def search_trial_evidence(query: str, trial: Optional[str] = None) -> str:
        """Search the clinical trial corpus for more passages when the given sources do not answer the question.

        Optionally name a trial or drug (e.g. "LEADER", "semaglutide") to search only its documents.
        Returns passages labelled [S#] that you can cite.
        """
        added = sum(1 for s in sources if s.get("found_by_tool"))
        doc_names = resolve_docs(trial) if trial else None
        lines = []
        for r in retrieve(query, doc_names or None)[:3]:
            existing = next((i for i, s in enumerate(sources, 1) if s["chunk_id"] == r["chunk_id"]), None)
            if existing is None:
                if added >= max_new:
                    continue
                sources.append({**r, "found_by_tool": True})
                added += 1
                existing = len(sources)
            lines.append(f"[S{existing}] {r['doc_name']}, page {r['page_number']}:\n{r['text']}")
        return "\n\n".join(lines) or "No additional passages found."

    return StructuredTool.from_function(search_trial_evidence)
