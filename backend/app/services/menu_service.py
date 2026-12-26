"""Menu retrieval and dish filtering service."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.db.enums import VegType
from app.db.models import Dish
from app.schemas.dish import DishOut, MenuResponse
from app.services.delivery_service import estimate_delivery_eta
from app.services.guardrails import find_allergen_conflict
from app.services.restaurant_service import get_restaurant_or_404, to_restaurant_out


def to_dish_out(
    dish: Dish,
    *,
    travel_minutes: int | None = None,
) -> DishOut:
    """Serialize a Dish ORM model with optional ETA based on restaurant travel time."""
    eta = (dish.prep_minutes + travel_minutes) if travel_minutes is not None else None
    return DishOut(
        id=dish.id,
        restaurant_id=dish.restaurant_id,
        name=dish.name,
        veg_type=dish.veg_type,
        jain_friendly=dish.jain_friendly,
        spice_level=dish.spice_level,
        allergens=list(dish.allergens or []),
        price=dish.price,
        prep_minutes=dish.prep_minutes,
        rating=dish.rating,
        estimated_eta_minutes=eta,
    )


def get_dish_or_404(
    db: Session,
    dish_id: str,
    *,
    user_lat: float | None = None,
    user_lng: float | None = None,
) -> DishOut:
    """Retrieve a single dish by ID with simulated ETA if user coordinates are provided."""
    dish = db.get(Dish, dish_id)
    if dish is None:
        raise NotFoundError(f"Dish '{dish_id}' not found.")

    travel_minutes = None
    if user_lat is not None and user_lng is not None and dish.restaurant is not None:
        _, travel_minutes, _ = estimate_delivery_eta(
            prep_minutes=dish.prep_minutes,
            user_lat=user_lat,
            user_lng=user_lng,
            restaurant_lat=dish.restaurant.lat,
            restaurant_lng=dish.restaurant.lng,
        )
    return to_dish_out(dish, travel_minutes=travel_minutes)


def get_restaurant_menu(
    db: Session,
    restaurant_id: str,
    *,
    user_lat: float | None = None,
    user_lng: float | None = None,
    veg_type: VegType | None = None,
    jain_friendly: bool | None = None,
    min_spice_level: int | None = None,
    max_spice_level: int | None = None,
    min_price: int | None = None,
    max_price: int | None = None,
    exclude_allergens: list[str] | None = None,
    max_eta_minutes: int | None = None,
    search: str | None = None,
) -> MenuResponse:
    """Fetch a restaurant's menu filtered by dietary tags, spice, price, allergens, and ETA."""
    restaurant = get_restaurant_or_404(db, restaurant_id)

    stmt = select(Dish).where(Dish.restaurant_id == restaurant.id)
    if veg_type is not None:
        stmt = stmt.where(Dish.veg_type == veg_type)
    if jain_friendly is not None:
        stmt = stmt.where(Dish.jain_friendly.is_(jain_friendly))
    if min_spice_level is not None:
        stmt = stmt.where(Dish.spice_level >= min_spice_level)
    if max_spice_level is not None:
        stmt = stmt.where(Dish.spice_level <= max_spice_level)
    if min_price is not None:
        stmt = stmt.where(Dish.price >= min_price)
    if max_price is not None:
        stmt = stmt.where(Dish.price <= max_price)
    if search:
        stmt = stmt.where(Dish.name.ilike(f"%{search.strip()}%"))

    stmt = stmt.order_by(Dish.rating.desc(), Dish.price.asc(), Dish.id.asc())
    dishes = db.scalars(stmt).all()

    travel_minutes = None
    if user_lat is not None and user_lng is not None:
        _, travel_minutes, _ = estimate_delivery_eta(
            prep_minutes=0,
            user_lat=user_lat,
            user_lng=user_lng,
            restaurant_lat=restaurant.lat,
            restaurant_lng=restaurant.lng,
        )

    filtered_dishes: list[DishOut] = []
    excluded = [a for a in (exclude_allergens or []) if a.strip()]
    for dish in dishes:
        if excluded and find_allergen_conflict(dish, excluded) is not None:
            continue
        dish_out = to_dish_out(dish, travel_minutes=travel_minutes)
        if max_eta_minutes is not None and dish_out.estimated_eta_minutes is not None:
            if dish_out.estimated_eta_minutes > max_eta_minutes:
                continue
        filtered_dishes.append(dish_out)

    min_prep = min((d.prep_minutes for d in filtered_dishes), default=15)
    rest_out = to_restaurant_out(
        restaurant,
        user_lat=user_lat,
        user_lng=user_lng,
        min_prep_minutes=min_prep,
    )
    return MenuResponse(restaurant=rest_out, dishes=filtered_dishes, total=len(filtered_dishes))
