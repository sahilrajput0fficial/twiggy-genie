"""Add composite browse index and GIN allergen index for search performance.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-30
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "ix_restaurants_city_is_open_rating",
        "restaurants",
        ["city", "is_open", "rating"],
        if_not_exists=True,
    )
    op.create_index(
        "ix_dishes_allergens_gin",
        "dishes",
        ["allergens"],
        postgresql_using="gin",
        if_not_exists=True,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_dishes_allergens_gin",
        table_name="dishes",
        if_exists=True,
    )
    op.drop_index(
        "ix_restaurants_city_is_open_rating",
        table_name="restaurants",
        if_exists=True,
    )
