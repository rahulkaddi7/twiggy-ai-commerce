"""Order preview, confirmation-id enforcement, placement, tracking, and cancellation."""

from __future__ import annotations

import hashlib
import json
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.config import settings
from app.core.exceptions import (
    ConflictError,
    ConfirmationRequiredError,
    ForbiddenError,
    GuardrailViolationError,
    NotFoundError,
    ValidationError,
)
from app.db.enums import CartStatus, OrderStatus
from app.db.models import Cart, Order, OrderConfirmation, OrderItem, User
from app.schemas.order import OrderItemOut, OrderListResponse, OrderOut, OrderPreviewOut
from app.services.cart_service import build_cart_out, get_or_create_active_cart
from app.services.guardrails import (
    HIGH_VALUE_THRESHOLD_INR,
    evaluate_budget_status,
    validate_dish_for_user,
)

ALLOWED_ORDER_TRANSITIONS: dict[OrderStatus, set[OrderStatus]] = {
    OrderStatus.PLACED: {OrderStatus.ACCEPTED, OrderStatus.CANCELLED},
    OrderStatus.ACCEPTED: {OrderStatus.PREPARING, OrderStatus.CANCELLED},
    OrderStatus.PREPARING: {OrderStatus.OUT_FOR_DELIVERY, OrderStatus.CANCELLED},
    OrderStatus.OUT_FOR_DELIVERY: {OrderStatus.DELIVERED},
    OrderStatus.DELIVERED: set(),
    OrderStatus.CANCELLED: set(),
}

SIMULATOR_NEXT_STATE: dict[OrderStatus, OrderStatus] = {
    OrderStatus.PLACED: OrderStatus.ACCEPTED,
    OrderStatus.ACCEPTED: OrderStatus.PREPARING,
    OrderStatus.PREPARING: OrderStatus.OUT_FOR_DELIVERY,
    OrderStatus.OUT_FOR_DELIVERY: OrderStatus.DELIVERED,
}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _compute_cart_snapshot(cart: Cart) -> tuple[dict, str]:
    items = sorted(
        (
            {
                "dish_id": item.dish_id,
                "dish_name": item.dish.name,
                "quantity": item.quantity,
                "unit_price": item.unit_price,
            }
            for item in cart.items
        ),
        key=lambda row: row["dish_id"],
    )
    snapshot = {"restaurant_id": cart.restaurant_id, "items": items}
    digest = hashlib.sha256(json.dumps(snapshot, sort_keys=True).encode("utf-8")).hexdigest()
    return snapshot, digest


def build_order_out(order: Order) -> OrderOut:
    """Serialize an Order ORM instance with its item snapshots."""
    return OrderOut(
        id=order.id,
        user_id=order.user_id,
        restaurant_id=order.restaurant_id,
        restaurant_name=order.restaurant.name if order.restaurant is not None else None,
        status=order.status,
        delivery_address=order.delivery_address,
        subtotal=order.subtotal,
        delivery_fee=order.delivery_fee,
        total_amount=order.total_amount,
        estimated_eta_minutes=order.estimated_eta_minutes,
        confirmation_id=order.confirmation_id,
        placed_at=order.placed_at,
        status_updated_at=order.status_updated_at,
        cancelled_at=order.cancelled_at,
        items=[
            OrderItemOut(
                id=item.id,
                dish_id=item.dish_id,
                dish_name=item.dish_name,
                quantity=item.quantity,
                unit_price=item.unit_price,
                line_total=item.quantity * item.unit_price,
            )
            for item in order.items
        ],
    )


def _validate_active_cart_for_checkout(user: User, cart: Cart) -> None:
    if not cart.items or cart.restaurant is None:
        raise ValidationError("Your cart is empty. Add at least one dish before ordering.")
    if user.profile is None:
        raise ValidationError("User profile is missing delivery and dietary settings.")
    for item in cart.items:
        validate_dish_for_user(item.dish, cart.restaurant, user.profile)


def preview_order(
    db: Session,
    user: User,
    *,
    delivery_address: str | None = None,
    high_value_confirmed: bool = False,
) -> OrderPreviewOut:
    """Validate cart and mint a server-side confirmation_id bound to user and cart state."""
    cart = get_or_create_active_cart(db, user)
    _validate_active_cart_for_checkout(user, cart)

    cart_out = build_cart_out(cart, user)
    snapshot, snapshot_hash = _compute_cart_snapshot(cart)
    requires_high_value = cart_out.total_amount > HIGH_VALUE_THRESHOLD_INR
    resolved_address = (
        delivery_address.strip()
        if delivery_address and delivery_address.strip()
        else (user.profile.address or f"City Center, {user.profile.city}")  # type: ignore[union-attr]
    )

    now = _utcnow()
    expires_at = now + timedelta(seconds=settings.CONFIRMATION_TTL_SECONDS)
    confirmation_id = f"conf_{secrets.token_urlsafe(16)}"

    confirmation = OrderConfirmation(
        id=confirmation_id,
        user_id=user.id,
        cart_snapshot=snapshot,
        cart_snapshot_hash=snapshot_hash,
        total_amount=cart_out.total_amount,
        requires_high_value_reconfirm=requires_high_value,
        high_value_confirmed=bool(high_value_confirmed) if requires_high_value else True,
        expires_at=expires_at,
    )
    db.add(confirmation)
    db.commit()

    within_budget, user_budget, budget_warning = evaluate_budget_status(
        cart_out.total_amount, user.profile
    )
    return OrderPreviewOut(
        confirmation_id=confirmation_id,
        expires_at=expires_at,
        restaurant_id=cart_out.restaurant_id or "",
        restaurant_name=cart_out.restaurant_name or "",
        delivery_address=resolved_address,
        items=cart_out.items,
        subtotal=cart_out.subtotal,
        delivery_fee=cart_out.delivery_fee,
        total_amount=cart_out.total_amount,
        estimated_eta_minutes=cart_out.estimated_eta_minutes or 25,
        requires_high_value_reconfirm=requires_high_value,
        high_value_confirmed=confirmation.high_value_confirmed,
        within_user_budget=within_budget,
        user_budget=user_budget,
        budget_warning=budget_warning,
    )


