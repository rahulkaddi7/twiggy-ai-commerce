"""Unit tests for Haversine ETA calculation and simulated order lifecycle transitions."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.core.exceptions import ConflictError
from app.db.enums import DietType, OrderStatus
from app.db.models import Dish, Order, OrderConfirmation, User, UserProfile
from app.services.delivery_service import CITY_CENTERS, estimate_delivery_eta, haversine_km
from app.services.order_service import transition_order_status
from app.simulator.order_simulator import advance_eligible_orders


def test_haversine_and_eta_calculation() -> None:
    """ETA equals dish prep minutes plus simulated urban travel time."""
    b_lat, b_lng = CITY_CENTERS["bengaluru"]
    same_dist = haversine_km(b_lat, b_lng, b_lat, b_lng)
    assert same_dist == pytest.approx(0.0, abs=1e-6)

    dist, travel, total = estimate_delivery_eta(
        prep_minutes=15,
        user_lat=b_lat,
        user_lng=b_lng,
        restaurant_lat=b_lat + 0.045,
        restaurant_lng=b_lng,
    )
    assert 4.5 <= dist <= 5.5
    assert travel >= 4
    assert total == 15 + travel


def test_order_simulator_progression_and_cancelled_isolation(test_db_session_factory) -> None:
    """Simulator advances active orders step-by-step and skips CANCELLED/DELIVERED orders."""
    now = datetime.now(timezone.utc)
    with test_db_session_factory() as db:
        user = User(email="sim@example.com", password_hash="hash")
        profile = UserProfile(user=user, city="Bengaluru", diet=DietType.VEG, allergens=[], budget=500)
        db.add_all([user, profile])
        db.flush()

        dish = db.get(Dish, "D0001")
        assert dish is not None

        c1 = OrderConfirmation(
            id="conf_sim_1",
            user_id=user.id,
            cart_snapshot={},
            cart_snapshot_hash="h1",
            total_amount=dish.price,
            expires_at=now + timedelta(minutes=5),
        )
        c2 = OrderConfirmation(
            id="conf_sim_2",
            user_id=user.id,
            cart_snapshot={},
            cart_snapshot_hash="h2",
            total_amount=dish.price,
            expires_at=now + timedelta(minutes=5),
        )
        db.add_all([c1, c2])
        db.flush()

        old_ts = now - timedelta(seconds=60)
        active_order = Order(
            user_id=user.id,
            restaurant_id=dish.restaurant_id,
            status=OrderStatus.PLACED,
            delivery_address="Indiranagar",
            subtotal=dish.price,
            delivery_fee=0,
            total_amount=dish.price,
            estimated_eta_minutes=25,
            confirmation_id=c1.id,
            placed_at=old_ts,
            status_updated_at=old_ts,
        )
        cancelled_order = Order(
            user_id=user.id,
            restaurant_id=dish.restaurant_id,
            status=OrderStatus.CANCELLED,
            delivery_address="Indiranagar",
            subtotal=dish.price,
            delivery_fee=0,
            total_amount=dish.price,
            estimated_eta_minutes=25,
            confirmation_id=c2.id,
            placed_at=old_ts,
            status_updated_at=old_ts,
            cancelled_at=old_ts,
        )
        db.add_all([active_order, cancelled_order])
        db.commit()

        # Invalid backward transition rejected
        with pytest.raises(ConflictError):
            transition_order_status(db, active_order, OrderStatus.DELIVERED)

        # Progress through full lifecycle: PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED
        expected_sequence = [
            OrderStatus.ACCEPTED,
            OrderStatus.PREPARING,
            OrderStatus.OUT_FOR_DELIVERY,
            OrderStatus.DELIVERED,
        ]
        tick_time = now
        for expected in expected_sequence:
            updated = advance_eligible_orders(db, step_seconds=15, now=tick_time)
            assert updated == 1
            db.refresh(active_order)
            db.refresh(cancelled_order)
            assert active_order.status == expected
            assert cancelled_order.status == OrderStatus.CANCELLED
            tick_time += timedelta(seconds=20)

        # Once DELIVERED, simulator makes 0 more updates
        assert advance_eligible_orders(db, step_seconds=15, now=tick_time) == 0
