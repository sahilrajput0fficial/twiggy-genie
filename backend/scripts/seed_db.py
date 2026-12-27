"""Idempotent PostgreSQL seed script for the Twiggy Genie dataset (v1).

Reads `datasets/restaurants.json` and `datasets/dishes.json` and upserts them
into the `restaurants` and `dishes` tables using `DATABASE_URL` (or `POSTGRES_URL`).

Usage:
    # From the repo root or backend/:
    $env:DATABASE_URL = "postgresql://USER:PASSWORD@HOST/DBNAME?sslmode=require"
    uv run --with "psycopg[binary]" backend/scripts/seed_db.py

    # To drop and recreate both tables first:
    uv run --with "psycopg[binary]" backend/scripts/seed_db.py --reset
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

import psycopg

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
DATASETS_DIR = BACKEND_DIR / "datasets"
RESTAURANTS_FILE = DATASETS_DIR / "restaurants.json"
DISHES_FILE = DATASETS_DIR / "dishes.json"

ENV_CANDIDATES = (
    REPO_ROOT / "backend" / ".env",
    REPO_ROOT / ".env",
    REPO_ROOT / "frontend" / "chatbot" / ".env.local",
)

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS restaurants (
    id          TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    city        TEXT NOT NULL,
    cuisine     TEXT NOT NULL,
    description TEXT NOT NULL,
    lat         DOUBLE PRECISION NOT NULL,
    lng         DOUBLE PRECISION NOT NULL,
    rating      REAL NOT NULL,
    open_hours  TEXT NOT NULL,
    is_open     BOOLEAN NOT NULL,
    price_band  INTEGER NOT NULL CHECK (price_band BETWEEN 1 AND 4)
);

CREATE TABLE IF NOT EXISTS dishes (
    id            TEXT PRIMARY KEY,
    restaurant_id TEXT NOT NULL REFERENCES restaurants(id) ON DELETE CASCADE,
    name          TEXT NOT NULL,
    veg_type      TEXT NOT NULL CHECK (veg_type IN ('veg', 'egg', 'nonveg')),
    jain_friendly BOOLEAN NOT NULL,
    spice_level   INTEGER NOT NULL CHECK (spice_level BETWEEN 0 AND 5),
    allergens     TEXT[] NOT NULL DEFAULT '{}',
    price         INTEGER NOT NULL,
    prep_minutes  INTEGER NOT NULL,
    rating        REAL NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_dishes_restaurant_id ON dishes (restaurant_id);
CREATE INDEX IF NOT EXISTS idx_restaurants_city ON restaurants (city);
"""

# Ensures an existing table created with CHECK (spice_level BETWEEN 1 AND 5)
# accepts spice_level = 0 present in the v1 dataset, and ensures allergens is TEXT[].
FIX_CONSTRAINTS_SQL = """
ALTER TABLE dishes DROP CONSTRAINT IF EXISTS dishes_spice_level_check;
ALTER TABLE dishes ADD CONSTRAINT dishes_spice_level_check CHECK (spice_level BETWEEN 0 AND 5);

DO $$
BEGIN
    IF EXISTS (
        SELECT 1
        FROM information_schema.columns
        WHERE table_schema = current_schema()
          AND table_name = 'dishes'
          AND column_name = 'allergens'
          AND data_type = 'text'
    ) THEN
        ALTER TABLE dishes
            ALTER COLUMN allergens TYPE TEXT[]
            USING CASE
                WHEN allergens IS NULL OR allergens = '' THEN '{}'::TEXT[]
                ELSE string_to_array(allergens, ';')
            END;
    END IF;
END $$;
"""

UPSERT_RESTAURANT_SQL = """
INSERT INTO restaurants (
    id, name, city, cuisine, description, lat, lng, rating, open_hours, is_open, price_band
) VALUES (
    %(id)s, %(name)s, %(city)s, %(cuisine)s, %(description)s,
    %(lat)s, %(lng)s, %(rating)s, %(open_hours)s, %(is_open)s, %(price_band)s
)
ON CONFLICT (id) DO UPDATE SET
    name        = EXCLUDED.name,
    city        = EXCLUDED.city,
    cuisine     = EXCLUDED.cuisine,
    description = EXCLUDED.description,
    lat         = EXCLUDED.lat,
    lng         = EXCLUDED.lng,
    rating      = EXCLUDED.rating,
    open_hours  = EXCLUDED.open_hours,
    is_open     = EXCLUDED.is_open,
    price_band  = EXCLUDED.price_band;
"""

