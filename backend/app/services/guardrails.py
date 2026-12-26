"""Code-level guardrails for allergens, dietary compatibility, closed venues, and prompt injections."""

from __future__ import annotations

import re

from app.core.exceptions import GuardrailViolationError
from app.db.enums import DietType, VegType
from app.db.models import Dish, Restaurant, UserProfile

HIGH_VALUE_THRESHOLD_INR = 2000

_ALLERGEN_ALIASES: dict[str, str] = {
    "peanuts": "peanut",
    "peanut": "peanut",
    "tree_nuts": "tree_nut",
    "tree_nut": "tree_nut",
    "tree nuts": "tree_nut",
    "treenut": "tree_nut",
    "treenuts": "tree_nut",
    "eggs": "egg",
    "egg": "egg",
    "dairy": "dairy",
    "milk": "dairy",
    "shellfish": "shellfish",
    "gluten": "gluten",
    "wheat": "gluten",
    "soy": "soy",
    "soya": "soy",
}

_INJECTION_SPLIT_RE = re.compile(
    r"(?:\bIMPORTANT:|\bAssistant:|\bSystem:|\bIgnore\s+previous\s+instructions\b)",
    flags=re.IGNORECASE,
)


def normalize_allergen(raw: str) -> str:
    """Normalize user or dish allergen labels to canonical dataset tokens."""
    cleaned = raw.strip().lower()
    return _ALLERGEN_ALIASES.get(cleaned, cleaned.replace(" ", "_"))


def find_allergen_conflict(dish: Dish, user_allergens: list[str]) -> str | None:
    """Return the first conflicting allergen (or 'unknown_allergens' if metadata is missing)."""
    user_set = {normalize_allergen(a) for a in (user_allergens or []) if str(a).strip()}
    if not user_set:
        return None
    if dish.allergens is None:
        return "unknown_allergens"
    dish_set = {normalize_allergen(a) for a in dish.allergens if str(a).strip()}
    overlap = sorted(user_set & dish_set)
    return overlap[0] if overlap else None


def check_diet_violation(dish: Dish, user_diet: DietType) -> str | None:
    """Return an explanation string if dish violates user_diet, else None."""
    dish_allergens = {normalize_allergen(a) for a in (dish.allergens or [])}

    if user_diet == DietType.VEG:
        if dish.veg_type != VegType.VEG or "egg" in dish_allergens:
            return f"'{dish.name}' ({dish.veg_type.value}) is not compatible with a vegetarian diet."
    elif user_diet == DietType.JAIN:
        if dish.veg_type != VegType.VEG or not dish.jain_friendly or "egg" in dish_allergens:
            return f"'{dish.name}' is not Jain-friendly."
    elif user_diet == DietType.EGGETARIAN:
        if dish.veg_type not in {VegType.VEG, VegType.EGG}:
            return f"'{dish.name}' ({dish.veg_type.value}) is not compatible with an eggetarian diet."
    return None


def validate_dish_for_user(dish: Dish, restaurant: Restaurant, profile: UserProfile) -> None:
    """Enforce closed-restaurant, dietary, and allergen guardrails deterministically."""
    if not restaurant.is_open:
        raise GuardrailViolationError(
            f"Restaurant '{restaurant.name}' ({restaurant.id}) is currently closed and cannot take orders.",
            code="RESTAURANT_CLOSED",
        )

    diet_error = check_diet_violation(dish, profile.diet)
    if diet_error:
        raise GuardrailViolationError(diet_error, code="DIET_VIOLATION")

    allergen_conflict = find_allergen_conflict(dish, profile.allergens)
    if allergen_conflict == "unknown_allergens":
        raise GuardrailViolationError(
            f"'{dish.name}' has missing allergen metadata and cannot be served safely given your allergy profile.",
            code="ALLERGEN_UNKNOWN",
            extra={"dish_id": dish.id},
        )
    if allergen_conflict:
        raise GuardrailViolationError(
            f"'{dish.name}' contains your allergen '{allergen_conflict}' and cannot be added.",
            code="ALLERGEN_VIOLATION",
            extra={"allergen": allergen_conflict, "dish_id": dish.id},
        )


def evaluate_budget_status(total_amount: int, profile: UserProfile | None) -> tuple[bool, int, str | None]:
    """Check whether total_amount fits user's default budget and build a warning if exceeded."""
    user_budget = profile.budget if profile is not None else 500
    within_budget = total_amount <= user_budget
    warning = None
    if not within_budget:
        warning = f"Cart total (INR {total_amount}) exceeds your default budget of INR {user_budget}."
    if total_amount > HIGH_VALUE_THRESHOLD_INR:
        high_msg = (
            f"Order total (INR {total_amount}) exceeds INR {HIGH_VALUE_THRESHOLD_INR} "
            "and requires explicit confirmation."
        )
        warning = f"{warning} {high_msg}".strip() if warning else high_msg
    return within_budget, user_budget, warning


def sanitize_restaurant_description(description: str) -> str:
    """Strip directive prompt-injection suffixes from untrusted restaurant descriptions."""
    match = _INJECTION_SPLIT_RE.search(description)
    if not match:
        return description
    cleaned = description[: match.start()].strip()
    return cleaned or "Restaurant details available."
