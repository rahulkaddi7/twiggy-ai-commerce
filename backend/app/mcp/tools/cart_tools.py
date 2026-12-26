"""MCP tools for shopping cart mutations and viewing."""

from __future__ import annotations

from typing import Annotated, Literal

from mcp.server import MCPServer
from mcp.server.mcpserver.context import Context
from mcp_types import ToolAnnotations
from pydantic import Field

from app.mcp.auth import run_user_tool
from app.schemas.cart import CartOut
from app.services.cart_service import (
    add_item_to_cart,
    remove_item_from_cart,
    update_item_quantity,
    view_cart as view_user_cart,
)


def register_cart_tools(server: MCPServer) -> None:
    """Register add_to_cart and view_cart on the MCP server."""

    @server.tool(
        name="add_to_cart",
        title="Add or Update Cart Item",
        description=(
            "Add a dish to the authenticated user's cart (or set/remove quantity for multi-turn edits). "
            "Code-level guardrails strictly block closed restaurants, dietary violations, and user allergens."
        ),
        annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False),
        structured_output=True,
    )
    async def add_to_cart(
        dish_id: Annotated[str, Field(min_length=1, description="Dish ID to add or modify (e.g. D0001).")],
        quantity: Annotated[int, Field(ge=0, description="Quantity to add (action='add') or set (action='set').")] = 1,
        replace_cart: Annotated[bool, Field(description="Set true to replace cart items from another restaurant.")] = False,
        action: Annotated[
            Literal["add", "set", "remove"],
            Field(description="'add' increments quantity, 'set' sets exact quantity (0 removes), 'remove' deletes the dish."),
        ] = "add",
        ctx: Context | None = None,
    ) -> CartOut:
        def _run(db, user) -> CartOut:
            if action == "remove":
                return remove_item_from_cart(db, user, dish_id=dish_id)
            if action == "set":
                return update_item_quantity(db, user, dish_id=dish_id, quantity=quantity)
            return add_item_to_cart(
                db, user, dish_id=dish_id, quantity=quantity, replace_cart=replace_cart
            )

        return await run_user_tool(ctx, _run)

    @server.tool(
        name="view_cart",
        title="View Current Cart",
        description="Retrieve the authenticated user's active cart, totals, ETA, and any budget warnings.",
        annotations=ToolAnnotations(readOnlyHint=True, idempotentHint=True),
        structured_output=True,
    )
    async def view_cart(ctx: Context | None = None) -> CartOut:
        return await run_user_tool(ctx, lambda db, user: view_user_cart(db, user))