UPSERT_DISH_SQL = """
INSERT INTO dishes (
    id, restaurant_id, name, veg_type, jain_friendly,
    spice_level, allergens, price, prep_minutes, rating
) VALUES (
    %(id)s, %(restaurant_id)s, %(name)s, %(veg_type)s, %(jain_friendly)s,
    %(spice_level)s, %(allergens)s, %(price)s, %(prep_minutes)s, %(rating)s
)
ON CONFLICT (id) DO UPDATE SET
    restaurant_id = EXCLUDED.restaurant_id,
    name          = EXCLUDED.name,
    veg_type      = EXCLUDED.veg_type,
    jain_friendly = EXCLUDED.jain_friendly,
    spice_level   = EXCLUDED.spice_level,
    allergens     = EXCLUDED.allergens,
    price         = EXCLUDED.price,
    prep_minutes  = EXCLUDED.prep_minutes,
    rating        = EXCLUDED.rating;
"""


def _read_env_var_from_file(path: Path, keys: tuple[str, ...]) -> str | None:
    if not path.is_file():
        return None
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if key in keys:
            value = value.strip().strip('"').strip("'")
            if value and value != "****":
                return value
    return None


def resolve_database_url(cli_url: str | None) -> str:
    if cli_url:
        return cli_url
    for env_key in ("DATABASE_URL", "POSTGRES_URL"):
        val = os.environ.get(env_key)
        if val:
            return val
    for candidate in ENV_CANDIDATES:
        val = _read_env_var_from_file(candidate, ("DATABASE_URL", "POSTGRES_URL"))
        if val:
            return val
    raise SystemExit(
        "Error: No database URL found. Set DATABASE_URL (or POSTGRES_URL) "
        "in your environment, pass --database-url, or add it to backend/.env."
    )


def load_json(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        raise SystemExit(f"Error: Dataset file not found: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise SystemExit(f"Error: Expected a JSON array in {path}")
    return data


def normalize_dish(row: dict[str, Any]) -> dict[str, Any]:
    allergens = row.get("allergens") or []
    return {
        "id": row["id"],
        "restaurant_id": row["restaurant_id"],
        "name": row["name"],
        "veg_type": row["veg_type"],
        "jain_friendly": bool(row["jain_friendly"]),
        "spice_level": int(row["spice_level"]),
        "allergens": list(allergens),
        "price": int(row["price"]),
        "prep_minutes": int(row["prep_minutes"]),
        "rating": float(row["rating"]),
    }


def seed(database_url: str, reset: bool = False) -> None:
    restaurants = load_json(RESTAURANTS_FILE)
    dishes = [normalize_dish(row) for row in load_json(DISHES_FILE)]

    with psycopg.connect(database_url) as conn:
        with conn.cursor() as cur:
            if reset:
                cur.execute("DROP TABLE IF EXISTS dishes, restaurants;")
            cur.execute(SCHEMA_SQL)
            cur.execute(FIX_CONSTRAINTS_SQL)

            cur.executemany(UPSERT_RESTAURANT_SQL, restaurants)
            cur.executemany(UPSERT_DISH_SQL, dishes)

            cur.execute("SELECT COUNT(*) FROM restaurants;")
            restaurant_count = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM dishes;")
            dish_count = cur.fetchone()[0]

        conn.commit()

    print(
        f"Seeded successfully: {restaurant_count} restaurants, {dish_count} dishes."
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Seed PostgreSQL with Twiggy Genie restaurants and dishes."
    )
    parser.add_argument(
        "--database-url",
        default=None,
        help="PostgreSQL connection string (defaults to DATABASE_URL / POSTGRES_URL).",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Drop and recreate restaurants and dishes tables before seeding.",
    )
    args = parser.parse_args()

    database_url = resolve_database_url(args.database_url)
    seed(database_url, reset=args.reset)
    return 0


if __name__ == "__main__":
    sys.exit(main())
