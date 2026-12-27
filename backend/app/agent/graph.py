"""LangGraph orchestration and MCP-backed execution entrypoints for Genie."""

from __future__ import annotations

import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any, Literal

import anyio
import httpx2
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from app.agent.memory import build_thread_id, checkpointer as default_checkpointer, get_user_preference_memory
from app.agent.nodes import (
    MAX_TOOL_ROUNDS,
    build_openai_llm,
    extract_constraints,
    load_mcp_tools,
    make_agent_node,
    make_tools_node,
)
from app.agent.state import GenieState
from app.config import settings
from app.db import session as db_session
from app.dependencies import resolve_user_from_token
from app.services.cart_service import view_cart as load_user_cart
from app.services.guardrails import check_chat_domain_scope


@dataclass
class GenieTurnResult:
    """Structured output returned after completing one conversational turn."""

    reply: str
    session_id: str
    tool_trace: list[dict[str, Any]] = field(default_factory=list)
    extracted_constraints: dict[str, Any] = field(default_factory=dict)
    last_cart: dict[str, Any] | None = None
    latency_ms: float = 0.0
    token_usage: dict[str, int] = field(default_factory=dict)
    estimated_cost_usd: float = 0.0


def estimate_cost_usd(token_usage: dict[str, int], model_name: str | None = None) -> float:
    """Estimate USD cost using published OpenAI per-1M token pricing for common models."""
    model = (model_name or settings.OPENAI_MODEL).lower()
    if "gpt-4o-mini" in model:
        in_rate, out_rate = 0.15 / 1_000_000, 0.60 / 1_000_000
    elif "gpt-4o" in model:
        in_rate, out_rate = 2.50 / 1_000_000, 10.00 / 1_000_000
    else:
        in_rate, out_rate = 0.15 / 1_000_000, 0.60 / 1_000_000
    in_tok = token_usage.get("input_tokens", 0)
    out_tok = token_usage.get("output_tokens", 0)
    return round(in_tok * in_rate + out_tok * out_rate, 6)


def _extract_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = [
            item.get("text", "") if isinstance(item, dict) else str(item)
            for item in content
        ]
        return "".join(parts)
    return str(content or "")


def build_genie_graph(
    llm: Any,
    tools: list[Any],
    *,
    checkpointer: BaseCheckpointSaver[Any] | None = default_checkpointer,
) -> CompiledStateGraph:
    """Compile the Genie LangGraph ReAct workflow."""
    llm_with_tools = llm.bind_tools(tools)

    def should_continue(state: GenieState) -> Literal["tools", "__end__"]:
        messages = state.get("messages") or []
        if not messages:
            return END
        last_msg = messages[-1]
        has_calls = bool(getattr(last_msg, "tool_calls", None))
        if has_calls and int(state.get("tool_rounds", 0)) < MAX_TOOL_ROUNDS:
            return "tools"
        return END

    graph = StateGraph(GenieState)
    graph.add_node("agent", make_agent_node(llm_with_tools))
    graph.add_node("tools", make_tools_node(tools))

    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", should_continue, {"tools": "tools", END: END})
    graph.add_edge("tools", "agent")

    return graph.compile(checkpointer=checkpointer)


def _load_turn_context_sync(token: str, message: str) -> dict[str, Any]:
    with db_session.SessionLocal() as db:
        user = resolve_user_from_token(token, db)
        profile = user.profile
        profile_dict: dict[str, Any] = {
            "user_id": user.id,
            "city": profile.city if profile else "Bengaluru",
            "address": profile.address if profile else "",
            "diet": profile.diet.value if profile else "veg",
            "allergens": list(profile.allergens or []) if profile else [],
            "budget": profile.budget if profile else 500,
        }
        memory = get_user_preference_memory(db, user.id)
        cart_out = load_user_cart(db, user).model_dump(mode="json")
        constraints = extract_constraints(message, profile_dict)
        return {
            "user_id": user.id,
            "user_profile": profile_dict,
            "preference_summary": memory["summary"],
            "extracted_constraints": constraints,
            "last_cart": cart_out,
        }


