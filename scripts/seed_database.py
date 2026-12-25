"""Idempotent dataset ingestion script for restaurants.json and dishes.json."""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import func, select  # noqa: E402
from sqlalchemy.dialects.postgresql import insert as pg_insert  # noqa: E402

from app.db.models import Dish, Restaurant  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402

DATASET_DIR = REPO_ROOT / "dataset"


def _load_json(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def seed_database(dataset_dir: Path = DATASET_DIR) -> tuple[int, int]:
    """Upsert all restaurants and dishes from dataset JSON files, preserving IDs."""
    restaurants_data = _load_json(dataset_dir / "restaurants.json")
    dishes_data = _load_json(dataset_dir / "dishes.json")

    with SessionLocal() as db:
        dialect_name = db.bind.dialect.name if db.bind is not None else ""
        if dialect_name == "postgresql":
            stmt_r = pg_insert(Restaurant).values(restaurants_data)
            stmt_r = stmt_r.on_conflict_do_update(
                index_elements=[Restaurant.id],
                set_={
                    "name": stmt_r.excluded.name,
                    "city": stmt_r.excluded.city,
                    "cuisine": stmt_r.excluded.cuisine,
                    "description": stmt_r.excluded.description,
                    "lat": stmt_r.excluded.lat,
                    "lng": stmt_r.excluded.lng,
                    "rating": stmt_r.excluded.rating,
                    "open_hours": stmt_r.excluded.open_hours,
                    "is_open": stmt_r.excluded.is_open,
                    "price_band": stmt_r.excluded.price_band,
                    "updated_at": func.now(),
                },
            )
            db.execute(stmt_r)

            batch_size = 500
            for idx in range(0, len(dishes_data), batch_size):
                chunk = dishes_data[idx : idx + batch_size]
                stmt_d = pg_insert(Dish).values(chunk)
                stmt_d = stmt_d.on_conflict_do_update(
                    index_elements=[Dish.id],
                    set_={
                        "restaurant_id": stmt_d.excluded.restaurant_id,
                        "name": stmt_d.excluded.name,
                        "veg_type": stmt_d.excluded.veg_type,
                        "jain_friendly": stmt_d.excluded.jain_friendly,
                        "spice_level": stmt_d.excluded.spice_level,
                        "allergens": stmt_d.excluded.allergens,
                        "price": stmt_d.excluded.price,
                        "prep_minutes": stmt_d.excluded.prep_minutes,
                        "rating": stmt_d.excluded.rating,
                        "updated_at": func.now(),
                    },
                )
                db.execute(stmt_d)
        else:
            for item in restaurants_data:
                db.merge(Restaurant(**item))
            for item in dishes_data:
                db.merge(Dish(**item))

        db.commit()

        restaurant_count = db.scalar(select(func.count()).select_from(Restaurant)) or 0
        dish_count = db.scalar(select(func.count()).select_from(Dish)) or 0
        return int(restaurant_count), int(dish_count)


if __name__ == "__main__":
    restaurants_total, dishes_total = seed_database()
    print(f"Seed complete: {restaurants_total} restaurants, {dishes_total} dishes")
