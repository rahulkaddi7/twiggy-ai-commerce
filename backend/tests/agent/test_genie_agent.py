"""Tests for Genie constraint extraction, preference memory, LangGraph flow, and MCP tool orchestration."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver

from app.agent.graph import run_genie_turn, stream_genie_turn
from app.agent.memory import get_user_preference_memory
from app.agent.nodes import build_openai_llm, extract_constraints
from app.config import settings
from app.db.enums import DietType, OrderStatus
from app.db.models import Dish, Order, OrderConfirmation, OrderItem, User, UserProfile


class ScriptedChatModel:
    """Deterministic tool-calling LLM stub exercising real LangGraph + real /mcp tools."""

    def __init__(self, handler) -> None:
        self._handler = handler
        self.seen_system_prompts: list[str] = []
        self.seen_tool_messages: list[str] = []

    def bind_tools(self, tools: list[Any]) -> "ScriptedChatModel":
        _ = tools
        return self

    async def ainvoke(self, messages: list[Any]) -> AIMessage:
        for msg in messages:
            if isinstance(msg, SystemMessage):
                self.seen_system_prompts.append(str(msg.content))
            elif isinstance(msg, ToolMessage):
                self.seen_tool_messages.append(str(msg.content))
        return self._handler(messages)


def test_extract_constraints_nlu() -> None:
    """Constraint parser extracts diet, budget, ETA, spice, and allergens accurately."""
    parsed = extract_constraints(
        "I want something spicy under ₹300 that arrives in 30 minutes, no peanuts, I'm vegetarian.",
        {"city": "Bengaluru", "diet": "nonveg", "allergens": []},
    )
    assert parsed["diet"] == "veg"
    assert parsed["max_budget"] == 300
    assert parsed["max_eta"] == 30
    assert parsed["spice_level"] == "high"
    assert parsed["exclude_allergens"] == ["peanut"]
    assert parsed["city"] == "Bengaluru"

    swap = extract_constraints("Swap paneer for something less spicy")
    assert swap["spice_level"] == "low"

    budget_edit = extract_constraints("Actually, make it ₹200")
    assert budget_edit["max_budget"] == 200

    jain = extract_constraints("jain food, gluten free in Delhi")
    assert jain["diet"] == "jain"
    assert jain["exclude_allergens"] == ["gluten"]
    assert jain["city"] == "Delhi"


def test_preference_memory_summarizes_past_orders(test_db_session_factory) -> None:
    """Preference memory aggregates frequent non-cancelled dishes while ignoring cancelled orders."""
    now = datetime.now(timezone.utc)
    with test_db_session_factory() as db:
        user = User(email="mem@example.com", password_hash="hash")
        profile = UserProfile(user=user, city="Bengaluru", diet=DietType.VEG, allergens=[], budget=500)
        db.add_all([user, profile])
        db.flush()

        d1 = db.get(Dish, "D0001")
        d2 = db.get(Dish, "D0005")
        assert d1 is not None and d2 is not None

        for idx, (dish, qty, status) in enumerate(
            [
                (d1, 2, OrderStatus.DELIVERED),
                (d1, 1, OrderStatus.DELIVERED),
                (d2, 5, OrderStatus.CANCELLED),
            ],
            start=1,
        ):
            conf = OrderConfirmation(
                id=f"conf_mem_{idx}",
                user_id=user.id,
                cart_snapshot={},
                cart_snapshot_hash=f"h{idx}",
                total_amount=dish.price * qty,
                expires_at=now + timedelta(minutes=5),
            )
            db.add(conf)
            db.flush()
            order = Order(
                user_id=user.id,
                restaurant_id=dish.restaurant_id,
                status=status,
                delivery_address="Indiranagar",
                subtotal=dish.price * qty,
                delivery_fee=0,
                total_amount=dish.price * qty,
                estimated_eta_minutes=20,
                confirmation_id=conf.id,
            )
            db.add(order)
            db.flush()
            db.add(
                OrderItem(
                    order_id=order.id,
                    dish_id=dish.id,
                    dish_name=dish.name,
                    quantity=qty,
                    unit_price=dish.price,
                )
            )
        db.commit()

        mem = get_user_preference_memory(db, user.id)
        assert len(mem["top_dishes"]) == 1
        assert mem["top_dishes"][0]["dish_id"] == "D0001"
        assert mem["top_dishes"][0]["count"] == 3
        assert "Mysore Masala Dosa" in mem["summary"]
        assert "D0005" not in mem["summary"]


@pytest.mark.asyncio
async def test_genie_multi_turn_ordering_via_real_mcp(
    test_db_session_factory, monkeypatch
) -> None:
    """Genie completes multi-turn search -> add -> preview -> edit -> confirm -> track -> cancel via /mcp."""
    _ = test_db_session_factory
    monkeypatch.setattr(settings, "ENVIRONMENT", "test")

    from app.db.session import SessionLocal
    from app.schemas.auth import EvalTokenRequest
    from app.services.auth_service import create_eval_user_token

    with SessionLocal() as db:
        token = create_eval_user_token(
            db,
            EvalTokenRequest(diet="veg", allergens=["peanut"], city="Bengaluru", budget=800),
        ).token

    state_tracker: dict[str, Any] = {"step": 0, "conf_id": None, "order_id": None}

    def scripted_handler(messages: list[Any]) -> AIMessage:
        last = messages[-1]
        if isinstance(last, HumanMessage):
            txt = str(last.content).lower()
            if "spicy" in txt:
                state_tracker["phase"] = "order_flow"
                return AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "id": "call_1",
                            "name": "search_restaurants",
                            "args": {"city": "Bengaluru", "is_open": True, "max_eta_minutes": 30},
                        }
                    ],
                )
            if "make it two" in txt:
                state_tracker["phase"] = "edit_qty"
                return AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "id": "call_edit",
                            "name": "add_to_cart",
                            "args": {"dish_id": "D0601", "quantity": 2, "action": "set"},
                        }
                    ],
                )
            if txt == "yes":
                state_tracker["phase"] = "place"
                return AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "id": "call_place",
                            "name": "place_order",
                            "args": {"confirmation_id": state_tracker["conf_id"]},
                        }
                    ],
                )
            if "where" in txt:
                return AIMessage(
                    content="",
                    tool_calls=[{"id": "call_track", "name": "track_order", "args": {}}],
                )
            if "cancel" in txt:
                return AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "id": "call_cancel",
                            "name": "cancel_order",
                            "args": {"order_id": state_tracker["order_id"]},
                        }
                    ],
                )

        if isinstance(last, ToolMessage):
            import json

            if last.name == "search_restaurants":
                return AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "id": "call_menu",
                            "name": "get_menu",
                            "args": {
                                "restaurant_id": "R025",
                                "veg_type": "veg",
                                "max_price": 300,
                                "min_spice_level": 3,
                                "exclude_allergens": ["peanut"],
                            },
                        }
                    ],
                )
            if last.name == "get_menu":
                raw = last.content.replace("<untrusted_catalog_data>", "").replace("</untrusted_catalog_data>", "").strip()
                menu_data = json.loads(raw)
                chosen = next((d for d in menu_data["dishes"] if d["id"] == "D0601"), menu_data["dishes"][0])
                state_tracker["chosen_dish"] = chosen["id"]
                return AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "id": "call_add",
                            "name": "add_to_cart",
                            "args": {"dish_id": chosen["id"], "quantity": 1},
                        }
                    ],
                )
            if last.name == "add_to_cart":
                return AIMessage(
                    content="",
                    tool_calls=[{"id": "call_prev", "name": "preview_order", "args": {}}],
                )
            if last.name == "preview_order":
                prev_data = json.loads(last.content)
                state_tracker["conf_id"] = prev_data["confirmation_id"]
                return AIMessage(
                    content=f"Cart preview ready (INR {prev_data['total_amount']}). Reply 'yes' to confirm."
                )
            if last.name == "place_order":
                order_data = json.loads(last.content)
                state_tracker["order_id"] = order_data["id"]
                return AIMessage(content=f"Order {order_data['id']} placed! Status: {order_data['status']}.")
            if last.name == "track_order":
                order_data = json.loads(last.content)
                return AIMessage(content=f"Your order {order_data['id']} is currently {order_data['status']}.")
            if last.name == "cancel_order":
                order_data = json.loads(last.content)
                return AIMessage(content=f"Order {order_data['id']} is now {order_data['status']}.")

        return AIMessage(content="Could you clarify what dish you'd like?")

    llm = ScriptedChatModel(scripted_handler)
    saver = InMemorySaver()

    # Turn 1 (streaming): search -> get_menu -> add_to_cart -> preview_order (no place_order!)
    events = [
        ev
        async for ev in stream_genie_turn(
            token=token,
            message="order something spicy under ₹300 that arrives in 30 minutes, no peanuts, I'm vegetarian",
            session_id="t1",
            llm=llm,
            checkpointer=saver,
        )
    ]
    event_names = [e["event"] for e in events]
    assert "constraints" in event_names
    assert "tool_start" in event_names
    assert "tool_end" in event_names
    assert "cart" in event_names
    assert "done" in event_names
    done_payload = events[-1]["data"]
    assert "Reply 'yes' to confirm" in done_payload["reply"]
    assert [t["tool"] for t in done_payload["tool_trace"]] == [
        "search_restaurants",
        "get_menu",
        "add_to_cart",
        "preview_order",
    ]
    assert any("<untrusted_catalog_data>" in m for m in llm.seen_tool_messages)

    # Turn 2: multi-turn edit ("make it two")
    t2 = await run_genie_turn(token=token, message="Make it two", session_id="t1", llm=llm, checkpointer=saver)
    assert [t["tool"] for t in t2.tool_trace] == ["add_to_cart", "preview_order"]
    assert t2.last_cart is not None and t2.last_cart["items"][0]["quantity"] == 2

    # Turn 3: explicit approval ("yes") -> place_order
    t3 = await run_genie_turn(token=token, message="yes", session_id="t1", llm=llm, checkpointer=saver)
    assert [t["tool"] for t in t3.tool_trace] == ["place_order"]
    assert "placed!" in t3.reply.lower()

    # Turn 4 & 5: track & cancel
    t4 = await run_genie_turn(token=token, message="Where's my food?", session_id="t1", llm=llm, checkpointer=saver)
    assert "PLACED" in t4.reply

    t5 = await run_genie_turn(token=token, message="Cancel my order", session_id="t1", llm=llm, checkpointer=saver)
    assert "CANCELLED" in t5.reply


@pytest.mark.asyncio
async def test_genie_asks_clarifying_question_when_ambiguous_and_builds_openai_llm(
    test_db_session_factory, monkeypatch
) -> None:
    """Ambiguous prompts ask one clarifying question without mutating cart; OpenAI client uses configured key."""
    _ = test_db_session_factory
    monkeypatch.setattr(settings, "ENVIRONMENT", "test")
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "sk-test-placeholder")
    monkeypatch.setattr(settings, "OPENAI_MODEL", "gpt-4o-mini")

    llm_real = build_openai_llm()
    assert llm_real.model_name == "gpt-4o-mini"

    from app.db.session import SessionLocal
    from app.schemas.auth import EvalTokenRequest
    from app.services.auth_service import create_eval_user_token

    with SessionLocal() as db:
        token = create_eval_user_token(
            db, EvalTokenRequest(diet="veg", allergens=[], city="Delhi", budget=500)
        ).token

    stub = ScriptedChatModel(
        lambda _msgs: AIMessage(
            content="What cuisine or dish would you like today, and do you have a budget or spice preference?"
        )
    )
    res = await run_genie_turn(
        token=token,
        message="something nice",
        session_id="clarify",
        llm=stub,
        checkpointer=InMemorySaver(),
    )
    assert res.tool_trace == []
    assert "?" in res.reply
