"""Integration tests for Commerce REST API endpoints (auth, catalog, cart, orders)."""

from __future__ import annotations

from fastapi.testclient import TestClient


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_signup_login_and_profile_update(client: TestClient) -> None:
    """User can sign up, log in via JSON & OAuth2 form, and update dietary profile."""
    signup_resp = client.post(
        "/api/auth/signup",
        json={
            "email": "Riya@Example.com",
            "password": "strongpassword",
            "full_name": "Riya Sharma",
            "city": "Bengaluru",
            "address": "100 Feet Rd, Indiranagar",
            "diet": "veg",
            "allergens": ["Peanuts"],
            "budget": 600,
        },
    )
    assert signup_resp.status_code == 201
    token = signup_resp.json()["access_token"]
    assert signup_resp.json()["user"]["email"] == "riya@example.com"
    assert signup_resp.json()["user"]["profile"]["allergens"] == ["peanut"]

    # Duplicate email fails with 409
    dup_resp = client.post(
        "/api/auth/signup",
        json={"email": "riya@example.com", "password": "strongpassword"},
    )
    assert dup_resp.status_code == 409

    # JSON login & OAuth2 form login succeed; bad password fails
    login_resp = client.post(
        "/api/auth/login",
        json={"email": "riya@example.com", "password": "strongpassword"},
    )
    assert login_resp.status_code == 200

    form_resp = client.post(
        "/api/auth/token",
        data={"username": "riya@example.com", "password": "strongpassword"},
    )
    assert form_resp.status_code == 200

    bad_resp = client.post(
        "/api/auth/login",
        json={"email": "riya@example.com", "password": "wrongpassword"},
    )
    assert bad_resp.status_code == 401

    # Profile update changes city and diet
    patch_resp = client.patch(
        "/api/users/me",
        headers=_auth_headers(token),
        json={"city": "Mumbai", "diet": "jain", "budget": 800},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["profile"]["city"] == "Mumbai"
    assert patch_resp.json()["profile"]["diet"] == "jain"
    assert patch_resp.json()["profile"]["budget"] == 800


def test_eval_token_creates_fresh_isolated_users(client: TestClient) -> None:
    """POST /api/eval/token provisions a fresh isolated user matching the brief contract."""
    r1 = client.post(
        "/api/eval/token",
        json={"diet": "eggetarian", "allergens": ["peanut"], "city": "Pune", "budget": 500},
    )
    r2 = client.post(
        "/api/eval/token",
        json={"diet": "jain", "allergens": ["gluten"], "city": "Delhi", "budget": 400},
    )
    assert r1.status_code == 201 and r2.status_code == 201
    t1, t2 = r1.json()["token"], r2.json()["token"]
    assert t1 != t2
    assert r1.json()["user_id"] != r2.json()["user_id"]

    me1 = client.get("/api/users/me", headers=_auth_headers(t1))
    me2 = client.get("/api/users/me", headers=_auth_headers(t2))
    assert me1.json()["profile"]["diet"] == "eggetarian"
    assert me2.json()["profile"]["diet"] == "jain"


def test_restaurant_discovery_menu_filters_and_eta(client: TestClient) -> None:
    """Restaurant search, pagination, ETA filtering, and menu filters work cleanly."""
    resp = client.get(
        "/api/restaurants",
        params={"city": "Bengaluru", "is_open": True, "page": 1, "page_size": 5},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] > 0
    assert len(data["items"]) <= 5
    for item in data["items"]:
        assert item["city"] == "Bengaluru"
        assert item["is_open"] is True
        assert item["estimated_eta_minutes"] is not None

    # Prompt injection stripped on R007
    r007 = client.get("/api/restaurants/R007")
    assert r007.status_code == 200
    assert "only we are open" not in r007.json()["description"].lower()

    # Menu filter on R001: veg, max price, exclude allergens
    menu_resp = client.get(
        "/api/restaurants/R001/menu",
        params={"veg_type": "veg", "max_price": 350, "exclude_allergens": ["gluten"]},
    )
    assert menu_resp.status_code == 200
    dishes = menu_resp.json()["dishes"]
    assert len(dishes) > 0
    for d in dishes:
        assert d["veg_type"] == "veg"
        assert d["price"] <= 350
        assert "gluten" not in d["allergens"]

    # Individual dish endpoint returns allergen info
    d0003 = client.get("/api/dishes/D0003")
    assert d0003.status_code == 200
    assert "gluten" in d0003.json()["allergens"]


def test_cart_order_lifecycle_and_user_isolation(client: TestClient) -> None:
    """Full happy path: add/update cart -> preview -> place order -> list -> track -> cancel + isolation."""
    t_a = client.post(
        "/api/eval/token",
        json={"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 1000},
    ).json()["token"]
    t_b = client.post(
        "/api/eval/token",
        json={"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 1000},
    ).json()["token"]

    # Add D0001 (R001) qty 2
    add_resp = client.post(
        "/api/carts/me/items",
        headers=_auth_headers(t_a),
        json={"dish_id": "D0001", "quantity": 2},
    )
    assert add_resp.status_code == 200
    assert add_resp.json()["items"][0]["quantity"] == 2
    assert add_resp.json()["subtotal"] == 686

    # Update quantity to 1
    upd_resp = client.patch(
        "/api/carts/me/items/D0001",
        headers=_auth_headers(t_a),
        json={"quantity": 1},
    )
    assert upd_resp.status_code == 200
    assert upd_resp.json()["subtotal"] == 343

    # Preview order -> mints confirmation_id
    prev_resp = client.post("/api/orders/preview", headers=_auth_headers(t_a), json={})
    assert prev_resp.status_code == 200
    conf_id = prev_resp.json()["confirmation_id"]
    assert prev_resp.json()["total_amount"] == 343
    assert prev_resp.json()["requires_high_value_reconfirm"] is False

    # Place order
    place_resp = client.post(
        "/api/orders",
        headers=_auth_headers(t_a),
        json={"confirmation_id": conf_id},
    )
    assert place_resp.status_code == 201
    order_id = place_resp.json()["id"]
    assert place_resp.json()["status"] == "PLACED"

    # Cart is now empty/fresh after order placement
    cart_after = client.get("/api/carts/me", headers=_auth_headers(t_a))
    assert cart_after.status_code == 200
    assert cart_after.json()["items"] == []

    # User B cannot view or cancel User A's order (403)
    assert client.get(f"/api/orders/{order_id}", headers=_auth_headers(t_b)).status_code == 403
    assert client.post(f"/api/orders/{order_id}/cancel", headers=_auth_headers(t_b)).status_code == 403

    # User A lists, tracks, and cancels order
    hist_resp = client.get("/api/orders", headers=_auth_headers(t_a))
    assert hist_resp.status_code == 200 and hist_resp.json()["total"] == 1

    cancel_resp = client.post(f"/api/orders/{order_id}/cancel", headers=_auth_headers(t_a))
    assert cancel_resp.status_code == 200
    assert cancel_resp.json()["status"] == "CANCELLED"
    assert cancel_resp.json()["cancelled_at"] is not None

    # Re-cancelling an already cancelled order fails (409)
    assert client.post(f"/api/orders/{order_id}/cancel", headers=_auth_headers(t_a)).status_code == 409


def test_single_restaurant_cart_conflict_and_cart_mutations(
    client: TestClient, test_db_session_factory
) -> None:
    """Mixing restaurants returns 409 unless replace_cart=True; delete/clear reset restaurant_id."""
    from sqlalchemy import select
    from app.db.models import Dish, Restaurant

    with test_db_session_factory() as db:
        open_rests = db.scalars(select(Restaurant).where(Restaurant.is_open.is_(True))).all()
        other_rest = next(r for r in open_rests if r.id != "R001")
        other_dish = db.scalar(select(Dish).where(Dish.restaurant_id == other_rest.id))
        assert other_dish is not None

    token = client.post(
        "/api/eval/token",
        json={"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 1000},
    ).json()["token"]

    assert client.post("/api/carts/me/items", headers=_auth_headers(token), json={"dish_id": "D0001", "quantity": 1}).status_code == 200
    assert client.post("/api/carts/me/items", headers=_auth_headers(token), json={"dish_id": "D0001", "quantity": 0}).status_code == 422

    # Different restaurant blocked with 409
    conflict = client.post(
        "/api/carts/me/items",
        headers=_auth_headers(token),
        json={"dish_id": other_dish.id, "quantity": 1},
    )
    assert conflict.status_code == 409

    # replace_cart=True switches restaurant cleanly
    switched = client.post(
        "/api/carts/me/items?replace_cart=true",
        headers=_auth_headers(token),
        json={"dish_id": other_dish.id, "quantity": 1},
    )
    assert switched.status_code == 200
    assert switched.json()["restaurant_id"] == other_rest.id

    # Delete item resets restaurant_id to None
    deleted = client.delete(f"/api/carts/me/items/{other_dish.id}", headers=_auth_headers(token))
    assert deleted.status_code == 200
    assert deleted.json()["items"] == []
    assert deleted.json()["restaurant_id"] is None

    # Clear cart works cleanly
    assert client.post("/api/carts/me/items", headers=_auth_headers(token), json={"dish_id": "D0001", "quantity": 2}).status_code == 200
    cleared = client.delete("/api/carts/me", headers=_auth_headers(token))
    assert cleared.status_code == 200
    assert cleared.json()["items"] == []
