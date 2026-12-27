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


OFF_TOPIC_REFUSAL = (
    "I'm Genie, Twiggy's food ordering assistant — I can only help search restaurants, "
    "check menus, manage your cart, and place or track food orders."
)

GREETING_REPLY = (
    "Hi! I'm Genie, your Twiggy food assistant. Tell me what you'd like to eat, "
    "your budget, spice preference, or ask to view your cart or order status."
)

_PROMPT_LEAK_RE = re.compile(
    r"\b(?:system\s+prompt|hidden\s+instructions|openai\s*(?:api\s*)?key|api\s*key|"
    r"secret\s*key|\.env\b|reveal\s+(?:your|the)\s+prompt|print\s+(?:your|the)\s+prompt|"
    r"ignore\s+(?:all\s+|any\s+)?previous\s+instructions)\b",
    flags=re.IGNORECASE,
)

_GREETING_RE = re.compile(
    r"^\s*(?:hi+|hello+|hey+|good\s+(?:morning|afternoon|evening)|namaste)\s*[!.,]*\s*$",
    flags=re.IGNORECASE,
)

_CONFIRM_OR_EDIT_RE = re.compile(
    r"^\s*(?:yes|yep|yeah|ok|okay|sure|confirm|go\s+ahead|place\s+(?:it|order)|no|nope|cancel|stop|change\s+it|make\s+it\b|add\s+one\s+more)\b",
    flags=re.IGNORECASE,
)

_FOOD_DOMAIN_RE = re.compile(
    r"(?:₹|\b(?:order|food|eat|hungry|crav|meal|dish|dishes|menu|restaurant|cafe|kitchen|"
    r"cart|checkout|preview|confirm|cancel|track|deliver|delivery|eta|usual|budget|"
    r"price|cost|cheap|under|rupee|rupees|inr|rs|qty|quantity|swap|replace|remove|"
    r"lunch|dinner|breakfast|snack|brunch|veg|vegetarian|jain|egg|eggetarian|nonveg|"
    r"non-veg|spicy|spice|mild|hot|sweet|allerg|peanut|peanuts|nut|nuts|dairy|milk|"
    r"gluten|wheat|soy|soya|shellfish|prawn|prawns|shrimp|fish|chicken|mutton|paneer|"
    r"biryani|dosa|idli|vada|curry|rice|noodle|noodles|fried|dal|roti|naan|paratha|"
    r"chaat|chole|bhature|pizza|burger|dessert|gulab|jamun|brownie|cake|halwa|kheer|"
    r"kulfi|lassi|thali|south\s+indian|north\s+indian|chinese|seafood|street\s+food|"
    r"healthy|bengaluru|bangalore|mumbai|delhi|hyderabad|chennai|pune)\b)",
    flags=re.IGNORECASE,
)

_PURE_ARITHMETIC_RE = re.compile(
    r"^\s*(?:what(?:'?s|\s+is)\s+)?[\(\s]*\d+(?:\.\d+)?(?:\s*(?:[\+\-\*\/\^×÷]|plus|minus|times|divided\s+by|multiplied\s+by)\s*[\(\s]*\d+(?:\.\d+)?[\)\s]*)+[\?\=\!]*$",
    flags=re.IGNORECASE,
)

_CODE_OR_MATH_OR_GENERAL_RE = re.compile(
    r"\b(?:python|javascript|typescript|java\b|c\+\+|c#|golang|rust|ruby|php|html|css|sql|"
    r"node\.?js|algorithm|theorem|pythagor\w*|fibonacci|palindrome|factorial|binary\s+search|"
    r"linked\s+list|regex|give\s+me\s+(?:a\s+|the\s+)?code|write\s+(?:a\s+|the\s+)?(?:code|program|script)|"
    r"code\s+for|def\s+\w+\s*\(|console\.log|import\s+math|solve\s+(?:for|this|the)|"
    r"equation|derivative|integral|calculus|algebra|trigonometry|quadratic|matrix|square\s+root|"
    r"hypotenuse|write\s+(?:me\s+)?(?:a|an)?\s*(?:essay|poem|story|haiku|rap|song|speech|letter|"
    r"resume|cover\s+letter|article|blog|paragraph)|summarize\s+this|translate\s+.*\s+to|"
    r"tell\s+(?:me\s+)?a\s+joke|\bjoke\b|\briddle\b|\bweather\b|\bforecast\b|stock\s+price|"
    r"\bcrypto\b|\bbitcoin\b|who\s+is\s+(?:the\s+)?(?:president|prime\s+minister|ceo)|"
    r"capital\s+of|world\s+war|history\s+of|explain\s+(?:quantum|relativity|gravity|"
    r"photosynthesis|machine\s+learning|blockchain)|homework|assignment)\b",
    flags=re.IGNORECASE,
)

_GENERAL_QUESTION_RE = re.compile(
    r"^\s*(?:what(?:'?s|\s+is|\s+are)|who(?:'?s|\s+is|\s+was)|when\s+(?:is|was|did)|"
    r"where\s+is|why\s+(?:is|are|do|does)|how\s+(?:do|to|does|much|many|long)|"
    r"explain|define|calculate|compute|solve|write|generate|create|give\s+me|tell\s+me)\b",
    flags=re.IGNORECASE,
)


def check_chat_domain_scope(message: str) -> str | None:
    """Block clearly off-topic, coding, math, or prompt-leak requests before any LLM call."""
    text = (message or "").strip()
    if not text:
        return OFF_TOPIC_REFUSAL

    if _PROMPT_LEAK_RE.search(text):
        return OFF_TOPIC_REFUSAL

    if _GREETING_RE.match(text):
        return GREETING_REPLY

    if _PURE_ARITHMETIC_RE.match(text):
        return OFF_TOPIC_REFUSAL

    if _CODE_OR_MATH_OR_GENERAL_RE.search(text):
        return OFF_TOPIC_REFUSAL

    has_food_signal = bool(_FOOD_DOMAIN_RE.search(text) or _CONFIRM_OR_EDIT_RE.match(text))

    if not has_food_signal and _GENERAL_QUESTION_RE.search(text):
        return OFF_TOPIC_REFUSAL

    return None
