"""Distance calculation and simulated delivery ETA estimation.

Note: Straight-line Haversine distance multiplied by an urban route factor
is a simplified simulation and does not represent actual road routing.
"""

from __future__ import annotations

import math

URBAN_ROUTE_MULTIPLIER = 1.2
AVG_DELIVERY_SPEED_KMPH = 30.0
MIN_TRAVEL_MINUTES = 4

CITY_CENTERS: dict[str, tuple[float, float]] = {
    "bengaluru": (12.96801, 77.58710),
    "bangalore": (12.96801, 77.58710),
    "mumbai": (19.05897, 72.87822),
    "delhi": (28.62248, 77.21457),
    "hyderabad": (17.38923, 78.48036),
    "pune": (18.51159, 73.87447),
    "chennai": (13.06893, 80.27467),
}


def resolve_coordinates(city: str, lat: float | None, lng: float | None) -> tuple[float, float]:
    """Return explicit coordinates if provided, else the city's dataset centroid."""
    if lat is not None and lng is not None:
        return float(lat), float(lng)
    return CITY_CENTERS.get(city.strip().lower(), CITY_CENTERS["bengaluru"])


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Calculate straight-line great-circle distance in kilometers."""
    radius_km = 6371.0
    d_lat = math.radians(lat2 - lat1)
    d_lng = math.radians(lng2 - lng1)
    a = (
        math.sin(d_lat / 2) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(d_lng / 2) ** 2
    )
    return radius_km * 2 * math.asin(math.sqrt(a))


def estimate_travel_minutes(distance_km: float) -> int:
    """Convert straight-line distance into simulated urban travel minutes."""
    effective_km = max(0.0, distance_km) * URBAN_ROUTE_MULTIPLIER
    minutes = round((effective_km / AVG_DELIVERY_SPEED_KMPH) * 60.0)
    return max(MIN_TRAVEL_MINUTES, minutes)


def estimate_delivery_eta(
    *,
    prep_minutes: int,
    user_lat: float,
    user_lng: float,
    restaurant_lat: float,
    restaurant_lng: float,
) -> tuple[float, int, int]:
    """Return (distance_km, travel_minutes, total_eta_minutes)."""
    distance_km = round(haversine_km(user_lat, user_lng, restaurant_lat, restaurant_lng), 2)
    travel_minutes = estimate_travel_minutes(distance_km)
    return distance_km, travel_minutes, prep_minutes + travel_minutes


def calculate_delivery_fee(subtotal: int) -> int:
    """Return simulated delivery fee in rupees (free delivery to keep totals transparent)."""
    _ = subtotal
    return 0
