from enum import Enum


class DietType(str, Enum):
    """Supported user dietary preferences."""

    VEG = "veg"
    JAIN = "jain"
    EGGETARIAN = "eggetarian"
    NONVEG = "nonveg"


class VegType(str, Enum):
    """Dish dietary classification from the Twiggy catalogue."""

    VEG = "veg"
    EGG = "egg"
    NONVEG = "nonveg"


class CartStatus(str, Enum):
    """Lifecycle states of a shopping cart."""

    ACTIVE = "ACTIVE"
    CHECKED_OUT = "CHECKED_OUT"
    ABANDONED = "ABANDONED"


class OrderStatus(str, Enum):
    """Simulated order fulfillment lifecycle states."""

    PLACED = "PLACED"
    ACCEPTED = "ACCEPTED"
    PREPARING = "PREPARING"
    OUT_FOR_DELIVERY = "OUT_FOR_DELIVERY"
    DELIVERED = "DELIVERED"
    CANCELLED = "CANCELLED"
