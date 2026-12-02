"""
LangChain tool-calling agent used by the Final Answer step.

ChatGroq (with the configured fallback model) is bound to the tools; the agent loops:
model -> tool calls -> ToolMessages -> model, until it answers without calling a tool
or MAX_ROUNDS is reached. Every call is logged so the UI can show it and the
Verification agent can check numbers that came from a calculator.
"""

import json
from typing import Any, Dict, List, Optional

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage

from backend.app.core.config import settings
from backend.app.core.logging import get_logger

logger = get_logger("tool_agent")

MAX_ROUNDS = 4

_chat_models = None


def _get_chat_models():
    """(primary, fallback) ChatGroq models, or None if Groq is not configured."""
    global _chat_models
    if _chat_models is None:
        if not settings.GROQ_API_KEY:
            return None
        from langchain_groq import ChatGroq
        common = dict(api_key=settings.GROQ_API_KEY, temperature=settings.GROQ_TEMPERATURE,
                      max_retries=settings.GROQ_MAX_RETRIES)
        _chat_models = (ChatGroq(model=settings.GROQ_MODEL, **common),
                        ChatGroq(model=settings.GROQ_FALLBACK_MODEL, **common))
    return _chat_models


def run_tool_agent(system_prompt: str, user_prompt: str, tools: List[Any]) -> Optional[Dict[str, Any]]:
    """Run the tool-calling loop. Returns {"content", "model", "tool_calls"} or None if the LLM is unavailable."""
    models = _get_chat_models()
    if models is None:
        return None
    primary, fallback = models
    llm = primary.bind_tools(tools).with_fallbacks([fallback.bind_tools(tools)])
    by_name = {t.name: t for t in tools}

    messages: List[Any] = [SystemMessage(system_prompt), HumanMessage(user_prompt)]
    log: List[Dict[str, Any]] = []
    try:
        for _ in range(MAX_ROUNDS):
            ai = llm.invoke(messages)
            messages.append(ai)
            if not ai.tool_calls:
                model = (ai.response_metadata or {}).get("model_name", settings.GROQ_MODEL)
                return {"content": ai.content or "", "model": model, "tool_calls": log}
            for call in ai.tool_calls:
                entry = {"name": call["name"], "args": call.get("args", {}), "ok": True}
                try:
                    tool = by_name[call["name"]]
                    result = tool.invoke(call.get("args", {}))
                except Exception as e:  # unknown tool, bad arguments, invalid values
                    entry["ok"] = False
                    result = f"Tool error: {e}"
                entry["result"] = result if isinstance(result, (dict, str)) else str(result)
                log.append(entry)
                content = json.dumps(result) if isinstance(result, dict) else str(result)
                messages.append(ToolMessage(content=content, tool_call_id=call["id"]))
        # Out of rounds: ask for a final answer without tools.
        ai = primary.invoke(messages + [HumanMessage("Answer now from the information above, without calling tools.")])
        return {"content": ai.content or "", "model": settings.GROQ_MODEL, "tool_calls": log}
    except Exception as e:
        logger.warning(f"Tool-calling agent failed ({e}); falling back to plain generation.")
        return None
