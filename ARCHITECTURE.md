# Architecture — Twiggy AI Commerce & Genie

## System Overview

1. **Twiggy Commerce API (`backend/app/api/`)**: REST endpoints for auth, user profiles, restaurant discovery, menus, carts, orders, and `/api/eval/token` provisioning.
2. **Domain Services & Guardrails (`backend/app/services/`)**: Deterministic code-level enforcement of allergen exclusions, dietary restrictions (`veg`, `jain`, `eggetarian`, `nonveg`), closed-restaurant rules, and > ₹2,000 confirmation checks.
3. **Twiggy MCP Server (`backend/app/mcp/`)**: Streamable HTTP endpoint mounted at `/mcp` using per-user Bearer tokens and typed schemas for `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, and `cancel_order`.
4. **Genie Agent (`backend/app/agent/`)**: LangGraph agent powered by OpenAI API consuming the MCP tools and streaming responses + tool traces over SSE to the React frontend (`frontend/`).
5. **Order Simulator (`backend/app/simulator/`)**: Advances orders through `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`.
