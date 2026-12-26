from pydantic import BaseModel, ConfigDict


class RestaurantOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    city: str
    cuisine: str
    description: str
    lat: float
    lng: float
    rating: float
    open_hours: str
    is_open: bool
    price_band: int
    distance_km: float | None = None
    estimated_travel_minutes: int | None = None
    estimated_eta_minutes: int | None = None


class RestaurantListResponse(BaseModel):
    items: list[RestaurantOut]
    total: int
    page: int
    page_size: int
