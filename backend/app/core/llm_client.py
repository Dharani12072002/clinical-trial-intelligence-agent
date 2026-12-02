"""
Clinical Trial Intelligence Platform - Core LLM Client
Provides unified access to the Groq LLM API. When Groq is unavailable it falls
back to an extractive synthesizer that only restates statistics and sentences
found in the retrieved chunks; it carries no built-in clinical knowledge.
"""

import os
from typing import Any, Dict, List, Optional
from pydantic import BaseModel

from backend.app.core.config import settings
from backend.app.core.evidence import best_sentences, extract_statistics
from backend.app.core.logging import get_logger

logger = get_logger("llm_client")


class ClinicalLLMResponse(BaseModel):
    content: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    is_fallback: bool
    grounded_evidence: List[Dict[str, Any]] = []


class ClinicalLLMClient:
    """LLM client with Groq API integration and an extractive, source-only fallback."""

    def __init__(self):
        self.api_key = settings.GROQ_API_KEY or os.environ.get("GROQ_API_KEY", "")
        self.model = settings.GROQ_MODEL
        self.fallback_model = settings.GROQ_FALLBACK_MODEL
        self._groq_client = None

        if self.api_key:
            try:
                from groq import Groq
                self._groq_client = Groq(api_key=self.api_key, max_retries=settings.GROQ_MAX_RETRIES)
                logger.info(f"Initialized live Groq client with model: {self.model}")
            except Exception as e:
                logger.warning(f"Could not initialize Groq client: {e}. Using extractive fallback.")
        else:
            logger.info("No GROQ_API_KEY provided. Operating in extractive (offline) mode.")

    @property
    def is_live(self) -> bool:
        return self._groq_client is not None

    def generate(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: int = 1024,
        retrieved_context: Optional[List[Dict[str, Any]]] = None,
        question: Optional[str] = None,
    ) -> ClinicalLLMResponse:
        """Generate with Groq (primary model, then fallback model), else build an extractive answer.

        temperature defaults to GROQ_TEMPERATURE. Transient errors are retried by the Groq
        client GROQ_MAX_RETRIES times before the next model is tried.
        """
        if self._groq_client:
            messages = []
            if system_prompt:
                messages.append({"role": "system", "content": system_prompt})
            messages.append({"role": "user", "content": prompt})
            temp = settings.GROQ_TEMPERATURE if temperature is None else temperature

            for model in dict.fromkeys([self.model, self.fallback_model]):
                if not model:
                    continue
                try:
                    res = self._groq_client.chat.completions.create(
                        model=model, messages=messages, temperature=temp, max_tokens=max_tokens,
                    )
                    usage = res.usage
                    return ClinicalLLMResponse(
                        content=res.choices[0].message.content or "",
                        model=model,
                        prompt_tokens=usage.prompt_tokens if usage else 0,
                        completion_tokens=usage.completion_tokens if usage else 0,
                        total_tokens=usage.total_tokens if usage else 0,
                        is_fallback=False,
                        grounded_evidence=retrieved_context or [],
                    )
                except Exception as e:
                    if type(e).__name__ in ("AuthenticationError", "PermissionDeniedError"):
                        # A bad key fails for every model and every later call: stop using Groq.
                        logger.error(f"Groq rejected the API key ({e}). Switching to extractive mode for this session.")
                        self._groq_client = None
                        break
                    logger.warning(f"Groq request with model '{model}' failed: {e}")
            logger.warning("All Groq models failed. Using extractive fallback.")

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
