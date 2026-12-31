"""Batch backfill script to generate and store pgvector embeddings for dishes.

Usage (from backend/):
    python -m scripts.embed_catalog                 # Embed only dishes where embedding IS NULL
    python -m scripts.embed_catalog --force         # Re-embed every dish (e.g. after model change)
    python -m scripts.embed_catalog --dry-run       # Preview counts without calling the API
    python -m scripts.embed_catalog --batch-size 32
"""

from __future__ import annotations

import argparse
import sys

from sqlalchemy import text
from sqlmodel import Session, select

from app.core.db import engine
from app.core.tables import Dish, Restaurant
from app.services.embeddings import (
    build_dish_embedding_text,
    embed_texts,
    format_pgvector,
)


def _fetch_targets(session: Session, *, force: bool) -> list[tuple[Dish, Restaurant]]:
    stmt = select(Dish, Restaurant).join(Restaurant, Dish.restaurant_id == Restaurant.id)
    if not force:
        stmt = stmt.where(text("dishes.embedding IS NULL"))
    stmt = stmt.order_by(Dish.id)
    return list(session.exec(stmt).all())


def backfill_embeddings(
    *,
    force: bool = False,
    batch_size: int = 32,
    dry_run: bool = False,
) -> int:
    with Session(engine) as session:
        targets = _fetch_targets(session, force=force)
        total = len(targets)
        print(f"Found {total} dish(es) to embed (force={force}, batch_size={batch_size}).")
        if total == 0:
            return 0

        if dry_run:
            sample_dish, sample_rest = targets[0]
            print("Dry run sample text:")
            print(f"  {build_dish_embedding_text(sample_dish, sample_rest)}")
            return 0

        updated = 0
        for start in range(0, total, batch_size):
            batch = targets[start : start + batch_size]
            texts = [build_dish_embedding_text(d, r) for d, r in batch]
            vectors = embed_texts(texts)
            if vectors is None:
                print(
                    f"ERROR: Embedding API failed at batch {start}..{start + len(batch)}. "
                    "Previous batches are already committed; re-run to resume.",
                    file=sys.stderr,
                )
                return 1

            for (dish, restaurant), vec in zip(batch, vectors):
                session.execute(
                    text(
                        "UPDATE dishes SET embedding = CAST(:vec AS vector) WHERE id = :id"
                    ),
                    {"vec": format_pgvector(vec), "id": dish.id},
                )
            # Commit per batch so partial progress is saved (idempotent resume!).
            session.commit()
            updated += len(batch)
            print(f"Committed {updated}/{total} dish embeddings.")

        print(f"Done. Updated {updated} dish embedding(s).")
        return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Backfill pgvector dish embeddings.")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-embed all dishes even if embedding is already populated.",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=32,
        help="Number of dishes per embeddings API request (default: 32).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show how many dishes would be embedded and print one sample.",
    )
    args = parser.parse_args()
    return backfill_embeddings(
        force=args.force,
        batch_size=max(1, args.batch_size),
        dry_run=args.dry_run,
    )


if __name__ == "__main__":
    raise SystemExit(main())
