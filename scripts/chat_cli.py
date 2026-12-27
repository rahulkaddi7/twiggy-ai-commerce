"""Terminal CLI to chat interactively with Genie via MCP tools."""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.agent.graph import run_genie_turn  # noqa: E402
from app.config import settings  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.schemas.auth import EvalTokenRequest  # noqa: E402
from app.services.auth_service import create_eval_user_token  # noqa: E402


async def chat_loop(args: argparse.Namespace) -> None:
    if not settings.OPENAI_API_KEY:
        print("Error: OPENAI_API_KEY is not set in .env or .env.local.", file=sys.stderr)
        sys.exit(1)

    with SessionLocal() as db:
        token_resp = create_eval_user_token(
            db,
            EvalTokenRequest(
                diet=args.diet,
                allergens=args.allergen,
                city=args.city,
                budget=args.budget,
            ),
        )
    token = token_resp.token
    print(
        f"Genie CLI ready | city={token_resp.city} diet={token_resp.diet.value} "
        f"allergens={token_resp.allergens} budget=INR {token_resp.budget}"
    )
    print("Type 'exit' or 'quit' to stop.\n")

    while True:
        try:
            user_input = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nBye!")
            break
        if not user_input:
            continue
        if user_input.lower() in {"exit", "quit"}:
            print("Bye!")
            break

        result = await run_genie_turn(
            token=token,
            message=user_input,
            session_id=args.session,
            mcp_url=args.mcp_url,
        )
        if result.tool_trace:
            tools_used = ", ".join(
                f"{t['tool']}({'err' if t['is_error'] else 'ok'})" for t in result.tool_trace
            )
            print(f"[Tools: {tools_used}]")
        print(f"Genie: {result.reply}\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Interactive terminal chat for Twiggy Genie")
    parser.add_argument("--city", default="Bengaluru")
    parser.add_argument("--diet", default="veg")
    parser.add_argument("--allergen", action="append", default=[])
    parser.add_argument("--budget", type=int, default=500)
    parser.add_argument("--session", default="cli")
    parser.add_argument("--mcp-url", default=None, help="Optional running MCP server URL (e.g. http://localhost:8000/mcp)")
    asyncio.run(chat_loop(parser.parse_args()))


if __name__ == "__main__":
    main()
