"""Authenticated chat, SSE streaming, and preference memory endpoints for Genie."""

from __future__ import annotations

import json
import logging
from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from sse_starlette.sse import EventSourceResponse

from app.agent.graph import run_genie_turn, stream_genie_turn
from app.agent.memory import get_user_preference_memory
from app.core.rate_limit import enforce_chat_rate_limit
from app.db.models import User
from app.db.session import get_db
from app.dependencies import get_current_user, oauth2_scheme

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/chat", tags=["chat"])


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=800)
    session_id: str = Field(default="default", min_length=1, max_length=64)


class ChatResponse(BaseModel):
    reply: str
    session_id: str
    tool_trace: list[dict[str, Any]]
    extracted_constraints: dict[str, Any]
    last_cart: dict[str, Any] | None = None
    latency_ms: float
    token_usage: dict[str, int]
    estimated_cost_usd: float


@router.get("/memory")
def get_chat_memory(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return past-order preference summary for 'your usual' quick actions."""
    return get_user_preference_memory(db, current_user.id)


@router.post("", response_model=ChatResponse)
async def chat_turn(
    payload: ChatRequest,
    request: Request,
    token: str = Depends(oauth2_scheme),
    current_user: User = Depends(get_current_user),
) -> ChatResponse:
    """Execute one non-streaming Genie conversational turn over MCP tools."""
    enforce_chat_rate_limit(request, current_user)
    result = await run_genie_turn(
        token=token,
        message=payload.message,
        session_id=payload.session_id,
    )
    return ChatResponse(
        reply=result.reply,
        session_id=result.session_id,
        tool_trace=result.tool_trace,
        extracted_constraints=result.extracted_constraints,
        last_cart=result.last_cart,
        latency_ms=result.latency_ms,
        token_usage=result.token_usage,
        estimated_cost_usd=result.estimated_cost_usd,
    )


@router.post("/stream")
async def stream_chat_turn(
    payload: ChatRequest,
    request: Request,
    token: str = Depends(oauth2_scheme),
    current_user: User = Depends(get_current_user),
) -> EventSourceResponse:
    """Stream Genie tokens, tool execution traces, and cart updates over SSE."""
    enforce_chat_rate_limit(request, current_user)

    async def event_generator():
        try:
            async for event in stream_genie_turn(
                token=token,
                message=payload.message,
                session_id=payload.session_id,
            ):
                if await request.is_disconnected():
                    break
                yield {
                    "event": event["event"],
                    "data": json.dumps(event["data"], ensure_ascii=False),
                }
        except Exception as exc:
            logger.exception("Genie SSE stream failed")
            yield {
                "event": "error",
                "data": json.dumps({"detail": str(exc)}, ensure_ascii=False),
            }

    return EventSourceResponse(event_generator())
