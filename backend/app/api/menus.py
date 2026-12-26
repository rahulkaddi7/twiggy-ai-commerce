from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.enums import VegType
from app.db.models import User
from app.db.session import get_db
from app.dependencies import get_optional_current_user
from app.schemas.dish import DishOut, MenuResponse
from app.services.delivery_service import CITY_CENTERS, resolve_coordinates
from app.services.menu_service import get_dish_or_404, get_restaurant_menu
from app.services.restaurant_service import get_restaurant_or_404

router = APIRouter(prefix="/api", tags=["menus"])


def _resolve_coords(
    current_user: User | None,
    fallback_city: str,
    lat: float | None,
    lng: float | None,
) -> tuple[float | None, float | None]:
    if lat is not None and lng is not None:
        return lat, lng
    if current_user is not None and current_user.profile is not None:
        return resolve_coordinates(
            current_user.profile.city, current_user.profile.lat, current_user.profile.lng
        )
    return CITY_CENTERS.get(fallback_city.strip().lower(), (None, None))


@router.get("/restaurants/{restaurant_id}/menu", response_model=MenuResponse)
def fetch_restaurant_menu(
    restaurant_id: str,
    veg_type: VegType | None = Query(default=None),
    jain_friendly: bool | None = Query(default=None),
    min_spice_level: int | None = Query(default=None, ge=0, le=5),
    max_spice_level: int | None = Query(default=None, ge=0, le=5),
    min_price: int | None = Query(default=None, ge=0),
    max_price: int | None = Query(default=None, ge=0),
    exclude_allergens: list[str] | None = Query(default=None),
    max_eta_minutes: int | None = Query(default=None, ge=1),
    search: str | None = Query(default=None),
    lat: float | None = Query(default=None, ge=-90, le=90),
    lng: float | None = Query(default=None, ge=-180, le=180),
    current_user: User | None = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
) -> MenuResponse:
    """Retrieve and filter dishes for a restaurant."""
    restaurant = get_restaurant_or_404(db, restaurant_id)
    user_lat, user_lng = _resolve_coords(current_user, restaurant.city, lat, lng)
    return get_restaurant_menu(
        db,
        restaurant_id,
        user_lat=user_lat,
        user_lng=user_lng,
        veg_type=veg_type,
        jain_friendly=jain_friendly,
        min_spice_level=min_spice_level,
        max_spice_level=max_spice_level,
        min_price=min_price,
        max_price=max_price,
        exclude_allergens=exclude_allergens,
        max_eta_minutes=max_eta_minutes,
        search=search,
    )


@router.get("/dishes/{dish_id}", response_model=DishOut)
def fetch_dish(
    dish_id: str,
    lat: float | None = Query(default=None, ge=-90, le=90),
    lng: float | None = Query(default=None, ge=-180, le=180),
    current_user: User | None = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
) -> DishOut:
    """Retrieve details and allergen metadata for a single dish."""
    user_lat = lat
    user_lng = lng
    if (user_lat is None or user_lng is None) and current_user is not None and current_user.profile is not None:
        user_lat, user_lng = resolve_coordinates(
            current_user.profile.city, current_user.profile.lat, current_user.profile.lng
        )
    return get_dish_or_404(db, dish_id, user_lat=user_lat, user_lng=user_lng)