@asynccontextmanager
async def _open_mcp_session(
    token: str,
    *,
    mcp_url: str | None = None,
    asgi_app: Any = None,
) -> AsyncIterator[ClientSession]:
    headers = {"Authorization": f"Bearer {token}"}

    if mcp_url:
        async with httpx2.AsyncClient(headers=headers) as http_client:
            async with streamable_http_client(mcp_url, http_client=http_client) as (r, w):
                async with ClientSession(r, w) as session:
                    await session.initialize()
                    yield session
        return

    if asgi_app is None:
        from app.main import app as fastapi_app

        asgi_app = fastapi_app

    from app.mcp.server import mcp_server

    mgr = getattr(mcp_server._lowlevel_server, "_session_manager", None)
    needs_lifespan = mgr is None or mgr._task_group is None

    if needs_lifespan:
        async with asgi_app.router.lifespan_context(asgi_app):
            async with httpx2.AsyncClient(
                transport=httpx2.ASGITransport(app=asgi_app),
                base_url="http://testserver",
                headers=headers,
            ) as http_client:
                async with streamable_http_client("http://testserver/mcp", http_client=http_client) as (r, w):
                    async with ClientSession(r, w) as session:
                        await session.initialize()
                        yield session
    else:
        async with httpx2.AsyncClient(
            transport=httpx2.ASGITransport(app=asgi_app),
            base_url="http://testserver",
            headers=headers,
        ) as http_client:
            async with streamable_http_client("http://testserver/mcp", http_client=http_client) as (r, w):
                async with ClientSession(r, w) as session:
                    await session.initialize()
                    yield session


async def run_genie_turn(
    *,
    token: str,
    message: str,
    session_id: str = "default",
    llm: Any | None = None,
    llm_factory: Callable[[], Any] | None = None,
    mcp_url: str | None = None,
    asgi_app: Any = None,
    checkpointer: BaseCheckpointSaver[Any] | None = default_checkpointer,
) -> GenieTurnResult:
    """Execute one Genie conversational turn over MCP tools and return structured result."""
    started = time.perf_counter()
    context_data = await anyio.to_thread.run_sync(_load_turn_context_sync, token, message)

    scoped_reply = check_chat_domain_scope(message)
    if scoped_reply is not None:
        return GenieTurnResult(
            reply=scoped_reply,
            session_id=session_id,
            tool_trace=[],
            extracted_constraints=context_data["extracted_constraints"],
            last_cart=context_data["last_cart"],
            latency_ms=round((time.perf_counter() - started) * 1000.0, 2),
            token_usage={"input_tokens": 0, "output_tokens": 0, "total_tokens": 0},
            estimated_cost_usd=0.0,
        )

    active_llm = llm or (llm_factory() if llm_factory else build_openai_llm(streaming=False))
    thread_id = build_thread_id(context_data["user_id"], session_id)
    config = {"configurable": {"thread_id": thread_id}}

    async with _open_mcp_session(token, mcp_url=mcp_url, asgi_app=asgi_app) as mcp_session:
        tools = await load_mcp_tools(mcp_session)
        compiled = build_genie_graph(active_llm, tools, checkpointer=checkpointer)

        initial_state: GenieState = {
            "messages": [HumanMessage(content=message)],
            "user_id": context_data["user_id"],
            "user_profile": context_data["user_profile"],
            "preference_summary": context_data["preference_summary"],
            "extracted_constraints": context_data["extracted_constraints"],
            "tool_trace": [],
            "last_cart": context_data["last_cart"],
            "token_usage": {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0},
            "tool_rounds": 0,
        }
        final_state = await compiled.ainvoke(initial_state, config=config)

    latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
    messages = final_state.get("messages") or []
    reply = ""
    for msg in reversed(messages):
        if isinstance(msg, AIMessage):
            reply = _extract_text(msg.content)
            break

    usage = dict(final_state.get("token_usage") or {})
    return GenieTurnResult(
        reply=reply,
        session_id=session_id,
        tool_trace=list(final_state.get("tool_trace") or []),
        extracted_constraints=context_data["extracted_constraints"],
        last_cart=final_state.get("last_cart"),
        latency_ms=latency_ms,
        token_usage=usage,
        estimated_cost_usd=estimate_cost_usd(usage),
    )


