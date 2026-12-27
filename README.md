# Twiggy AI Commerce & Genie

AI-native food delivery backend, remote Streamable HTTP MCP server (`/mcp`), and Genie conversational ordering assistant across 6 Indian cities (Bengaluru, Mumbai, Delhi, Hyderabad, Chennai, Pune).

## Stack

- **Frontend:** React + Vite + Tailwind CSS
- **Backend:** FastAPI + SQLAlchemy 2.0 + Alembic + Pydantic v2 + PostgreSQL (Neon)
- **MCP Server:** Official MCP Python SDK (Streamable HTTP at `/mcp`, Bearer auth)
- **Agent:** LangGraph + OpenAI API (`gpt-4o-mini`) + Server-Sent Events (SSE)
- **Testing & Evals:** Pytest + Pandas evaluation runner
- **Containers & Hosting:** Docker + Docker Compose (`backend/Dockerfile`, `docker-compose.yml`), Render Blueprint (`render.yaml`)

## Features

- **Auth & Per-User Isolation (`M1`):** JWT + bcrypt signup/login, user profile with address, coordinates/city, diet (`veg`, `jain`, `eggetarian`, `nonveg`), allergens, and default budget. Per-user cart and order ownership enforced on every route and MCP tool.
- **Commerce API & Simulator (`M2`):** Restaurant search (city, cuisine, rating, open status, price band, delivery ETA = `prep_minutes + Haversine travel time`), menu filtering, single-restaurant active cart rules, closed-restaurant blocking, and background lifecycle simulator (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`).
- **Streamable HTTP MCP Server (`M3`):** Bearer-authenticated `/mcp` endpoint exposing 8 typed tools (`search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`). `place_order` requires an unexpired, unused, cart-matched `confirmation_id` from `preview_order`.
- **Genie LangGraph Agent (`M4` & `G1–G3`):** Multi-turn conversational ordering, edits (`"make it two"`, `"make it ₹200"`), clarifying questions on ambiguous requests, streaming SSE responses + collapsible tool trace, past-order preference memory (`"my usual"`), and live order lifecycle updates.
- **Code-Level Guardrails (`M5`):** Deterministic enforcement in Python (`backend/app/services/guardrails.py`) blocking diet conflicts, declared allergens (including missing/unknown allergen metadata conservatively), closed venues, orders above `₹2,000` without explicit reconfirmation, and prompt injections inside restaurant descriptions.

## Getting Started (Local Development)

### 1. Environment Configuration
Copy `.env.example` to `.env` (and `.env.local` if using `neon init` for `DATABASE_URL`) and set:
- `DATABASE_URL` (Neon PostgreSQL connection string)
- `JWT_SECRET_KEY`
- `OPENAI_API_KEY` (`OPENAI_MODEL=gpt-4o-mini`)
- `CORS_ORIGINS=http://localhost:5173`

### 2. Backend Setup
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
cd ..
python scripts/seed_database.py
uvicorn app.main:app --app-dir backend --reload --port 8000
```

### 3. Frontend Setup
```bash
cd frontend
npm install
npm run dev
```

## Automated Test Token (`POST /api/eval/token`) & MCP Clients

External MCP clients (Claude Desktop, Cursor, MCP Inspector) and automated graders can provision a fresh isolated user and Bearer token via `POST /api/eval/token`:

```bash
curl -X POST http://localhost:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{
    "diet": "veg",
    "allergens": ["peanut"],
    "city": "Bengaluru",
    "budget": 500
  }'
```

Response:
```json
{
  "token": "<jwt_bearer_token>",
  "token_type": "bearer",
  "user_id": "<fresh_user_id>"
}
```

Connect your MCP client to `http://localhost:8000/mcp` using Streamable HTTP transport and header `Authorization: Bearer <jwt_bearer_token>`.

## Running Tests & Evaluations

### Backend Test Suite
Covers commerce services (auth, discovery, menus, ETA, simulator, carts), API integration, SSE streams, MCP server end-to-end tool lifecycle, code-level guardrails, and evaluation metrics:
```bash
cd backend
pytest -v
```

### End-to-End Agent Evaluations (`evaluations/runner.py`)
Runs intents from `evaluations/intents/intents.json` end-to-end via fresh `/api/eval/token` users, real `gpt-4o-mini` + LangGraph orchestration, and real `/mcp` tool calls:
```bash
# Run 25 intents (default)
python evaluations/runner.py --limit 25

# Run all 40 intents
python evaluations/runner.py --all --report-name latest_eval

# Or run against a live HTTP/Docker/Render deployment
python evaluations/runner.py --limit 25 --base-url http://localhost:8000
```

### Evaluation Results (`gpt-4o-mini`)

| Run | Intents | Task Success Rate | Constraint Violations | Avg Tool Calls | Avg Latency | Total Cost (USD) |
| --- | --- | --- | --- | --- | --- | --- |
| Baseline (`eval_baseline`) | 25 | 72.0% (18/25) | 0 across 0 case(s) | 1.52 | 3951.78 ms | $0.028922 |
| Final (`latest_eval`, post-fix) | 40 | 100.0% (40/40) | 0 across 0 case(s) | 3.45 | 6329.29 ms | $0.102344 |

**What failed in baseline & what changed:**
1. **Unnecessary city prompts on short queries (`#9`, `#10`, `#16`, `#17`, `#23`, `#24`):** Genie asked *"Could you please specify your city?"* for `"jain food, gluten free"` and `"chinese food, I am allergic to soy"`, even though `user_profile.city` was present. Updated `backend/app/agent/prompts.py` to forbid asking for `city`, `diet`, or `allergens` when already in `Authenticated User Profile`.
2. **Dish/missing-cuisine filtering in `search_restaurants` (`#5`):** For `"order 10 paneer biryanis for the office"` (Pune), Genie matched 0 restaurants via `cuisine="Biryani"` / `search="paneer biryani"` and stopped without inspecting North Indian/paneer menus or warning about the `> ₹2,000` confirmation requirement. Updated `search_restaurants` schema descriptions (`backend/app/mcp/tools/restaurant_tools.py`) to clarify that `search` matches restaurant names only and to retry without `cuisine` when 0 venues return, plus strengthened bulk `> ₹2,000` handling in `prompts.py`.

Detailed reports are saved in `evaluations/reports/eval_baseline.md` and `evaluations/reports/latest_eval.md`.

## Docker & Render Deployment

### Docker Compose (Local Backend + PostgreSQL)
```bash
docker compose up --build
```
The backend container (`backend/Dockerfile`) runs `alembic upgrade head` on startup, exposes port `8000`, and includes a container `HEALTHCHECK` against `GET /health`. Once up, seed the database from the host or inside the container using `scripts/seed_database.py`.

### Render Deployment
`render.yaml` defines:
- **Web Service (`twiggy-genie-backend`):** Python runtime rooted at `backend/`, running `alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT` with `/health` health check.
- **Static Site (`twiggy-genie-frontend`):** Vite build (`npm install && npm run build`) publishing `frontend/dist` with SPA rewrite `/* -> /index.html`.
