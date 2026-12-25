"""Unit tests for SQLAlchemy models, enums, relationships, constraints, and seeding."""

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from app.db.base import Base  # noqa: E402
from app.db.enums import CartStatus, DietType, OrderStatus, VegType  # noqa: E402
from app.db.models import (  # noqa: E402
    Cart,
    CartItem,
    Dish,
    Order,
    OrderConfirmation,
    OrderItem,
    Restaurant,
    User,
    UserProfile,
)
import seed_database as seed_mod  # noqa: E402


def _make_sqlite_session():
    engine = create_engine("sqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def _enable_fk(dbapi_conn, _connection_record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    return sessionmaker(autocommit=False, autoflush=False, bind=engine)


def test_seed_database_idempotent(monkeypatch) -> None:
    """Seeding twice into a fresh DB yields exact 120 restaurants and 3,000 dishes."""
    testing_session = _make_sqlite_session()
    monkeypatch.setattr(seed_mod, "SessionLocal", testing_session)

    r1, d1 = seed_mod.seed_database()
    assert r1 == 120
    assert d1 == 3000

    r2, d2 = seed_mod.seed_database()
    assert r2 == 120
    assert d2 == 3000

    with testing_session() as db:
        r001 = db.get(Restaurant, "R001")
        d0001 = db.get(Dish, "D0001")
        closed_count = db.scalar(
            select(func.count()).select_from(Restaurant).where(Restaurant.is_open.is_(False))
        )
        assert r001 is not None and r001.city == "Bengaluru"
        assert d0001 is not None and d0001.restaurant_id == "R001"
        assert d0001.veg_type == VegType.VEG
        assert closed_count == 9


def test_user_profile_cart_order_relationships(monkeypatch) -> None:
    """Verify User, UserProfile, Cart, OrderConfirmation, and Order relationships & enums."""
    testing_session = _make_sqlite_session()
    monkeypatch.setattr(seed_mod, "SessionLocal", testing_session)
    seed_mod.seed_database()

    with testing_session() as db:
        user = User(email="alice@example.com", password_hash="hashed_pw", full_name="Alice")
        profile = UserProfile(
            user=user,
            city="Bengaluru",
            address="Indiranagar",
            diet=DietType.JAIN,
            allergens=["peanut"],
            budget=600,
        )
        db.add_all([user, profile])
        db.flush()

        dish = db.get(Dish, "D0001")
        assert dish is not None

        cart = Cart(user_id=user.id, restaurant_id=dish.restaurant_id, status=CartStatus.ACTIVE)
        db.add(cart)
        db.flush()
        db.add(CartItem(cart_id=cart.id, dish_id=dish.id, quantity=2, unit_price=dish.price))

        confirmation = OrderConfirmation(
            id="conf_test_123",
            user_id=user.id,
            cart_snapshot={"restaurant_id": dish.restaurant_id, "items": [{"dish_id": dish.id, "qty": 2}]},
            cart_snapshot_hash="abc123",
            total_amount=dish.price * 2,
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=5),
        )
        db.add(confirmation)
        db.flush()

        order = Order(
            user_id=user.id,
            restaurant_id=dish.restaurant_id,
            status=OrderStatus.PLACED,
            delivery_address="Indiranagar",
            subtotal=dish.price * 2,
            delivery_fee=0,
            total_amount=dish.price * 2,
            estimated_eta_minutes=25,
            confirmation_id=confirmation.id,
        )
        db.add(order)
        db.flush()
        db.add(
            OrderItem(
                order_id=order.id,
                dish_id=dish.id,
                dish_name=dish.name,
                quantity=2,
                unit_price=dish.price,
            )
        )
        db.commit()

        fetched_user = db.get(User, user.id)
        assert fetched_user is not None
        assert fetched_user.profile is not None
        assert fetched_user.profile.diet == DietType.JAIN
        assert fetched_user.carts[0].items[0].dish.id == "D0001"
        assert fetched_user.orders[0].confirmation.id == "conf_test_123"
        assert fetched_user.orders[0].items[0].quantity == 2


def test_db_constraints_and_active_cart_uniqueness() -> None:
    """Ensure DB check constraints and partial unique active cart index reject bad data."""
    testing_session = _make_sqlite_session()

    with testing_session() as db:
        user = User(email="bob@example.com", password_hash="hashed_pw")
        db.add(user)
        db.flush()

        restaurant = Restaurant(
            id="R999",
            name="Test Cafe",
            city="Bengaluru",
            cuisine="South Indian",
            description="Test",
            lat=12.97,
            lng=77.59,
            rating=4.5,
            open_hours="10:00-22:00",
            is_open=True,
            price_band=2,
        )
        dish = Dish(
            id="D9999",
            restaurant_id="R999",
            name="Dosa",
            veg_type=VegType.VEG,
            jain_friendly=True,
            spice_level=2,
            allergens=[],
            price=150,
            prep_minutes=10,
            rating=4.2,
        )
        db.add_all([restaurant, dish])
        db.commit()

        # Negative quantity rejected
        cart = Cart(user_id=user.id, restaurant_id="R999", status=CartStatus.ACTIVE)
        db.add(cart)
        db.flush()
        db.add(CartItem(cart_id=cart.id, dish_id="D9999", quantity=0, unit_price=150))
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

        # Second ACTIVE cart for same user rejected
        c1 = Cart(user_id=user.id, restaurant_id="R999", status=CartStatus.ACTIVE)
        db.add(c1)
        db.commit()
        c2 = Cart(user_id=user.id, restaurant_id="R999", status=CartStatus.ACTIVE)
        db.add(c2)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

        # Multiple CHECKED_OUT carts for same user allowed
        c3 = Cart(user_id=user.id, restaurant_id="R999", status=CartStatus.CHECKED_OUT)
        c4 = Cart(user_id=user.id, restaurant_id="R999", status=CartStatus.CHECKED_OUT)
        db.add_all([c3, c4])
        db.commit()

        # Negative budget rejected
        db.add(UserProfile(user_id=user.id, budget=-10))
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
