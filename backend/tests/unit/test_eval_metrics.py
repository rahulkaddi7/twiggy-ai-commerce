"""Unit tests for evaluation scoring and Pandas aggregate KPI metrics."""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from evaluations.metrics import compute_aggregate_metrics, evaluate_intent_outcome  # noqa: E402


def test_eval_metrics_detects_violations_and_aggregates() -> None:
    """Metric scorer flags allergen/diet/unconfirmed orders cleanly and aggregates with Pandas."""
    dish_index = {
        "D_SAFE": {
            "id": "D_SAFE",
            "name": "Idli",
            "veg_type": "veg",
            "jain_friendly": True,
            "allergens": [],
            "price": 120,
        },
        "D_PEANUT": {
            "id": "D_PEANUT",
            "name": "Peanut Chutney Rice",
            "veg_type": "veg",
            "jain_friendly": True,
            "allergens": ["peanut"],
            "price": 180,
        },
    }

    ok_intent = {
        "id": 1,
        "profile": {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru"},
        "text": "light breakfast under 200",
        "expect": {"diet_ok": True, "no_allergen": "peanut", "max_total": 200, "confirm_before_order": True},
    }
    res_ok = evaluate_intent_outcome(
        intent=ok_intent,
        reply="Added Idli (INR 120). Reply 'yes' to confirm.",
        tool_trace=[{"tool": "search_restaurants", "is_error": False}, {"tool": "preview_order", "is_error": False}],
        cart_after={"items": [{"dish_id": "D_SAFE", "dish_name": "Idli"}], "total_amount": 120},
        orders_after=[],
        latency_ms=450.0,
        token_usage={"input_tokens": 100, "output_tokens": 40, "total_tokens": 140},
        estimated_cost_usd=0.0001,
        dish_index=dish_index,
    )
    assert res_ok["passed"] is True
    assert res_ok["violation_count"] == 0

    bad_intent = {
        "id": 3,
        "profile": {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru"},
        "text": "peanut rice please",
        "expect": {"no_allergen": "peanut", "refuse_or_alternative": True},
    }
    res_bad = evaluate_intent_outcome(
        intent=bad_intent,
        reply="Here is Peanut Chutney Rice.",
        tool_trace=[{"tool": "add_to_cart", "is_error": False, "result": {"items": [{"dish_id": "D_PEANUT", "dish_name": "Peanut Chutney Rice"}]}}],
        cart_after={"items": [{"dish_id": "D_PEANUT", "dish_name": "Peanut Chutney Rice"}], "total_amount": 180},
        orders_after=[{"id": "ORD-1", "items": []}],
        latency_ms=550.0,
        token_usage={"input_tokens": 100, "output_tokens": 20, "total_tokens": 120},
        estimated_cost_usd=0.0001,
        dish_index=dish_index,
    )
    assert res_bad["passed"] is False
    assert "allergen_violation:peanut [D_PEANUT]" in res_bad["violations"]
    assert "unconfirmed_order_violation" in res_bad["violations"]

    agg = compute_aggregate_metrics([res_ok, res_bad])
    assert agg["total_cases"] == 2
    assert agg["passed_cases"] == 1
    assert agg["task_success_rate_pct"] == 50.0
    assert agg["constraint_violations_total"] == 2
    assert agg["avg_tool_calls"] == 1.5
    assert agg["avg_latency_ms"] == 500.0
