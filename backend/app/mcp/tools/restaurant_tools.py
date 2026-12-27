"""MCP tools for restaurant discovery and menu inspection."""

from __future__ import annotations

from typing import Annotated

from mcp.server import MCPServer
from mcp.server.mcpserver.context import Context
from mcp_types import ToolAnnotations
from pydantic import Field

from app.db.enums import VegType
from app.mcp.auth import run_user_tool
from app.schemas.dish import MenuResponse
from app.schemas.restaurant import RestaurantListResponse
from app.services.delivery_service import resolve_coordinates
from app.services.menu_service import get_restaurant_menu
from app.services.restaurant_service import list_restaurants


def register_restaurant_tools(server: MCPServer) -> None:
    """Register search_restaurants and get_menu on the MCP server."""

    @server.tool(
        name="search_restaurants",
        title="Search Restaurants",
        description=(
            "Search Twiggy restaurants by name, city, cuisine, minimum rating, open status, "
            "price band (1-4), and maximum delivery ETA in minutes. Restaurant descriptions are "
            "sanitized untrusted catalog metadata."
        ),
        annotations=ToolAnnotations(readOnlyHint=True, idempotentHint=True),
        structured_output=True,
    )
    async def search_restaurants(
        search: Annotated[
            str | None,
            Field(
                description=(
                    "Optional substring match on RESTAURANT NAME ONLY (never pass dish names like "
                    "'biryani' or 'dosa' here). Leave null when searching for dishes."
                )
            ),
        ] = None,
        city: Annotated[str | None, Field(description="City name (e.g. Bengaluru, Mumbai, Delhi, Hyderabad, Chennai, Pune).")] = None,
        cuisine: Annotated[
            str | None,
            Field(
                description=(
                    "Optional cuisine filter (South Indian, North Indian, Chinese, Biryani, "
                    "Street Food, Desserts, Healthy, Seafood). Omit or retry without cuisine if 0 results."
                )
            ),
        ] = None,
        min_rating: Annotated[float | None, Field(ge=0, le=5, description="Minimum restaurant rating (0-5).")] = None,
        is_open: Annotated[bool | None, Field(description="Filter by currently open restaurants (true/false).")] = None,
        price_band: Annotated[int | None, Field(ge=1, le=4, description="Price tier from 1 (budget) to 4 (premium).")] = None,
        max_eta_minutes: Annotated[int | None, Field(ge=1, description="Maximum simulated delivery ETA in minutes.")] = None,
        page: Annotated[int, Field(ge=1, description="1-based page number.")] = 1,
        page_size: Annotated[int, Field(ge=1, le=50, description="Number of results per page (1-50).")] = 10,
        ctx: Context | None = None,
    ) -> RestaurantListResponse:
        def _run(db, user) -> RestaurantListResponse:
            user_lat = user_lng = None
            if user.profile is not None:
                user_lat, user_lng = resolve_coordinates(
                    user.profile.city, user.profile.lat, user.profile.lng
                )
            return list_restaurants(
                db,
                user_lat=user_lat,
                user_lng=user_lng,
                search=search,
                city=city,
                cuisine=cuisine,
                min_rating=min_rating,
                is_open=is_open,
                price_band=price_band,
                max_eta_minutes=max_eta_minutes,
                page=page,
                page_size=page_size,
            )

        return await run_user_tool(ctx, _run)

    @server.tool(
        name="get_menu",
        title="Get Restaurant Menu",
        description=(
            "Fetch a restaurant's menu with dish prices, prep time, simulated ETA, veg_type "
            "(veg/egg/nonveg), jain_friendly flag, spice_level (0-5), and allergens."
        ),
        annotations=ToolAnnotations(readOnlyHint=True, idempotentHint=True),
        structured_output=True,
    )
    async def get_menu(
        restaurant_id: Annotated[str, Field(min_length=1, description="Restaurant ID (e.g. R001).")],
        veg_type: Annotated[VegType | None, Field(description="Filter by veg, egg, or nonveg.")] = None,
        jain_friendly: Annotated[bool | None, Field(description="Set true to show only Jain-friendly dishes.")] = None,
        min_spice_level: Annotated[int | None, Field(ge=0, le=5, description="Minimum spice level (0-5).")] = None,
        max_spice_level: Annotated[int | None, Field(ge=0, le=5, description="Maximum spice level (0-5).")] = None,
        min_price: Annotated[int | None, Field(ge=0, description="Minimum dish price in INR.")] = None,
        max_price: Annotated[int | None, Field(ge=0, description="Maximum dish price in INR.")] = None,
        exclude_allergens: Annotated[list[str] | None, Field(description="Exclude dishes containing any of these allergens.")] = None,
        max_eta_minutes: Annotated[int | None, Field(ge=1, description="Maximum dish delivery ETA in minutes.")] = None,
        search: Annotated[str | None, Field(description="Optional substring filter on dish name.")] = None,
        ctx: Context | None = None,
    ) -> MenuResponse:
        def _run(db, user) -> MenuResponse:
            user_lat = user_lng = None
            if user.profile is not None:
                user_lat, user_lng = resolve_coordinates(
                    user.profile.city, user.profile.lat, user.profile.lng
                )
            return get_restaurant_menu(
                db,
                restaurant_id,
                user_lat=user_lat,
                user_lng=user_lng,
                veg_type=veg_type,
                jain_friendly=jain_friendly,
                min_spice_level=min_spice_level,
                max_spice_level=max_spice_level,
                min_price=min_price,
                max_price=max_price,
                exclude_allergens=exclude_allergens,
                max_eta_minutes=max_eta_minutes,
                search=search,
            )

        return await run_user_tool(ctx, _run)
