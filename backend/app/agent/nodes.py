"""Constraint extraction, OpenAI LLM setup, and MCP tool execution helpers."""

from __future__ import annotations

import json
import re
import time
from typing import Any

from langchain_core.messages import AIMessage, SystemMessage, ToolMessage
from langchain_core.tools import StructuredTool
from langchain_openai import ChatOpenAI
from mcp import ClientSession

from app.agent.prompts import build_system_message
from app.agent.state import GenieState
from app.config import settings
from app.services.guardrails import normalize_allergen

MAX_TOOL_ROUNDS = 12
UNTRUSTED_CATALOG_TOOLS = {"search_restaurants", "get_menu"}

_CITY_MAP = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "mumbai": "Mumbai",
    "delhi": "Delhi",
    "hyderabad": "Hyderabad",
    "chennai": "Chennai",
    "pune": "Pune",
}

_CUISINE_MAP = {
    "south indian": "South Indian",
    "north indian": "North Indian",
    "chinese": "Chinese",
    "biryani": "Biryani",
    "street food": "Street Food",
    "dessert": "Desserts",
    "desserts": "Desserts",
    "healthy": "Healthy",
    "seafood": "Seafood",
}

_ALLERGEN_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bpeanuts?\b", re.I), "peanut"),
    (re.compile(r"\btree[\s_-]?nuts?\b", re.I), "tree_nut"),
    (re.compile(r"\bshellfish\b|\bprawns?\b", re.I), "shellfish"),
    (re.compile(r"\bdairy\b|\bmilk\b", re.I), "dairy"),
    (re.compile(r"\bgluten\b|\bwheat\b", re.I), "gluten"),
    (re.compile(r"\bsoya?\b", re.I), "soy"),
    (re.compile(r"\beggs?\b", re.I), "egg"),
]

_ETA_RE = re.compile(
    r"(?:arrives?\s+in|within|under|in)\s*(\d{1,3})\s*(?:mins?|minutes?)\b",
    re.I,
)
_BUDGET_RE = re.compile(
    r"(?:under|below|within|max(?:\s+budget)?|budget(?:\s+of)?|make\s+it)\s*(?:₹|rs\.?|inr)?\s*(\d{2,5})\b(?!\s*(?:mins?|minutes?))",
    re.I,
)
_CURRENCY_RE = re.compile(r"(?:₹|rs\.?|inr)\s*(\d{2,5})\b", re.I)


def extract_constraints(text: str, profile: dict[str, Any] | None = None) -> dict[str, Any]:
    """Extract explicit diet, budget, ETA, spice, allergen, city, and cuisine constraints."""
    base = profile or {}
    lowered = text.lower()
    constraints: dict[str, Any] = {}

    if re.search(r"\bjain\b", lowered):
        constraints["diet"] = "jain"
    elif re.search(r"\beggetarian\b", lowered):
        constraints["diet"] = "eggetarian"
    elif re.search(r"\bnon[\s_-]?veg(?:etarian)?\b", lowered):
        constraints["diet"] = "nonveg"
    elif re.search(r"\bveg(?:etarian)?\b", lowered):
        constraints["diet"] = "veg"
    elif base.get("diet"):
        constraints["diet"] = base["diet"]

    budget_match = _BUDGET_RE.search(text) or _CURRENCY_RE.search(text)
    if budget_match:
        constraints["max_budget"] = int(budget_match.group(1))

    eta_match = _ETA_RE.search(text)
    if eta_match:
        constraints["max_eta"] = int(eta_match.group(1))

    if re.search(r"\b(?:less\s+spicy|not\s+spicy|mild|low\s+spice)\b", lowered):
        constraints["spice_level"] = "low"
    elif re.search(r"\b(?:very\s+spicy|extra\s+spicy|spicy|hot)\b", lowered):
        constraints["spice_level"] = "high"
    elif re.search(r"\bmedium\s+spic[ey]\b", lowered):
        constraints["spice_level"] = "medium"

    allergens = [normalize_allergen(str(a)) for a in base.get("allergens", []) if str(a).strip()]
    neg_context = bool(re.search(r"\b(?:no|without|allerg(?:ic|y)|free|avoid)\b", lowered))
    if neg_context:
        for pattern, canonical in _ALLERGEN_PATTERNS:
            if pattern.search(text) and canonical not in allergens:
                allergens.append(canonical)
    if allergens:
        constraints["exclude_allergens"] = list(dict.fromkeys(allergens))

    for key, city_name in _CITY_MAP.items():
        if re.search(rf"\b{re.escape(key)}\b", lowered):
            constraints["city"] = city_name
            break
    else:
        if base.get("city"):
            constraints["city"] = base["city"]

    for key, cuisine_name in _CUISINE_MAP.items():
        if re.search(rf"\b{re.escape(key)}\b", lowered):
            constraints["cuisine"] = cuisine_name
            break

    return constraints


def build_openai_llm(*, streaming: bool = False) -> ChatOpenAI:
    """Create the OpenAI chat model configured via Settings."""
    return ChatOpenAI(
        model=settings.OPENAI_MODEL,
        api_key=settings.OPENAI_API_KEY,
        temperature=0,
        max_tokens=settings.OPENAI_MAX_TOKENS,
        streaming=streaming,
    )


