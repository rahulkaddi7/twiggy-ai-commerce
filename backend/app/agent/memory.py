"""LangGraph thread checkpointer and past-order preference memory."""

from __future__ import annotations

from collections import Counter
from typing import Any

from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.db.enums import OrderStatus
from app.db.models import Order

checkpointer = InMemorySaver()


def build_thread_id(user_id: str, session_id: str = "default") -> str:
    """Scope LangGraph conversation checkpoints strictly to (user_id, session_id)."""
    clean_session = session_id.strip() or "default"
    return f"{user_id}:{clean_session}"


def get_user_preference_memory(db: Session, user_id: str, *, limit: int = 10) -> dict[str, Any]:
    """Summarize a user's historical non-cancelled orders for 'my usual' suggestions."""
    orders = (
        db.scalars(
            select(Order)
            .options(joinedload(Order.restaurant), joinedload(Order.items))
            .where(Order.user_id == user_id, Order.status != OrderStatus.CANCELLED)
            .order_by(Order.placed_at.desc())
            .limit(limit)
        )
        .unique()
        .all()
    )

    if not orders:
        return {
            "summary": "No past orders yet.",
            "top_dishes": [],
            "top_restaurants": [],
        }

    dish_counts: Counter[tuple[str, str, str, str]] = Counter()
    rest_counts: Counter[tuple[str, str]] = Counter()

    for order in orders:
        rest_name = order.restaurant.name if order.restaurant is not None else order.restaurant_id
        rest_counts[(order.restaurant_id, rest_name)] += 1
        for item in order.items:
            dish_counts[(item.dish_id, item.dish_name, order.restaurant_id, rest_name)] += item.quantity

    top_dishes = [
        {
            "dish_id": dish_id,
            "dish_name": dish_name,
            "restaurant_id": rest_id,
            "restaurant_name": rest_name,
            "count": count,
        }
        for (dish_id, dish_name, rest_id, rest_name), count in dish_counts.most_common(3)
    ]
    top_restaurants = [
        {"restaurant_id": rest_id, "restaurant_name": rest_name, "orders": count}
        for (rest_id, rest_name), count in rest_counts.most_common(3)
    ]

    parts = [
        f"{d['dish_name']} ({d['dish_id']}) from {d['restaurant_name']} ({d['restaurant_id']}, {d['count']}x)"
        for d in top_dishes
    ]
    summary = "Frequent past orders: " + "; ".join(parts) if parts else "No past orders yet."
    return {
        "summary": summary,
        "top_dishes": top_dishes,
        "top_restaurants": top_restaurants,
    }
