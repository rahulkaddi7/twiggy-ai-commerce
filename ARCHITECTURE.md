# Architecture — Twiggy AI Commerce & Genie

## System Overview

```text
  React + Vite Frontend (frontend/)
     │  REST (/api/*), Chat SSE (/api/chat/stream), Order SSE (/api/orders/{id}/stream)
     ▼
  FastAPI Application (backend/app/main.py)
     ├── Commerce REST API (backend/app/api/)
     │     └── Auth, Users, Restaurants, Menus, Carts, Orders, /api/eval/token
     ├── MCP Server (mounted at /mcp, Bearer token per user)
     │     └── search_restaurants, get_menu, add_to_cart, view_cart,
     │         preview_order, place_order, track_order, cancel_order
     ├── Genie LangGraph Agent (backend/app/agent/)
     │     └── OpenAI ChatModel (gpt-4o-mini) ◄──► MCP ClientSession (/mcp)
     ├── Deterministic Services & Guardrails (backend/app/services/)
     │     └── Diet/allergen/closed/budget enforcement, confirmation tokens, Haversine ETA
     └── Background Order Simulator (backend/app/simulator/)
           └── Advances eligible orders step-by-step until terminal state
     │
     ▼
  PostgreSQL (Neon) via SQLAlchemy 2.0 & Alembic
```

## Core Components

1. **Commerce Backend & Guardrails (`backend/app/services/`):**
   - **Code-level safety (`guardrails.py`):** Every `add_to_cart`, `preview_order`, and `place_order` call enforces closed-restaurant checks, dietary compatibility (`veg`, `jain`, `eggetarian`, `nonveg`), canonical allergen blocking (treating missing/unknown allergen lists conservatively as unsafe when the user has declared allergies), budget warnings, and `₹2,000+` explicit reconfirmation.
   - **Prompt injection defense:** Restaurant descriptions pass through `sanitize_restaurant_description` and MCP catalog payloads (`search_restaurants`, `get_menu`) are wrapped in `<untrusted_catalog_data>` delimiters in `agent/nodes.py` while keeping all safety checks in backend Python code.
   - **Simulated ETA (`delivery_service.py`):** Calculated as `dish.prep_minutes + estimated_travel_minutes` using straight-line Haversine distance (`1.2x` urban route multiplier, `30 km/h` average speed, minimum `4` minutes). This is a documented simulation and does not reflect real-time road traffic.

2. **Server-Side Confirmation Flow (`order_confirmations`):**
   - `place_order` never accepts a raw cart command alone. `preview_order` snapshots the active cart + SHA-256 hash (`cart_snapshot_hash`), records expiry (`CONFIRMATION_TTL_SECONDS`) in `order_confirmations`, and returns a single-use `confirmation_id`.
   - When `place_order` runs, the backend atomically verifies ownership, expiry, unused state (`used_at is None`), `high_value_confirmed` (when `> ₹2,000`), and exact hash match against the current cart — automatically rejecting forged, expired, reused, or stale IDs modified after preview.

3. **Genie Agent (`backend/app/agent/`):**
   - **Ask vs. Act:** When city, diet, and allergens come from the authenticated `user_profile` and the food intent names preferences/constraints, Genie acts immediately over `/mcp`. It asks one clarifying question only when the food intent itself is underspecified (`"something nice"`) or lacks referent (`"make it two"` on an empty cart).
   - **Preference memory (`memory.py`):** Summarizes non-cancelled historical orders to support `"my usual"` without overriding current turn constraints.

4. **Order Lifecycle Simulator (`backend/app/simulator/order_simulator.py`):**
   - Runs as an independent async task during FastAPI lifespan (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`), never touching `CANCELLED` orders and decoupling lifecycle transitions from any LLM.
