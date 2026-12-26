"""Background order lifecycle simulator advancing eligible orders deterministically."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db.enums import OrderStatus
from app.db.models import Order
from app.db.session import SessionLocal
from app.services.order_service import SIMULATOR_NEXT_STATE, transition_order_status

logger = logging.getLogger(__name__)


def advance_eligible_orders(
    db: Session,
    *,
    step_seconds: int | None = None,
    now: datetime | None = None,
) -> int:
    """Advance eligible non-terminal orders by one lifecycle stage and return updated count."""
    interval = settings.SIMULATOR_STEP_SECONDS if step_seconds is None else step_seconds
    current_time = now or datetime.now(timezone.utc)
    cutoff = current_time - timedelta(seconds=interval)

    active_statuses = tuple(SIMULATOR_NEXT_STATE.keys())
    orders = db.scalars(
        select(Order)
        .where(Order.status.in_(active_statuses), Order.status_updated_at <= cutoff)
        .order_by(Order.status_updated_at.asc())
    ).all()

    updated = 0
    for order in orders:
        next_status = SIMULATOR_NEXT_STATE.get(order.status)
        if next_status is None:
            continue
        transition_order_status(db, order, next_status, now=current_time)
        updated += 1

    if updated:
        db.commit()
    return updated


class OrderSimulator:
    """Periodic asyncio runner that progresses simulated orders in the background."""

    def __init__(self, step_seconds: int | None = None) -> None:
        self.step_seconds = step_seconds or settings.SIMULATOR_STEP_SECONDS
        self._task: asyncio.Task[None] | None = None
        self._stop_event = asyncio.Event()

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._stop_event.clear()
            self._task = asyncio.create_task(self._run(), name="order-simulator")

    async def stop(self) -> None:
        self._stop_event.set()
        if self._task is not None:
            try:
                await asyncio.wait_for(self._task, timeout=5.0)
            except asyncio.TimeoutError:
                self._task.cancel()

    async def _run(self) -> None:
        while not self._stop_event.is_set():
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=self.step_seconds)
            except asyncio.TimeoutError:
                pass

            if self._stop_event.is_set():
                break

            try:
                with SessionLocal() as db:
                    advance_eligible_orders(db, step_seconds=self.step_seconds)
            except Exception:
                logger.exception("Order simulator tick failed")
