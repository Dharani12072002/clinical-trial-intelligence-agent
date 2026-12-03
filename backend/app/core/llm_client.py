"""
Clinical Trial Intelligence Platform - Core LLM Client
Provides access to Google Gemini (Google AI Studio) through LangChain's ChatGoogleGenerativeAI,
with a configured fallback model. When no model is available it falls back to an extractive
synthesizer that only restates statistics and sentences found in the retrieved chunks; it
carries no built-in clinical knowledge.
"""

import os
import re
import warnings
from typing import Any, Dict, List, Optional
from pydantic import BaseModel

from backend.app.core.config import settings
from backend.app.core.evidence import best_sentences, extract_statistics
from backend.app.core.logging import get_logger

logger = get_logger("llm_client")
# Gemini 3 models use fixed sampling defaults and warn on every call that temperature is ignored.
warnings.filterwarnings("ignore", message=".*uses fixed sampling defaults.*")

_AUTH_ERROR = re.compile(r"API_KEY_INVALID|API key not valid|PERMISSION_DENIED|UNAUTHENTICATED|40[13]")


def is_auth_error(e: Exception) -> bool:
    """A rejected or unauthorised key fails for every model and every later call."""
    return bool(_AUTH_ERROR.search(str(e)))


class ClinicalLLMResponse(BaseModel):
    content: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    is_fallback: bool
    grounded_evidence: List[Dict[str, Any]] = []


class ClinicalLLMClient:
    """LLM client for Google Gemini with a fallback model and an extractive, source-only fallback."""

    def __init__(self):
        self.api_key = settings.GEMINI_API_KEY or os.environ.get("GEMINI_API_KEY", "")
        self.model = settings.LLM_MODEL
        self.fallback_model = settings.LLM_FALLBACK_MODEL
        self._models: List[Any] = []

        if self.api_key:
            try:
                from langchain_google_genai import ChatGoogleGenerativeAI
                self._models = [
                    ChatGoogleGenerativeAI(model=m, google_api_key=self.api_key,
                                           temperature=settings.LLM_TEMPERATURE,
                                           max_retries=settings.LLM_MAX_RETRIES,
                                           timeout=settings.LLM_TIMEOUT_S)
                    for m in dict.fromkeys([self.model, self.fallback_model]) if m
                ]
                logger.info(f"Initialized Gemini models: {[self.model, self.fallback_model]}")
            except Exception as e:
                logger.warning(f"Could not initialize Gemini: {e}. Using extractive fallback.")
        else:
            logger.info("No GEMINI_API_KEY provided. Operating in extractive (offline) mode.")

    @property
    def is_live(self) -> bool:
        return bool(self._models)

    @property
    def chat_models(self) -> List[Any]:
        """Configured LangChain chat models, main model first (used by the tool-calling agent)."""
        return list(self._models)

    def disable(self, reason: str) -> None:
        logger.error(f"Gemini rejected the API key ({reason}). Switching to extractive mode for this session.")
        self._models = []

    def generate(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: int = 1024,
        retrieved_context: Optional[List[Dict[str, Any]]] = None,
        question: Optional[str] = None,
    ) -> ClinicalLLMResponse:
        """Generate with Gemini (main model, then fallback model), else build an extractive answer.

        Transient errors (rate limits, overload) are retried LLM_MAX_RETRIES times by the client
        before the next model is tried. `temperature` is kept for API compatibility; Gemini 3
        models use fixed sampling defaults.
        """
        if self._models:
            from langchain_core.messages import HumanMessage, SystemMessage
            messages = ([SystemMessage(system_prompt)] if system_prompt else []) + [HumanMessage(prompt)]
            for chat in list(self._models):
                try:
                    res = chat.invoke(messages, max_output_tokens=max_tokens)
                    usage = res.usage_metadata or {}
                    return ClinicalLLMResponse(
                        content=res.text or "",
                        model=(res.response_metadata or {}).get("model_name", chat.model),
                        prompt_tokens=usage.get("input_tokens", 0),
                        completion_tokens=usage.get("output_tokens", 0),
                        total_tokens=usage.get("total_tokens", 0),
                        is_fallback=False,
                        grounded_evidence=retrieved_context or [],
                    )
                except Exception as e:
                    if is_auth_error(e):
                        self.disable(str(e)[:200])
                        break
                    logger.warning(f"Gemini request with model '{chat.model}' failed: {str(e)[:300]}")
            logger.warning("All Gemini models failed. Using extractive fallback.")

        return self._extractive_response(prompt, question, retrieved_context or [])

    def _extractive_response(
        self, prompt: str, question: Optional[str], context: List[Dict[str, Any]]
    ) -> ClinicalLLMResponse:
        """Answer only with statistics and sentences copied from the retrieved chunks.

        Chunks are labelled [S1], [S2], ... in the order given, matching the
        source list the workflow appends to the answer.
        """
        if question is None:
            question = next(
                (l.split(":", 1)[1].strip() for l in prompt.splitlines()
                 if l.strip().lower().startswith("question:")),
                prompt,
            )

        if not context:
            text = (
                "### No Evidence Provided\n\n"
                "No language model is available and no retrieved passages were supplied, "
                "so no answer can be given. In offline mode this system only restates "
                "evidence retrieved from the corpus."
            )
            return self._response(prompt, text, "extractive-offline", [])

        rows: List[str] = []
        for i, c in enumerate(context, 1):
            for stat in extract_statistics(c.get("text", ""), limit=4):
                rows.append(f"| {stat['type']} | {stat['value']} | [S{i}] {c.get('doc_name', '')}, p. {c.get('page_number', '?')} |")
                if len(rows) >= 10:
                    break
            if len(rows) >= 10:
                break

        excerpts: List[str] = []
        for i, c in enumerate(context, 1):
            for s in best_sentences(question, c.get("text", ""), k=1):
                excerpts.append(f"{len(excerpts) + 1}. \"{s}\" [S{i}]")
            if len(excerpts) >= 4:
                break

        parts = [
            "### Evidence Summary (offline extractive mode)\n",
            "*No language model was available. Everything below is copied from the retrieved "
            "passages; it is not an interpretation. Check that each passage is about the trial "
            "and outcome you asked about.*\n",
        ]
        if rows:
            parts.append(
                "### Statistics Found in Retrieved Passages\n"
                "| Statistic | Value | Source |\n| :--- | :--- | :--- |\n" + "\n".join(rows) + "\n"
            )
        else:
            parts.append("No hazard ratios, confidence intervals or P values were found in the retrieved passages.\n")
        if excerpts:
            parts.append("### Most Relevant Excerpts\n" + "\n".join(excerpts))

        return self._response(prompt, "\n".join(parts), "extractive-offline", context)

    @staticmethod
    def _response(prompt: str, text: str, model: str, evidence: List[Dict[str, Any]]) -> ClinicalLLMResponse:
        p, c = len(prompt.split()), len(text.split())
        return ClinicalLLMResponse(
            content=text, model=model, prompt_tokens=p, completion_tokens=c,
            total_tokens=p + c, is_fallback=True, grounded_evidence=evidence,
        )


# Shared instance used by the academic demonstration scripts.
llm_client = ClinicalLLMClient()
