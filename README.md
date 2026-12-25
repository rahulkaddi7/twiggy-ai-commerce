# Twiggy AI Commerce & Genie

AI-native food delivery backend, remote MCP server (`/mcp`), and Genie conversational ordering assistant.

## Stack

- **Frontend:** React + Vite + Tailwind CSS
- **Backend:** FastAPI + SQLAlchemy 2.0 + Alembic + Pydantic v2 + PostgreSQL (Neon)
- **MCP Server:** Official MCP Python SDK (Streamable HTTP at `/mcp`, Bearer auth)
- **Agent:** LangGraph + OpenAI API + Server-Sent Events (SSE)
- **Testing & Evals:** Pytest + Pandas evaluation runner

## Getting Started

1. Copy `.env.example` to `.env` and fill in `DATABASE_URL`, `JWT_SECRET_KEY`, and `OPENAI_API_KEY`.
2. Backend setup (inside `backend/`): install dependencies, run Alembic migrations, seed the database via `scripts/seed_database.py`, and launch FastAPI (`uvicorn app.main:app --reload`).
3. Frontend setup (inside `frontend/`): install dependencies and launch Vite (`npm run dev`).

## Automated Test Token (`POST /api/eval/token`)

External MCP clients and evaluators can provision a fresh user profile and bearer token via `POST /api/eval/token`, then connect to `/mcp` with `Authorization: Bearer <token>`.

## Evaluation Results

_Pending evaluation run (`evaluations/runner.py`)._
