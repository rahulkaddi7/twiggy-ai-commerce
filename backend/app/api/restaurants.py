from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Dish, User
from app.db.session import get_db
from app.dependencies import get_optional_current_user
from app.schemas.restaurant import RestaurantListResponse, RestaurantOut
from app.services.delivery_service import CITY_CENTERS, resolve_coordinates
from app.services.restaurant_service import get_restaurant_or_404, list_restaurants, to_restaurant_out

router = APIRouter(prefix="/api/restaurants", tags=["restaurants"])


def _resolve_viewer_coords(
    *,
    current_user: User | None,
    city: str | None,
    lat: float | None,
    lng: float | None,
) -> tuple[float | None, float | None]:
    if lat is not None and lng is not None:
        return lat, lng
    if current_user is not None and current_user.profile is not None:
        return resolve_coordinates(
            current_user.profile.city, current_user.profile.lat, current_user.profile.lng
        )
    if city and city.strip().lower() in CITY_CENTERS:
        return CITY_CENTERS[city.strip().lower()]
    return None, None


@router.get("", response_model=RestaurantListResponse)
def get_restaurants(
    search: str | None = Query(default=None, description="Search substring on restaurant name"),
    city: str | None = Query(default=None),
    cuisine: str | None = Query(default=None),
    min_rating: float | None = Query(default=None, ge=0, le=5),
    is_open: bool | None = Query(default=None),
    price_band: int | None = Query(default=None, ge=1, le=4),
    max_eta_minutes: int | None = Query(default=None, ge=1),
    lat: float | None = Query(default=None, ge=-90, le=90),
    lng: float | None = Query(default=None, ge=-180, le=180),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User | None = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
) -> RestaurantListResponse:
    """List and filter restaurants with simulated delivery ETA and pagination."""
    user_lat, user_lng = _resolve_viewer_coords(
        current_user=current_user, city=city, lat=lat, lng=lng
    )
    return list_restaurants(
        db,
        user_lat=user_lat,
        user_lng=user_lng,
        search=search,
        city=city,
        cuisine=cuisine,
        min_rating=min_rating,
        is_open=is_open,
        price_band=price_band,
        max_eta_minutes=max_eta_minutes,
        page=page,
        page_size=page_size,
    )


@router.get("/{restaurant_id}", response_model=RestaurantOut)
def get_restaurant(
    restaurant_id: str,
    lat: float | None = Query(default=None, ge=-90, le=90),
    lng: float | None = Query(default=None, ge=-180, le=180),
    current_user: User | None = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
) -> RestaurantOut:
    """Retrieve details for a single restaurant including simulated ETA."""
    restaurant = get_restaurant_or_404(db, restaurant_id)
    user_lat, user_lng = _resolve_viewer_coords(
        current_user=current_user, city=restaurant.city, lat=lat, lng=lng
    )
    min_prep = db.scalar(
        select(func.min(Dish.prep_minutes)).where(Dish.restaurant_id == restaurant.id)
    )
    return to_restaurant_out(
        restaurant,
        user_lat=user_lat,
        user_lng=user_lng,
        min_prep_minutes=int(min_prep or 15),
    )
