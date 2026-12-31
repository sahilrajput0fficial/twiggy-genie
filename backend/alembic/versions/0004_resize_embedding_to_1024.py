"""Resize dishes.embedding from vector(1536) to vector(1024) for 1024-dim models.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-31
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0004"
down_revision: str | Sequence[str] | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Drop index first because Postgres cannot ALTER a vector column's dimension in place with an HNSW index attached.
    op.execute("DROP INDEX IF EXISTS ix_dishes_embedding_hnsw")
    op.execute(
        "ALTER TABLE dishes ALTER COLUMN embedding TYPE vector(1024) USING NULL"
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_dishes_embedding_hnsw
        ON dishes
        USING hnsw (embedding vector_cosine_ops)
        WITH (m = 16, ef_construction = 64)
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_dishes_embedding_hnsw")
    op.execute(
        "ALTER TABLE dishes ALTER COLUMN embedding TYPE vector(1536) USING NULL"
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_dishes_embedding_hnsw
        ON dishes
        USING hnsw (embedding vector_cosine_ops)
        WITH (m = 16, ef_construction = 64)
        """
    )