def place_order(
    db: Session,
    user: User,
    *,
    confirmation_id: str,
    delivery_address: str | None = None,
    high_value_confirmed: bool = False,
) -> OrderOut:
    """Create an order only after verifying an unexpired, unused, matching confirmation_id."""
    if not confirmation_id or not confirmation_id.strip():
        raise GuardrailViolationError(
            "A valid confirmation_id from preview_order is required before placing an order.",
            code="MISSING_CONFIRMATION_ID",
        )

    confirmation = db.get(OrderConfirmation, confirmation_id.strip())
    if confirmation is None or confirmation.user_id != user.id:
        raise GuardrailViolationError(
            "Invalid confirmation_id. Call preview_order to obtain a valid confirmation.",
            code="INVALID_CONFIRMATION_ID",
        )
    if confirmation.used_at is not None:
        raise GuardrailViolationError(
            "This confirmation_id has already been used.",
            code="CONFIRMATION_ALREADY_USED",
        )

    now = _utcnow()
    if _as_utc(confirmation.expires_at) < now:
        raise GuardrailViolationError(
            "This confirmation_id has expired. Please call preview_order again.",
            code="CONFIRMATION_EXPIRED",
        )

    cart = get_or_create_active_cart(db, user)
    _validate_active_cart_for_checkout(user, cart)

    _, current_hash = _compute_cart_snapshot(cart)
    if current_hash != confirmation.cart_snapshot_hash:
        raise ConfirmationRequiredError(
            "Cart contents changed after preview_order. Please preview the order again."
        )

    cart_out = build_cart_out(cart, user)
    if confirmation.requires_high_value_reconfirm and not (
        confirmation.high_value_confirmed or high_value_confirmed
    ):
        raise ConfirmationRequiredError(
            f"Order total (INR {cart_out.total_amount}) exceeds INR {HIGH_VALUE_THRESHOLD_INR}. "
            "Explicitly confirm the high-value order before placing it."
        )

    resolved_address = (
        delivery_address.strip()
        if delivery_address and delivery_address.strip()
        else (user.profile.address or f"City Center, {user.profile.city}")  # type: ignore[union-attr]
    )

    order = Order(
        user_id=user.id,
        restaurant_id=cart.restaurant_id or "",
        status=OrderStatus.PLACED,
        delivery_address=resolved_address,
        subtotal=cart_out.subtotal,
        delivery_fee=cart_out.delivery_fee,
        total_amount=cart_out.total_amount,
        estimated_eta_minutes=cart_out.estimated_eta_minutes or 25,
        confirmation_id=confirmation.id,
        placed_at=now,
        status_updated_at=now,
    )
    db.add(order)
    db.flush()

    for item in cart.items:
        db.add(
            OrderItem(
                order_id=order.id,
                dish_id=item.dish_id,
                dish_name=item.dish.name,
                quantity=item.quantity,
                unit_price=item.unit_price,
            )
        )

    confirmation.used_at = now
    if high_value_confirmed:
        confirmation.high_value_confirmed = True
    cart.status = CartStatus.CHECKED_OUT
    db.commit()

    return get_order(db, user, order.id)


def _load_order_or_404(db: Session, order_id: str) -> Order:
    order = db.scalar(
        select(Order)
        .options(joinedload(Order.restaurant), joinedload(Order.items))
        .where(Order.id == order_id)
    )
    if order is None:
        raise NotFoundError(f"Order '{order_id}' not found.")
    return order


def get_order(db: Session, user: User, order_id: str) -> OrderOut:
    """Retrieve a single order owned by the authenticated user."""
    order = _load_order_or_404(db, order_id)
    if order.user_id != user.id:
        raise ForbiddenError("You do not have access to this order.")
    return build_order_out(order)


def list_orders(db: Session, user: User) -> OrderListResponse:
    """List order history for the authenticated user, newest first."""
    orders = (
        db.scalars(
            select(Order)
            .options(joinedload(Order.restaurant), joinedload(Order.items))
            .where(Order.user_id == user.id)
            .order_by(Order.placed_at.desc())
        )
        .unique()
        .all()
    )
    items = [build_order_out(order) for order in orders]
    return OrderListResponse(items=items, total=len(items))


def transition_order_status(
    db: Session,
    order: Order,
    next_status: OrderStatus,
    *,
    now: datetime | None = None,
) -> Order:
    """Apply a validated lifecycle transition and persist status timestamps."""
    allowed = ALLOWED_ORDER_TRANSITIONS.get(order.status, set())
    if next_status not in allowed:
        raise ConflictError(
            f"Invalid order transition from {order.status.value} to {next_status.value}."
        )

    ts = now or _utcnow()
    order.status = next_status
    order.status_updated_at = ts
    if next_status == OrderStatus.CANCELLED:
        order.cancelled_at = ts
    return order


def cancel_order(db: Session, user: User, order_id: str) -> OrderOut:
    """Cancel an eligible order owned by the authenticated user."""
    order = _load_order_or_404(db, order_id)
    if order.user_id != user.id:
        raise ForbiddenError("You do not have access to this order.")

    transition_order_status(db, order, OrderStatus.CANCELLED)
    db.commit()
    return get_order(db, user, order.id)
