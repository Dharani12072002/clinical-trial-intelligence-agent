"""
LangChain tool-calling agent used by the Final Answer step.

The Gemini chat model (ChatGoogleGenerativeAI, with the configured fallback model) is bound
to the tools; the agent loops: model -> tool calls -> ToolMessages -> model, until it answers
without calling a tool or MAX_ROUNDS is reached. Every call is logged so the UI can show it
and the Verification agent can check numbers that came from a calculator.
"""

import json
from typing import Any, Dict, List, Optional

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage

from backend.app.core.config import settings
from backend.app.core.llm_client import is_auth_error
from backend.app.core.logging import get_logger

logger = get_logger("tool_agent")

MAX_ROUNDS = 4


def _get_chat_models() -> List[Any]:
    """The LLM client's Gemini models (main first); empty when no LLM is available."""
    from backend.app.agents.workflow import get_llm_client  # late import: workflow imports this module
    return get_llm_client().chat_models


def run_tool_agent(system_prompt: str, user_prompt: str, tools: List[Any]) -> Optional[Dict[str, Any]]:
    """Run the tool-calling loop. Returns {"content", "model", "tool_calls"} or None if the LLM is unavailable."""
    models = _get_chat_models()
    if not models:
        return None
    primary = models[0]
    llm = primary.bind_tools(tools)
    if len(models) > 1:
        llm = llm.with_fallbacks([m.bind_tools(tools) for m in models[1:]])
    by_name = {t.name: t for t in tools}

    messages: List[Any] = [SystemMessage(system_prompt), HumanMessage(user_prompt)]
    log: List[Dict[str, Any]] = []
    try:
        for _ in range(MAX_ROUNDS):
            ai = llm.invoke(messages)
            messages.append(ai)
            if not ai.tool_calls:
                model = (ai.response_metadata or {}).get("model_name", settings.LLM_MODEL)
                return {"content": ai.text or "", "model": model, "tool_calls": log}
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
        return {"content": ai.text or "", "model": settings.LLM_MODEL, "tool_calls": log}
    except Exception as e:
        if is_auth_error(e):
            from backend.app.agents.workflow import get_llm_client
            get_llm_client().disable(str(e)[:200])
        logger.warning(f"Tool-calling agent failed ({str(e)[:300]}); falling back to plain generation.")
        return None