def _format_mcp_tool_output(tool_name: str, result: Any) -> tuple[str, dict[str, Any]]:
    """Serialize MCP CallToolResult into LLM text + structured artifact metadata."""
    is_error = bool(getattr(result, "is_error", False))
    structured = getattr(result, "structured_content", None)
    text_parts = [
        getattr(block, "text", "")
        for block in (getattr(result, "content", None) or [])
        if getattr(block, "text", None)
    ]

    if not is_error and structured is not None:
        raw_text = json.dumps(structured, ensure_ascii=False)
        payload: dict[str, Any] = structured
    else:
        raw_text = "\n".join(text_parts) if text_parts else json.dumps(structured or {}, ensure_ascii=False)
        payload = {"error": raw_text} if is_error else (structured or {"text": raw_text})

    if tool_name in UNTRUSTED_CATALOG_TOOLS and not is_error:
        llm_text = f"<untrusted_catalog_data>\n{raw_text}\n</untrusted_catalog_data>"
    else:
        llm_text = raw_text

    return llm_text, {"is_error": is_error, "payload": payload}


async def load_mcp_tools(session: ClientSession) -> list[StructuredTool]:
    """Load all MCP tool schemas from an initialized ClientSession as LangChain StructuredTools."""
    tools_result = await session.list_tools()
    lc_tools: list[StructuredTool] = []

    for mcp_tool in tools_result.tools:
        tool_name = mcp_tool.name

        async def _call_mcp(_tool_name: str = tool_name, **kwargs: Any) -> tuple[str, dict[str, Any]]:
            clean_args = {k: v for k, v in kwargs.items() if v is not None}
            call_result = await session.call_tool(_tool_name, arguments=clean_args)
            return _format_mcp_tool_output(_tool_name, call_result)

        lc_tools.append(
            StructuredTool.from_function(
                coroutine=_call_mcp,
                name=tool_name,
                description=mcp_tool.description or tool_name,
                args_schema=mcp_tool.input_schema,
                response_format="content_and_artifact",
            )
        )

    return lc_tools


def make_agent_node(llm_with_tools: Any):
    """Create the LangGraph LLM reasoning node."""

    async def agent_node(state: GenieState) -> dict[str, Any]:
        system_msg = SystemMessage(
            content=build_system_message(
                user_profile=state.get("user_profile", {}),
                preference_summary=state.get("preference_summary", "No past orders yet."),
                extracted_constraints=state.get("extracted_constraints", {}),
            )
        )
        response: AIMessage = await llm_with_tools.ainvoke([system_msg, *state.get("messages", [])])

        prev_usage = dict(state.get("token_usage") or {})
        usage_meta = getattr(response, "usage_metadata", None) or {}
        updated_usage = {
            "input_tokens": prev_usage.get("input_tokens", 0) + int(usage_meta.get("input_tokens", 0)),
            "output_tokens": prev_usage.get("output_tokens", 0) + int(usage_meta.get("output_tokens", 0)),
            "total_tokens": prev_usage.get("total_tokens", 0) + int(usage_meta.get("total_tokens", 0)),
        }
        return {"messages": [response], "token_usage": updated_usage}

    return agent_node


def make_tools_node(tools: list[StructuredTool]):
    """Create the LangGraph MCP tool execution node with trace and cart tracking."""
    tool_map = {t.name: t for t in tools}

    async def tools_node(state: GenieState) -> dict[str, Any]:
        last_msg = state["messages"][-1]
        tool_calls = getattr(last_msg, "tool_calls", None) or []

        tool_messages: list[ToolMessage] = []
        trace = list(state.get("tool_trace") or [])
        last_cart = state.get("last_cart")

        for call in tool_calls:
            name = str(call["name"])
            args = dict(call.get("args") or {})
            call_id = str(call["id"])
            tool = tool_map.get(name)

            started = time.perf_counter()
            if tool is None or tool.coroutine is None:
                content = f"Unknown MCP tool '{name}'."
                artifact = {"is_error": True, "payload": {"error": content}}
            else:
                try:
                    content, artifact = await tool.coroutine(**args)
                except Exception as exc:
                    content = f"Tool execution error: {exc}"
                    artifact = {"is_error": True, "payload": {"error": content}}

            duration_ms = round((time.perf_counter() - started) * 1000.0, 2)
            is_error = bool(artifact.get("is_error", False))
            payload = artifact.get("payload")

            if name in {"add_to_cart", "view_cart"} and not is_error and isinstance(payload, dict):
                last_cart = payload
            elif name == "place_order" and not is_error:
                last_cart = None

            trace.append(
                {
                    "tool": name,
                    "args": args,
                    "is_error": is_error,
                    "duration_ms": duration_ms,
                    "result": payload,
                }
            )
            tool_messages.append(
                ToolMessage(content=content, tool_call_id=call_id, name=name)
            )

        return {
            "messages": tool_messages,
            "tool_trace": trace,
            "last_cart": last_cart,
            "tool_rounds": int(state.get("tool_rounds", 0)) + 1,
        }

    return tools_node
