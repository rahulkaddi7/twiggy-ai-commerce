"""Integration tests for /api/chat, /api/chat/stream SSE, /api/chat/memory, and /api/orders/{id}/stream."""

from __future__ import annotations

import json
from typing import Any

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage


class _FakeSSEChatModel:
    def bind_tools(self, tools: list[Any]) -> "_FakeSSEChatModel":
        _ = tools
        return self

    async def ainvoke(self, messages: list[Any]) -> AIMessage:
        last = messages[-1]
        if isinstance(last, HumanMessage):
            return AIMessage(
                content="",
                tool_calls=[{"id": "c1", "name": "add_to_cart", "args": {"dish_id": "D0001", "quantity": 1}}],
            )
        if isinstance(last, ToolMessage):
            return AIMessage(content="Added Mysore Masala Dosa to your cart.")
        return AIMessage(content="How can I help?")


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_chat_endpoints_require_auth(client: TestClient) -> None:
    """Chat and memory routes reject unauthenticated callers with 401."""
    assert client.get("/api/chat/memory").status_code == 401
    assert client.post("/api/chat", json={"message": "hi"}).status_code == 401
    assert client.post("/api/chat/stream", json={"message": "hi"}).status_code == 401


def test_chat_rest_and_sse_streaming_with_cart_and_memory(
    client: TestClient, monkeypatch
) -> None:
    """POST /api/chat and POST /api/chat/stream emit tool traces, cart updates, and memory."""
    import app.agent.graph as graph_mod

    monkeypatch.setattr(graph_mod, "build_openai_llm", lambda streaming=False: _FakeSSEChatModel())

    token = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500},
    ).json()["token"]

    # Stream endpoint emits SSE events
    with client.stream(
        "POST",
        "/api/chat/stream",
        headers=_auth(token),
        json={"message": "add Mysore Masala Dosa", "session_id": "sse1"},
    ) as resp:
        assert resp.status_code == 200
        body = "".join(resp.iter_text())

    assert "event: constraints" in body
    assert "event: tool_start" in body
    assert "event: tool_end" in body
    assert "event: cart" in body
    assert "event: done" in body
    assert "Added Mysore Masala Dosa to your cart." in body

    # Non-streaming POST /api/chat works cleanly
    chat_resp = client.post(
        "/api/chat",
        headers=_auth(token),
        json={"message": "add one more", "session_id": "sse2"},
    )
    assert chat_resp.status_code == 200
    data = chat_resp.json()
    assert data["last_cart"]["items"][0]["dish_id"] == "D0001"

    # Memory endpoint returns structured dictionary
    mem_resp = client.get("/api/chat/memory", headers=_auth(token))
    assert mem_resp.status_code == 200
    assert "summary" in mem_resp.json()


def test_order_status_sse_stream_emits_terminal_state(client: TestClient) -> None:
    """GET /api/orders/{id}/stream emits status event and closes cleanly when terminal."""
    token = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500},
    ).json()["token"]

    assert client.post("/api/carts/me/items", headers=_auth(token), json={"dish_id": "D0001", "quantity": 1}).status_code == 200
    conf_id = client.post("/api/orders/preview", headers=_auth(token), json={}).json()["confirmation_id"]
    order_id = client.post("/api/orders", headers=_auth(token), json={"confirmation_id": conf_id}).json()["id"]
    assert client.post(f"/api/orders/{order_id}/cancel", headers=_auth(token)).status_code == 200

    with client.stream("GET", f"/api/orders/{order_id}/stream", headers=_auth(token)) as resp:
        assert resp.status_code == 200
        body = "".join(resp.iter_text())

    assert "event: status" in body
    data_line = next(line for line in body.splitlines() if line.startswith("data:"))
    payload = json.loads(data_line[5:].strip())
    assert payload["id"] == order_id
    assert payload["status"] == "CANCELLED"
