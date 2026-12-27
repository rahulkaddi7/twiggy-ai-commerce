"""LangGraph conversation and ordering state schema for Genie."""

from __future__ import annotations

from typing import Annotated, Any, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages


class GenieState(TypedDict, total=False):
    """State persisted across turns in a user's LangGraph thread."""

    messages: Annotated[list[AnyMessage], add_messages]
    user_id: str
    user_profile: dict[str, Any]
    preference_summary: str
    extracted_constraints: dict[str, Any]
    tool_trace: list[dict[str, Any]]
    last_cart: dict[str, Any] | None
    token_usage: dict[str, int]
    tool_rounds: int
