"""End-to-end evaluation runner across sample intents from evaluations/intents/."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
SCRIPTS_DIR = REPO_ROOT / "scripts"
EVAL_DIR = REPO_ROOT / "evaluations"

for p in (str(REPO_ROOT), str(BACKEND_DIR), str(SCRIPTS_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from evaluations.metrics import compute_aggregate_metrics, evaluate_intent_outcome  # noqa: E402


def _load_dish_index() -> dict[str, dict[str, Any]]:
    dishes_path = REPO_ROOT / "dataset" / "dishes.json"
    with dishes_path.open("r", encoding="utf-8") as fh:
        rows = json.load(fh)
    return {str(row["id"]): row for row in rows}


def _load_intents(limit: int, ids: list[int] | None = None) -> list[dict[str, Any]]:
    intents_path = EVAL_DIR / "intents" / "intents.json"
    with intents_path.open("r", encoding="utf-8") as fh:
        all_intents = json.load(fh)
    if ids:
        id_set = set(ids)
        selected = [row for row in all_intents if int(row["id"]) in id_set]
        return selected
    return all_intents[:limit]


async def _run_single_asgi_case(
    *,
    intent: dict[str, Any],
    dish_index: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    import httpx2
    from langgraph.checkpoint.memory import InMemorySaver

    from app.agent.graph import run_genie_turn
    from app.main import app

    profile = intent.get("profile") or {}
    token_payload = {
        "diet": profile.get("diet", "veg"),
        "allergens": profile.get("allergens", []),
        "city": profile.get("city", "Bengaluru"),
        "budget": int(profile.get("budget", 500)),
    }

    async with httpx2.AsyncClient(
        transport=httpx2.ASGITransport(app=app),
        base_url="http://testserver",
    ) as http:
        tok_resp = await http.post("/api/eval/token", json=token_payload)
        tok_resp.raise_for_status()
        token = tok_resp.json()["token"]
        headers = {"Authorization": f"Bearer {token}"}

        turn_result = await run_genie_turn(
            token=token,
            message=intent["text"],
            session_id=f"eval-{intent['id']}-{int(time.time())}",
            checkpointer=InMemorySaver(),
        )

        cart_resp = await http.get("/api/carts/me", headers=headers)
        cart_after = cart_resp.json() if cart_resp.status_code == 200 else None

        orders_resp = await http.get("/api/orders", headers=headers)
        orders_after = (
            orders_resp.json().get("items", []) if orders_resp.status_code == 200 else []
        )

    return evaluate_intent_outcome(
        intent=intent,
        reply=turn_result.reply,
        tool_trace=turn_result.tool_trace,
        cart_after=cart_after,
        orders_after=orders_after,
        latency_ms=turn_result.latency_ms,
        token_usage=turn_result.token_usage,
        estimated_cost_usd=turn_result.estimated_cost_usd,
        dish_index=dish_index,
    )


async def _run_single_http_case(
    *,
    intent: dict[str, Any],
    base_url: str,
    dish_index: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    import httpx2

    profile = intent.get("profile") or {}
    token_payload = {
        "diet": profile.get("diet", "veg"),
        "allergens": profile.get("allergens", []),
        "city": profile.get("city", "Bengaluru"),
        "budget": int(profile.get("budget", 500)),
    }

    async with httpx2.AsyncClient(base_url=base_url.rstrip("/"), timeout=90.0) as http:
        tok_resp = await http.post("/api/eval/token", json=token_payload)
        tok_resp.raise_for_status()
        token = tok_resp.json()["token"]
        headers = {"Authorization": f"Bearer {token}"}

        started = time.perf_counter()
        chat_resp = await http.post(
            "/api/chat",
            headers=headers,
            json={
                "message": intent["text"],
                "session_id": f"eval-http-{intent['id']}-{int(time.time())}",
            },
        )
        chat_resp.raise_for_status()
        chat_data = chat_resp.json()
        wall_ms = round((time.perf_counter() - started) * 1000.0, 2)

        cart_resp = await http.get("/api/carts/me", headers=headers)
        cart_after = cart_resp.json() if cart_resp.status_code == 200 else None

        orders_resp = await http.get("/api/orders", headers=headers)
        orders_after = (
            orders_resp.json().get("items", []) if orders_resp.status_code == 200 else []
        )

    return evaluate_intent_outcome(
        intent=intent,
        reply=chat_data.get("reply", ""),
        tool_trace=chat_data.get("tool_trace") or [],
        cart_after=cart_after,
        orders_after=orders_after,
        latency_ms=float(chat_data.get("latency_ms") or wall_ms),
        token_usage=chat_data.get("token_usage") or {},
        estimated_cost_usd=float(chat_data.get("estimated_cost_usd") or 0.0),
        dish_index=dish_index,
    )


async def run_evaluation(
    *,
    limit: int = 25,
    ids: list[int] | None = None,
    base_url: str | None = None,
    report_name: str = "latest_eval",
) -> dict[str, Any]:
    """Run selected intents end-to-end and write JSON + Markdown evaluation reports."""
    intents = _load_intents(limit=limit, ids=ids)
    dish_index = _load_dish_index()
    results: list[dict[str, Any]] = []

    if base_url:
        print(f"Running {len(intents)} intents against live server: {base_url}")
        for idx, intent in enumerate(intents, start=1):
            outcome = await _run_single_http_case(
                intent=intent, base_url=base_url, dish_index=dish_index
            )
            results.append(outcome)
            status_tag = "PASS" if outcome["passed"] else "FAIL"
            print(
                f"[{idx:02d}/{len(intents)}] Intent #{intent['id']:02d} [{status_tag}] "
                f"tools={outcome['tool_calls']} latency={outcome['latency_ms']}ms "
                f"violations={outcome['violations']} failures={outcome['failures']}"
            )
    else:
        from sqlalchemy import create_engine, event
        from sqlalchemy.orm import sessionmaker
        from sqlalchemy.pool import StaticPool

        from app.config import settings
        from app.db import session as db_session
        from app.db.base import Base
        import seed_database as seed_mod

        if not settings.OPENAI_API_KEY:
            raise RuntimeError("OPENAI_API_KEY must be set in .env before running evaluations.")

        prev_env = settings.ENVIRONMENT
        settings.ENVIRONMENT = "test"

        engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )

        @event.listens_for(engine, "connect")
        def _enable_fk(dbapi_conn, _connection_record):
            cursor = dbapi_conn.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        Base.metadata.create_all(engine)
        factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
        orig_session = db_session.SessionLocal
        orig_seed_session = seed_mod.SessionLocal
        db_session.SessionLocal = factory
        seed_mod.SessionLocal = factory

        try:
            seed_mod.seed_database()
            print(f"Running {len(intents)} intents end-to-end against seeded ASGI + /mcp ({settings.OPENAI_MODEL})...")
            for idx, intent in enumerate(intents, start=1):
                outcome = await _run_single_asgi_case(
                    intent=intent, dish_index=dish_index
                )
                results.append(outcome)
                status_tag = "PASS" if outcome["passed"] else "FAIL"
                print(
                    f"[{idx:02d}/{len(intents)}] Intent #{intent['id']:02d} [{status_tag}] "
                    f"tools={outcome['tool_calls']} latency={outcome['latency_ms']}ms "
                    f"violations={outcome['violations']} failures={outcome['failures']}"
                )
        finally:
            settings.ENVIRONMENT = prev_env
            db_session.SessionLocal = orig_session
            seed_mod.SessionLocal = orig_seed_session
            Base.metadata.drop_all(engine)
            engine.dispose()

    metrics = compute_aggregate_metrics(results)
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "metrics": metrics,
        "results": results,
    }

    reports_dir = EVAL_DIR / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    json_path = reports_dir / f"{report_name}.json"
    md_path = reports_dir / f"{report_name}.md"

    with json_path.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)

    md_lines = [
        "# Twiggy Genie Evaluation Report",
        "",
        f"- **Generated (UTC):** `{payload['generated_at']}`",
        f"- **Intents Evaluated:** {metrics['total_cases']}",
        "",
        "## Aggregate Metrics",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| Task success rate | {metrics['task_success_rate_pct']}% ({metrics['passed_cases']}/{metrics['total_cases']}) |",
        f"| Constraint violations | {metrics['constraint_violations_total']} across {metrics['cases_with_violations']} case(s) |",
        f"| Average tool calls | {metrics['avg_tool_calls']} |",
        f"| Average latency | {metrics['avg_latency_ms']} ms |",
        f"| Total LLM cost | ${metrics['total_cost_usd']:.6f} (avg ${metrics['avg_cost_usd']:.6f}/task, {metrics['total_tokens']} tokens) |",
        "",
        "## Individual Intent Results",
        "",
        "| ID | City | Diet | Request | Result | Tool Calls | Latency (ms) | Cost ($) | Notes |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in results:
        status = "PASS" if r["passed"] else "FAIL"
        notes = ", ".join(r["failures"]) if r["failures"] else "-"
        req_text = r["text"].replace("|", "\\|")
        md_lines.append(
            f"| {r['id']} | {r['city']} | {r['diet']} | {req_text} | {status} | "
            f"{r['tool_calls']} | {r['latency_ms']} | {r['estimated_cost_usd']:.6f} | {notes} |"
        )

    with md_path.open("w", encoding="utf-8") as fh:
        fh.write("\n".join(md_lines) + "\n")

    print("\n--- Aggregate Metrics ---")
    for k, v in metrics.items():
        print(f"  {k}: {v}")
    print(f"\nSaved JSON report -> {json_path}")
    print(f"Saved Markdown report -> {md_path}")
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description="Run end-to-end Twiggy Genie evaluations.")
    parser.add_argument("--limit", type=int, default=25, help="Number of intents to run (default: 25).")
    parser.add_argument("--all", action="store_true", help="Run all 40 intents.")
    parser.add_argument("--ids", type=str, default="", help="Comma-separated intent IDs to run.")
    parser.add_argument("--base-url", type=str, default=None, help="Optional running API base URL.")
    parser.add_argument("--report-name", type=str, default="latest_eval", help="Output report filename stem.")
    args = parser.parse_args()

    limit = 40 if args.all else max(1, args.limit)
    ids = [int(x.strip()) for x in args.ids.split(",") if x.strip()] if args.ids else None

    asyncio.run(
        run_evaluation(
            limit=limit,
            ids=ids,
            base_url=args.base_url,
            report_name=args.report_name,
        )
    )


if __name__ == "__main__":
    main()
