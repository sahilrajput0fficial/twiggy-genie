"""Enable pgvector + pg_trgm extensions and add dish search indexes.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-31
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")

    # Fixed 1536-dim column matching text-embedding-3-small.
    # Nullable so existing rows continue working until scripts/embed_catalog.py runs.
    op.execute(
        "ALTER TABLE dishes ADD COLUMN IF NOT EXISTS embedding vector(1024)"
    )

    # HNSW index for fast O(log N) cosine-distance Approximate Nearest Neighbor search.
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_dishes_embedding_hnsw
        ON dishes
        USING hnsw (embedding vector_cosine_ops)
        WITH (m = 16, ef_construction = 64)
        """
    )

    # GIN trigram index for fast typo-tolerant fuzzy search (e.g. 'biryni' -> 'Biryani').
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_dishes_name_trgm
        ON dishes
        USING gin (name gin_trgm_ops)
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_dishes_name_trgm")
    op.execute("DROP INDEX IF EXISTS ix_dishes_embedding_hnsw")
    op.execute("ALTER TABLE dishes DROP COLUMN IF EXISTS embedding")