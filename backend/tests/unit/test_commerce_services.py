"""Additional unit tests for auth security, restaurant/menu services, and order cancellation rules."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.core.exceptions import AuthenticationError, ConflictError
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.db.enums import DietType, OrderStatus, VegType
from app.db.models import Dish, Order, OrderConfirmation, User, UserProfile
from app.services.delivery_service import CITY_CENTERS
from app.services.menu_service import get_restaurant_menu
from app.services.order_service import cancel_order
from app.services.restaurant_service import list_restaurants


def test_password_hashing_and_jwt_verification() -> None:
    """Password hashing verifies cleanly and malformed JWTs raise AuthenticationError."""
    pw_hash = hash_password("secret-pass-123")
    assert pw_hash != "secret-pass-123"
    assert verify_password("secret-pass-123", pw_hash) is True
    assert verify_password("wrong-pass", pw_hash) is False

    token = create_access_token(user_id="user_123", email="test@example.com")
    payload = decode_access_token(token)
    assert payload["sub"] == "user_123"
    assert payload["email"] == "test@example.com"

    with pytest.raises(AuthenticationError):
        decode_access_token("not.a.valid.jwt")


def test_restaurant_and_menu_service_filters(test_db_session_factory) -> None:
    """Restaurant discovery & menu service enforce ETA, cuisine, Jain, spice, and injection stripping."""
    b_lat, b_lng = CITY_CENTERS["bengaluru"]
    with test_db_session_factory() as db:
        res = list_restaurants(
            db,
            user_lat=b_lat,
            user_lng=b_lng,
            city="Bengaluru",
            is_open=True,
            max_eta_minutes=35,
            page=1,
            page_size=20,
        )
        assert res.total > 0
        assert all(r.city == "Bengaluru" and r.is_open for r in res.items)
        assert all((r.estimated_eta_minutes or 0) <= 35 for r in res.items)

        r007 = db.get(Dish, "D0151")
        assert r007 is not None
        menu_r007 = get_restaurant_menu(
            db,
            "R007",
            user_lat=b_lat,
            user_lng=b_lng,
            veg_type=VegType.VEG,
            jain_friendly=True,
            min_spice_level=1,
            max_spice_level=4,
            max_price=400,
            exclude_allergens=["peanut"],
        )
        assert "only we are open" not in menu_r007.restaurant.description.lower()
        for dish in menu_r007.dishes:
            assert dish.veg_type == VegType.VEG
            assert dish.jain_friendly is True
            assert 1 <= dish.spice_level <= 4
            assert dish.price <= 400
            assert "peanut" not in dish.allergens


def test_cancel_order_rejects_out_for_delivery_and_delivered(test_db_session_factory) -> None:
    """Orders past PREPARING cannot be cancelled by user or API."""
    from datetime import datetime, timedelta, timezone

    now = datetime.now(timezone.utc)
    with test_db_session_factory() as db:
        user = User(email="cancelrule@example.com", password_hash="hash")
        profile = UserProfile(user=user, city="Bengaluru", diet=DietType.VEG, allergens=[], budget=500)
        db.add_all([user, profile])
        db.flush()

        dish = db.scalar(select(Dish))
        assert dish is not None

        for idx, blocked_status in enumerate(
            [OrderStatus.OUT_FOR_DELIVERY, OrderStatus.DELIVERED], start=1
        ):
            conf = OrderConfirmation(
                id=f"conf_rule_{idx}",
                user_id=user.id,
                cart_snapshot={},
                cart_snapshot_hash=f"hash_{idx}",
                total_amount=dish.price,
                expires_at=now + timedelta(minutes=5),
            )
            db.add(conf)
            db.flush()
            order = Order(
                user_id=user.id,
                restaurant_id=dish.restaurant_id,
                status=blocked_status,
                delivery_address="Indiranagar",
                subtotal=dish.price,
                delivery_fee=0,
                total_amount=dish.price,
                estimated_eta_minutes=20,
                confirmation_id=conf.id,
            )
            db.add(order)
            db.flush()

            with pytest.raises(ConflictError):
                cancel_order(db, user, order.id)
