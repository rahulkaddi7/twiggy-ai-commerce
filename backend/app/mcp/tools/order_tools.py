"""MCP tools for order preview, confirmation-gated placement, tracking, and cancellation."""

from __future__ import annotations

from typing import Annotated

from mcp.server import MCPServer
from mcp.server.mcpserver.context import Context
from mcp_types import ToolAnnotations
from pydantic import Field

from app.core.exceptions import NotFoundError
from app.mcp.auth import run_user_tool
from app.schemas.order import OrderOut, OrderPreviewOut
from app.services.order_service import (
    cancel_order as cancel_user_order,
    get_order,
    list_orders,
    place_order as place_user_order,
    preview_order as preview_user_order,
)


def register_order_tools(server: MCPServer) -> None:
    """Register preview_order, place_order, track_order, and cancel_order."""

    @server.tool(
        name="preview_order",
        title="Preview Order",
        description=(
            "Validate cart guardrails, check budget/high-value (>2000 INR) thresholds, and mint "
            "an expiring server-side confirmation_id required by place_order."
        ),
        annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False),
        structured_output=True,
    )
    async def preview_order(
        delivery_address: Annotated[str | None, Field(description="Optional override for user's delivery address.")] = None,
        high_value_confirmed: Annotated[
            bool, Field(description="Set true only after user explicitly approves an order above 2000 INR.")
        ] = False,
        ctx: Context | None = None,
    ) -> OrderPreviewOut:
        return await run_user_tool(
            ctx,
            lambda db, user: preview_user_order(
                db,
                user,
                delivery_address=delivery_address,
                high_value_confirmed=high_value_confirmed,
            ),
        )

    @server.tool(
        name="place_order",
        title="Place Order",
        description=(
            "Place an order using a valid, unexpired, unused confirmation_id from preview_order. "
            "Fails if cart changed since preview or if order >2000 INR lacks explicit confirmation."
        ),
        annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False),
        structured_output=True,
    )
    async def place_order(
        confirmation_id: Annotated[str, Field(min_length=1, description="Confirmation ID returned by preview_order.")],
        delivery_address: Annotated[str | None, Field(description="Optional delivery address override.")] = None,
        high_value_confirmed: Annotated[
            bool, Field(description="Must be true when order total exceeds 2000 INR.")
        ] = False,
        ctx: Context | None = None,
    ) -> OrderOut:
        return await run_user_tool(
            ctx,
            lambda db, user: place_user_order(
                db,
                user,
                confirmation_id=confirmation_id,
                delivery_address=delivery_address,
                high_value_confirmed=high_value_confirmed,
            ),
        )

    @server.tool(
        name="track_order",
        title="Track Order",
        description="Retrieve current status and item details for an order (or the user's latest order if omitted).",
        annotations=ToolAnnotations(readOnlyHint=True, idempotentHint=True),
        structured_output=True,
    )
    async def track_order(
        order_id: Annotated[str | None, Field(description="Order ID (e.g. ORD-...). Defaults to latest order.")] = None,
        ctx: Context | None = None,
    ) -> OrderOut:
        def _run(db, user) -> OrderOut:
            if order_id and order_id.strip():
                return get_order(db, user, order_id.strip())
            history = list_orders(db, user)
            if not history.items:
                raise NotFoundError("You have no orders yet.")
            return history.items[0]

        return await run_user_tool(ctx, _run)

    @server.tool(
        name="cancel_order",
        title="Cancel Order",
        description="Cancel an eligible order owned by the authenticated user (before OUT_FOR_DELIVERY).",
        annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True),
        structured_output=True,
    )
    async def cancel_order(
        order_id: Annotated[str, Field(min_length=1, description="Order ID to cancel.")],
        ctx: Context | None = None,
    ) -> OrderOut:
        return await run_user_tool(ctx, lambda db, user: cancel_user_order(db, user, order_id.strip()))