async def stream_genie_turn(
    *,
    token: str,
    message: str,
    session_id: str = "default",
    llm: Any | None = None,
    llm_factory: Callable[[], Any] | None = None,
    mcp_url: str | None = None,
    asgi_app: Any = None,
    checkpointer: BaseCheckpointSaver[Any] | None = default_checkpointer,
) -> AsyncIterator[dict[str, Any]]:
    """Stream Genie reasoning tokens, tool call traces, and cart updates for SSE."""
    started = time.perf_counter()
    context_data = await anyio.to_thread.run_sync(_load_turn_context_sync, token, message)
    yield {"event": "constraints", "data": context_data["extracted_constraints"]}

    scoped_reply = check_chat_domain_scope(message)
    if scoped_reply is not None:
        yield {"event": "token", "data": {"content": scoped_reply}}
        yield {
            "event": "done",
            "data": {
                "reply": scoped_reply,
                "session_id": session_id,
                "tool_trace": [],
                "extracted_constraints": context_data["extracted_constraints"],
                "last_cart": context_data["last_cart"],
                "latency_ms": round((time.perf_counter() - started) * 1000.0, 2),
                "token_usage": {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0},
                "estimated_cost_usd": 0.0,
            },
        }
        return

    active_llm = llm or (llm_factory() if llm_factory else build_openai_llm(streaming=True))
    thread_id = build_thread_id(context_data["user_id"], session_id)
    config = {"configurable": {"thread_id": thread_id}}

    final_reply_parts: list[str] = []
    tool_trace: list[dict[str, Any]] = []
    last_cart = context_data["last_cart"]
    token_usage: dict[str, int] = {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}

    async with _open_mcp_session(token, mcp_url=mcp_url, asgi_app=asgi_app) as mcp_session:
        tools = await load_mcp_tools(mcp_session)
        compiled = build_genie_graph(active_llm, tools, checkpointer=checkpointer)

        initial_state: GenieState = {
            "messages": [HumanMessage(content=message)],
            "user_id": context_data["user_id"],
            "user_profile": context_data["user_profile"],
            "preference_summary": context_data["preference_summary"],
            "extracted_constraints": context_data["extracted_constraints"],
            "tool_trace": [],
            "last_cart": last_cart,
            "token_usage": token_usage,
            "tool_rounds": 0,
        }

        seen_trace_count = 0
        async for mode, chunk in compiled.astream(
            initial_state, config=config, stream_mode=["messages", "updates"]
        ):
            if mode == "messages":
                msg_chunk, metadata = chunk
                node_name = metadata.get("langgraph_node")
                if node_name == "agent" and not getattr(msg_chunk, "tool_call_chunks", None):
                    text_piece = _extract_text(getattr(msg_chunk, "content", ""))
                    if text_piece and not getattr(msg_chunk, "tool_calls", None):
                        final_reply_parts.append(text_piece)
                        yield {"event": "token", "data": {"content": text_piece}}
            elif mode == "updates":
                if "agent" in chunk:
                    agent_out = chunk["agent"]
                    token_usage = dict(agent_out.get("token_usage") or token_usage)
                    for msg in agent_out.get("messages") or []:
                        for tc in getattr(msg, "tool_calls", None) or []:
                            yield {
                                "event": "tool_start",
                                "data": {"tool": tc.get("name"), "args": tc.get("args", {})},
                            }
                if "tools" in chunk:
                    tools_out = chunk["tools"]
                    tool_trace = list(tools_out.get("tool_trace") or tool_trace)
                    for entry in tool_trace[seen_trace_count:]:
                        yield {"event": "tool_end", "data": entry}
                    seen_trace_count = len(tool_trace)
                    if tools_out.get("last_cart") != last_cart:
                        last_cart = tools_out.get("last_cart")
                        yield {"event": "cart", "data": last_cart}

    latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
    reply = "".join(final_reply_parts)
    yield {
        "event": "done",
        "data": {
            "reply": reply,
            "session_id": session_id,
            "tool_trace": tool_trace,
            "extracted_constraints": context_data["extracted_constraints"],
            "last_cart": last_cart,
            "latency_ms": latency_ms,
            "token_usage": token_usage,
            "estimated_cost_usd": estimate_cost_usd(token_usage),
        },
    }
