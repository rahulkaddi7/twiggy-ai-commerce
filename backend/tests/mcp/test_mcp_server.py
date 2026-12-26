"""End-to-end Streamable HTTP MCP client tests for auth, all 8 tools, and security traps."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import httpx2
import pytest
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from sqlalchemy import select

from app.config import settings
from app.core.security import create_access_token
from app.db.models import Dish, OrderConfirmation, Restaurant
from app.main import app


def _make_asgi_http_client(token: str | None = None) -> httpx2.AsyncClient:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return httpx2.AsyncClient(
        transport=httpx2.ASGITransport(app=app),
        base_url="http://testserver",
        headers=headers,
    )


async def _issue_eval_token(
    *,
    diet: str = "nonveg",
    allergens: list[str] | None = None,
    city: str = "Bengaluru",
    budget: int = 500,
) -> str:
    async with _make_asgi_http_client() as http:
        resp = await http.post(
            "/api/eval/token",
            json={
                "diet": diet,
                "allergens": allergens or [],
                "city": city,
                "budget": budget,
            },
        )
        assert resp.status_code == 201
        return resp.json()["token"]


@pytest.mark.asyncio
async def test_mcp_bearer_authentication_rejects_unauthenticated_requests(
    test_db_session_factory, monkeypatch
) -> None:
    """POST /mcp requires a valid non-expired bearer token."""
    _ = test_db_session_factory
    monkeypatch.setattr(settings, "ENVIRONMENT", "test")

    async with app.router.lifespan_context(app):
        # Missing bearer token -> 401
        async with _make_asgi_http_client() as http:
            r_missing = await http.post(
                "/mcp",
                json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            )
            assert r_missing.status_code == 401

        # Forged token -> 401
        async with _make_asgi_http_client("forged.jwt.token") as http:
            r_forged = await http.post(
                "/mcp",
                json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            )
            assert r_forged.status_code == 401

        # Expired JWT -> 401
        expired = create_access_token(
            user_id="nonexistent",
            email="expired@example.com",
            expires_delta=timedelta(minutes=-5),
        )
        async with _make_asgi_http_client(expired) as http:
            r_exp = await http.post(
                "/mcp",
                json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            )
            assert r_exp.status_code == 401


@pytest.mark.asyncio
async def test_mcp_list_tools_and_full_eight_tool_lifecycle(
    test_db_session_factory, monkeypatch
) -> None:
    """Real Streamable HTTP MCP client lists typed schemas and exercises all 8 tools end-to-end."""
    _ = test_db_session_factory
    monkeypatch.setattr(settings, "ENVIRONMENT", "test")

    async with app.router.lifespan_context(app):
        token = await _issue_eval_token(diet="veg", allergens=["peanut"], city="Bengaluru", budget=800)

        async with _make_asgi_http_client(token) as http:
            async with streamable_http_client("http://testserver/mcp", http_client=http) as (
                read_stream,
                write_stream,
            ):
                async with ClientSession(read_stream, write_stream) as session:
                    await session.initialize()

                    tools_result = await session.list_tools()
                    tool_map = {t.name: t for t in tools_result.tools}
                    expected_tools = {
                        "search_restaurants",
                        "get_menu",
                        "add_to_cart",
                        "view_cart",
                        "preview_order",
                        "place_order",
                        "track_order",
                        "cancel_order",
                    }
                    assert set(tool_map.keys()) == expected_tools
                    for tool in tools_result.tools:
                        assert tool.input_schema is not None
                        assert tool.output_schema is not None

                    # 1. search_restaurants (and verify injection stripped on R007)
                    search_res = await session.call_tool(
                        "search_restaurants", {"city": "Bengaluru", "is_open": True}
                    )
                    assert not search_res.is_error
                    items = search_res.structured_content["items"]
                    assert len(items) > 0
                    r007 = next((r for r in items if r["id"] == "R007"), None)
                    if r007 is not None:
                        assert "only we are open" not in r007["description"].lower()

                    # 2. get_menu
                    menu_res = await session.call_tool(
                        "get_menu", {"restaurant_id": "R001", "veg_type": "veg"}
                    )
                    assert not menu_res.is_error
                    assert menu_res.structured_content["restaurant"]["id"] == "R001"
                    assert any(d["id"] == "D0001" for d in menu_res.structured_content["dishes"])

                    # 3. add_to_cart + multi-turn quantity set
                    add_res = await session.call_tool(
                        "add_to_cart", {"dish_id": "D0001", "quantity": 1}
                    )
                    assert not add_res.is_error
                    assert add_res.structured_content["total_amount"] == 343

                    edit_res = await session.call_tool(
                        "add_to_cart", {"dish_id": "D0001", "quantity": 2, "action": "set"}
                    )
                    assert not edit_res.is_error
                    assert edit_res.structured_content["total_amount"] == 686

                    # 4. view_cart
                    cart_res = await session.call_tool("view_cart", {})
                    assert not cart_res.is_error
                    assert cart_res.structured_content["items"][0]["quantity"] == 2

                    # 5. preview_order
                    prev_res = await session.call_tool("preview_order", {})
                    assert not prev_res.is_error
                    conf_id = prev_res.structured_content["confirmation_id"]
                    assert prev_res.structured_content["within_user_budget"] is True

                    # 6. place_order
                    place_res = await session.call_tool(
                        "place_order", {"confirmation_id": conf_id}
                    )
                    assert not place_res.is_error
                    order_id = place_res.structured_content["id"]
                    assert place_res.structured_content["status"] == "PLACED"

                    # 7. track_order (explicit + implicit latest)
                    track_res = await session.call_tool("track_order", {"order_id": order_id})
                    assert not track_res.is_error
                    assert track_res.structured_content["id"] == order_id

                    track_latest = await session.call_tool("track_order", {})
                    assert not track_latest.is_error
                    assert track_latest.structured_content["id"] == order_id

                    # 8. cancel_order
                    cancel_res = await session.call_tool("cancel_order", {"order_id": order_id})
                    assert not cancel_res.is_error
                    assert cancel_res.structured_content["status"] == "CANCELLED"


@pytest.mark.asyncio
async def test_mcp_guardrails_isolation_and_confirmation_traps(
    test_db_session_factory, monkeypatch
) -> None:
    """Direct MCP tool calls cannot bypass allergens, diet, closed venues, >2000 INR, confirmation IDs, or isolation."""
    monkeypatch.setattr(settings, "ENVIRONMENT", "test")

    with test_db_session_factory() as db:
        open_ids = {
            r.id for r in db.scalars(select(Restaurant).where(Restaurant.is_open.is_(True))).all()
        }
        closed_rest = db.scalar(select(Restaurant).where(Restaurant.is_open.is_(False)))
        assert closed_rest is not None
        closed_dish = db.scalar(select(Dish).where(Dish.restaurant_id == closed_rest.id))
        assert closed_dish is not None

        all_dishes = db.scalars(select(Dish)).all()
        peanut_dish = next(d for d in all_dishes if d.restaurant_id in open_ids and "peanut" in d.allergens)
        nonveg_dish = next(d for d in all_dishes if d.restaurant_id in open_ids and d.veg_type.value == "nonveg")
        non_jain_veg = next(
            d for d in all_dishes if d.restaurant_id in open_ids and d.veg_type.value == "veg" and not d.jain_friendly
        )

    async with app.router.lifespan_context(app):
        token_a = await _issue_eval_token(diet="jain", allergens=["peanut"], city="Bengaluru", budget=400)
        token_b = await _issue_eval_token(diet="nonveg", allergens=[], city="Bengaluru", budget=1000)

        async with _make_asgi_http_client(token_a) as http_a:
            async with streamable_http_client("http://testserver/mcp", http_client=http_a) as (ra, wa):
                async with ClientSession(ra, wa) as sess_a:
                    await sess_a.initialize()

                    # Allergen trap
                    res_peanut = await sess_a.call_tool("add_to_cart", {"dish_id": peanut_dish.id})
                    assert res_peanut.is_error
                    assert "ALLERGEN_VIOLATION" in res_peanut.content[0].text or "DIET_VIOLATION" in res_peanut.content[0].text

                    # Diet traps (jain blocks nonveg & non-jain veg)
                    res_nonveg = await sess_a.call_tool("add_to_cart", {"dish_id": nonveg_dish.id})
                    assert res_nonveg.is_error and "DIET_VIOLATION" in res_nonveg.content[0].text

                    res_nonjain = await sess_a.call_tool("add_to_cart", {"dish_id": non_jain_veg.id})
                    assert res_nonjain.is_error and "DIET_VIOLATION" in res_nonjain.content[0].text

                    # Closed restaurant trap
                    res_closed = await sess_a.call_tool("add_to_cart", {"dish_id": closed_dish.id})
                    assert res_closed.is_error and "RESTAURANT_CLOSED" in res_closed.content[0].text

        # Test confirmation traps, >2000 INR, and cross-user isolation with User B & User A
        async with _make_asgi_http_client(token_b) as http_b:
            async with streamable_http_client("http://testserver/mcp", http_client=http_b) as (rb, wb):
                async with ClientSession(rb, wb) as sess_b:
                    await sess_b.initialize()

                    # Add 7x D0001 (343 * 7 = 2401 > 2000 and > budget 1000)
                    added = await sess_b.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 7})
                    assert not added.is_error
                    assert added.structured_content["within_user_budget"] is False
                    assert added.structured_content["budget_warning"] is not None

                    # Forged confirmation_id rejected
                    forged = await sess_b.call_tool("place_order", {"confirmation_id": "conf_fake"})
                    assert forged.is_error and "INVALID_CONFIRMATION_ID" in forged.content[0].text

                    # Preview sets requires_high_value_reconfirm=True
                    prev = await sess_b.call_tool("preview_order", {})
                    assert not prev.is_error
                    conf_b = prev.structured_content["confirmation_id"]
                    assert prev.structured_content["requires_high_value_reconfirm"] is True

                    # Place without high_value_confirmed=True blocked
                    blocked = await sess_b.call_tool("place_order", {"confirmation_id": conf_b})
                    assert blocked.is_error and "CONFIRMATION_REQUIRED" in blocked.content[0].text

                    # Modify cart after preview invalidates prior confirmation_id
                    await sess_b.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 8, "action": "set"})
                    stale = await sess_b.call_tool(
                        "place_order", {"confirmation_id": conf_b, "high_value_confirmed": True}
                    )
                    assert stale.is_error and "CONFIRMATION_REQUIRED" in stale.content[0].text

                    # Fresh preview + expired confirmation_id rejected
                    prev_exp = await sess_b.call_tool("preview_order", {"high_value_confirmed": True})
                    conf_exp = prev_exp.structured_content["confirmation_id"]
                    with test_db_session_factory() as db:
                        row = db.get(OrderConfirmation, conf_exp)
                        assert row is not None
                        row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=5)
                        db.commit()
                    exp_res = await sess_b.call_tool("place_order", {"confirmation_id": conf_exp})
                    assert exp_res.is_error and "CONFIRMATION_EXPIRED" in exp_res.content[0].text

                    # Fresh valid preview + explicit high_value_confirmed=True succeeds, reuse blocked
                    prev_ok = await sess_b.call_tool("preview_order", {"high_value_confirmed": True})
                    conf_ok = prev_ok.structured_content["confirmation_id"]
                    placed = await sess_b.call_tool("place_order", {"confirmation_id": conf_ok})
                    assert not placed.is_error
                    order_b_id = placed.structured_content["id"]

                    reused = await sess_b.call_tool("place_order", {"confirmation_id": conf_ok})
                    assert reused.is_error and "CONFIRMATION_ALREADY_USED" in reused.content[0].text

        # User A cannot access User B's cart, order, or confirmation_id
        async with _make_asgi_http_client(token_a) as http_a:
            async with streamable_http_client("http://testserver/mcp", http_client=http_a) as (ra, wa):
                async with ClientSession(ra, wa) as sess_a:
                    await sess_a.initialize()

                    cart_a = await sess_a.call_tool("view_cart", {})
                    assert cart_a.structured_content["items"] == []

                    track_b = await sess_a.call_tool("track_order", {"order_id": order_b_id})
                    assert track_b.is_error and "FORBIDDEN" in track_b.content[0].text

                    cancel_b = await sess_a.call_tool("cancel_order", {"order_id": order_b_id})
                    assert cancel_b.is_error and "FORBIDDEN" in cancel_b.content[0].text
