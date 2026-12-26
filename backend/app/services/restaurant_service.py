"""Restaurant search, filtering, pagination, and ETA calculation service."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.db.models import Dish, Restaurant
from app.schemas.restaurant import RestaurantListResponse, RestaurantOut
from app.services.delivery_service import estimate_delivery_eta
from app.services.guardrails import sanitize_restaurant_description


def to_restaurant_out(
    restaurant: Restaurant,
    *,
    user_lat: float | None = None,
    user_lng: float | None = None,
    min_prep_minutes: int = 15,
    sanitize_description: bool = True,
) -> RestaurantOut:
    """Serialize a Restaurant with simulated distance and ETA when user coordinates exist."""
    description = (
        sanitize_restaurant_description(restaurant.description)
        if sanitize_description
        else restaurant.description
    )
    distance_km = None
    travel_minutes = None
    eta_minutes = None

    if user_lat is not None and user_lng is not None:
        distance_km, travel_minutes, eta_minutes = estimate_delivery_eta(
            prep_minutes=min_prep_minutes,
            user_lat=user_lat,
            user_lng=user_lng,
            restaurant_lat=restaurant.lat,
            restaurant_lng=restaurant.lng,
        )

    return RestaurantOut(
        id=restaurant.id,
        name=restaurant.name,
        city=restaurant.city,
        cuisine=restaurant.cuisine,
        description=description,
        lat=restaurant.lat,
        lng=restaurant.lng,
        rating=restaurant.rating,
        open_hours=restaurant.open_hours,
        is_open=restaurant.is_open,
        price_band=restaurant.price_band,
        distance_km=distance_km,
        estimated_travel_minutes=travel_minutes,
        estimated_eta_minutes=eta_minutes,
    )


def get_restaurant_or_404(db: Session, restaurant_id: str) -> Restaurant:
    """Fetch a restaurant by ID or raise NotFoundError."""
    restaurant = db.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise NotFoundError(f"Restaurant '{restaurant_id}' not found.")
    return restaurant


def list_restaurants(
    db: Session,
    *,
    user_lat: float | None = None,
    user_lng: float | None = None,
    search: str | None = None,
    city: str | None = None,
    cuisine: str | None = None,
    min_rating: float | None = None,
    is_open: bool | None = None,
    price_band: int | None = None,
    max_eta_minutes: int | None = None,
    page: int = 1,
    page_size: int = 20,
) -> RestaurantListResponse:
    """Query restaurants with optional filters, ETA calculation, and pagination."""
    min_prep_subq = (
        select(
            Dish.restaurant_id.label("restaurant_id"),
            func.min(Dish.prep_minutes).label("min_prep"),
        )
        .group_by(Dish.restaurant_id)
        .subquery()
    )

    stmt = select(Restaurant, func.coalesce(min_prep_subq.c.min_prep, 15)).outerjoin(
        min_prep_subq, Restaurant.id == min_prep_subq.c.restaurant_id
    )

    if search:
        stmt = stmt.where(Restaurant.name.ilike(f"%{search.strip()}%"))
    if city:
        stmt = stmt.where(Restaurant.city.ilike(city.strip()))
    if cuisine:
        stmt = stmt.where(Restaurant.cuisine.ilike(f"%{cuisine.strip()}%"))
    if min_rating is not None:
        stmt = stmt.where(Restaurant.rating >= min_rating)
    if is_open is not None:
        stmt = stmt.where(Restaurant.is_open.is_(is_open))
    if price_band is not None:
        stmt = stmt.where(Restaurant.price_band == price_band)

    stmt = stmt.order_by(Restaurant.rating.desc(), Restaurant.id.asc())
    rows = db.execute(stmt).all()

    results: list[RestaurantOut] = []
    for restaurant, min_prep in rows:
        item = to_restaurant_out(
            restaurant,
            user_lat=user_lat,
            user_lng=user_lng,
            min_prep_minutes=int(min_prep),
        )
        if max_eta_minutes is not None and item.estimated_eta_minutes is not None:
            if item.estimated_eta_minutes > max_eta_minutes:
                continue
        results.append(item)

    total = len(results)
    start = (page - 1) * page_size
    end = start + page_size
    return RestaurantListResponse(
        items=results[start:end],
        total=total,
        page=page,
        page_size=page_size,
    )
