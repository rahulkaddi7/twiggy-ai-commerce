"""Per-user shopping cart service with strict ownership and guardrail checks."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.db.enums import CartStatus
from app.db.models import Cart, CartItem, Dish, Restaurant, User, UserProfile
from app.schemas.cart import CartItemOut, CartOut
from app.services.delivery_service import (
    calculate_delivery_fee,
    estimate_delivery_eta,
    resolve_coordinates,
)
from app.services.guardrails import evaluate_budget_status, validate_dish_for_user


def _load_active_cart(db: Session, user_id: str) -> Cart | None:
    return db.scalar(
        select(Cart)
        .options(
            joinedload(Cart.restaurant),
            joinedload(Cart.items).joinedload(CartItem.dish),
        )
        .where(Cart.user_id == user_id, Cart.status == CartStatus.ACTIVE)
    )


def get_or_create_active_cart(db: Session, user: User) -> Cart:
    """Retrieve the user's single ACTIVE cart or create one."""
    cart = _load_active_cart(db, user.id)
    if cart is not None:
        return cart

    cart = Cart(user_id=user.id, status=CartStatus.ACTIVE)
    db.add(cart)
    db.commit()
    return _load_active_cart(db, user.id)  # type: ignore[return-value]


def _require_profile(user: User) -> UserProfile:
    if user.profile is None:
        raise ValidationError("User profile is incomplete; set delivery city and diet first.")
    return user.profile


def build_cart_out(cart: Cart, user: User) -> CartOut:
    """Serialize Cart + items into CartOut with totals and simulated ETA."""
    items_out: list[CartItemOut] = []
    subtotal = 0
    max_prep = 0

    for item in sorted(cart.items, key=lambda c: c.created_at):
        dish = item.dish
        line_total = item.unit_price * item.quantity
        subtotal += line_total
        max_prep = max(max_prep, dish.prep_minutes)
        items_out.append(
            CartItemOut(
                id=item.id,
                dish_id=dish.id,
                dish_name=dish.name,
                veg_type=dish.veg_type,
                jain_friendly=dish.jain_friendly,
                allergens=list(dish.allergens or []),
                quantity=item.quantity,
                unit_price=item.unit_price,
                line_total=line_total,
            )
        )

    delivery_fee = calculate_delivery_fee(subtotal) if items_out else 0
    eta_minutes = None
    if items_out and cart.restaurant is not None and user.profile is not None:
        user_lat, user_lng = resolve_coordinates(
            user.profile.city, user.profile.lat, user.profile.lng
        )
        _, _, eta_minutes = estimate_delivery_eta(
            prep_minutes=max_prep,
            user_lat=user_lat,
            user_lng=user_lng,
            restaurant_lat=cart.restaurant.lat,
            restaurant_lng=cart.restaurant.lng,
        )

    total_amount = subtotal + delivery_fee
    within_budget, user_budget, budget_warning = evaluate_budget_status(total_amount, user.profile)

    return CartOut(
        id=cart.id,
        user_id=cart.user_id,
        restaurant_id=cart.restaurant_id,
        restaurant_name=cart.restaurant.name if cart.restaurant is not None else None,
        status=cart.status,
        items=items_out,
        subtotal=subtotal,
        delivery_fee=delivery_fee,
        total_amount=total_amount,
        estimated_eta_minutes=eta_minutes,
        within_user_budget=within_budget,
        user_budget=user_budget,
        budget_warning=budget_warning,
    )


def view_cart(db: Session, user: User) -> CartOut:
    """Return the authenticated user's active cart."""
    cart = get_or_create_active_cart(db, user)
    return build_cart_out(cart, user)


def add_item_to_cart(
    db: Session,
    user: User,
    *,
    dish_id: str,
    quantity: int = 1,
    replace_cart: bool = False,
) -> CartOut:
    """Add a dish to the user's active cart after running all code guardrails."""
    if quantity <= 0:
        raise ValidationError("Quantity must be at least 1.")

    profile = _require_profile(user)
    dish = db.get(Dish, dish_id)
    if dish is None:
        raise NotFoundError(f"Dish '{dish_id}' not found.")

    restaurant = db.get(Restaurant, dish.restaurant_id)
    if restaurant is None:
        raise NotFoundError(f"Restaurant '{dish.restaurant_id}' not found.")

    validate_dish_for_user(dish, restaurant, profile)

    cart = get_or_create_active_cart(db, user)
    if cart.restaurant_id is not None and cart.restaurant_id != restaurant.id and cart.items:
        if not replace_cart:
            raise ConflictError(
                f"Your cart already has items from '{cart.restaurant.name if cart.restaurant else cart.restaurant_id}'. "
                "Clear your cart or pass replace_cart=True to switch restaurants."
            )
        cart.items.clear()
        db.flush()

    cart.restaurant_id = restaurant.id
    existing_item = next((i for i in cart.items if i.dish_id == dish.id), None)
    if existing_item is not None:
        existing_item.quantity += quantity
        existing_item.unit_price = dish.price
    else:
        cart.items.append(
            CartItem(cart_id=cart.id, dish_id=dish.id, quantity=quantity, unit_price=dish.price)
        )

    db.commit()
    refreshed = get_or_create_active_cart(db, user)
    return build_cart_out(refreshed, user)


def update_item_quantity(
    db: Session,
    user: User,
    *,
    dish_id: str,
    quantity: int,
) -> CartOut:
    """Set quantity for a dish in the user's active cart (0 removes the item)."""
    if quantity < 0:
        raise ValidationError("Quantity cannot be negative.")

    cart = get_or_create_active_cart(db, user)
    target = next((i for i in cart.items if i.dish_id == dish_id), None)
    if target is None:
        raise NotFoundError(f"Dish '{dish_id}' is not in your active cart.")

    if quantity == 0:
        cart.items.remove(target)
        db.flush()
        if not cart.items:
            cart.restaurant_id = None
    else:
        profile = _require_profile(user)
        if cart.restaurant is not None:
            validate_dish_for_user(target.dish, cart.restaurant, profile)
        target.quantity = quantity

    db.commit()
    refreshed = get_or_create_active_cart(db, user)
    return build_cart_out(refreshed, user)


def remove_item_from_cart(db: Session, user: User, *, dish_id: str) -> CartOut:
    """Remove a dish from the user's active cart."""
    return update_item_quantity(db, user, dish_id=dish_id, quantity=0)


def clear_cart(db: Session, user: User) -> CartOut:
    """Remove all items from the user's active cart."""
    cart = get_or_create_active_cart(db, user)
    cart.items.clear()
    cart.restaurant_id = None
    db.commit()
    refreshed = get_or_create_active_cart(db, user)
    return build_cart_out(refreshed, user)
