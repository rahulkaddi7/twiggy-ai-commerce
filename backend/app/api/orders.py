import asyncio
import json

import anyio
from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session
from sse_starlette.sse import EventSourceResponse

from app.db import session as db_session
from app.db.enums import OrderStatus
from app.db.models import User
from app.db.session import get_db
from app.dependencies import get_current_user
from app.schemas.order import (
    OrderListResponse,
    OrderOut,
    OrderPreviewOut,
    OrderPreviewRequest,
    PlaceOrderRequest,
)
from app.services.order_service import (
    cancel_order,
    get_order,
    list_orders,
    place_order,
    preview_order,
)

router = APIRouter(prefix="/api/orders", tags=["orders"])


@router.post("/preview", response_model=OrderPreviewOut)
def preview_checkout(
    payload: OrderPreviewRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderPreviewOut:
    """Preview the active cart and mint a confirmation_id."""
    req = payload or OrderPreviewRequest()
    return preview_order(
        db,
        current_user,
        delivery_address=req.delivery_address,
        high_value_confirmed=req.high_value_confirmed,
    )


@router.post("", response_model=OrderOut, status_code=status.HTTP_201_CREATED)
def create_order(
    payload: PlaceOrderRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderOut:
    """Place an order using a valid confirmation_id obtained from preview."""
    return place_order(
        db,
        current_user,
        confirmation_id=payload.confirmation_id,
        delivery_address=payload.delivery_address,
        high_value_confirmed=payload.high_value_confirmed,
    )


@router.get("", response_model=OrderListResponse)
def get_order_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderListResponse:
    """List order history for the authenticated user."""
    return list_orders(db, current_user)


@router.get("/{order_id}", response_model=OrderOut)
def get_order_details(
    order_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderOut:
    """Retrieve details and current status for a specific order."""
    return get_order(db, current_user, order_id)


@router.get("/{order_id}/stream")
async def stream_order_status(
    order_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EventSourceResponse:
    """Stream live simulated order status updates over SSE until terminal state."""
    initial = get_order(db, current_user, order_id)
    user_id = current_user.id

    def _fetch_latest() -> dict | None:
        with db_session.SessionLocal() as poll_db:
            user_row = poll_db.get(User, user_id)
            if user_row is None:
                return None
            return get_order(poll_db, user_row, order_id).model_dump(mode="json")

    async def event_generator():
        last_status = initial.status.value
        yield {"event": "status", "data": json.dumps(initial.model_dump(mode="json"))}

        terminal = {OrderStatus.DELIVERED.value, OrderStatus.CANCELLED.value}
        while last_status not in terminal:
            await asyncio.sleep(2.0)
            if await request.is_disconnected():
                break
            latest = await anyio.to_thread.run_sync(_fetch_latest)
            if latest is None:
                break
            if latest["status"] != last_status:
                last_status = latest["status"]
                yield {"event": "status", "data": json.dumps(latest)}

    return EventSourceResponse(event_generator())


@router.post("/{order_id}/cancel", response_model=OrderOut)
def cancel_existing_order(
    order_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderOut:
    """Cancel an eligible order before it goes out for delivery."""
    return cancel_order(db, current_user, order_id)
