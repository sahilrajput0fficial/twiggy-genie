"""SQLModel database table definitions for Twiggy Genie."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlmodel import Field, SQLModel

from app.core.utils import now, uid


class Restaurant(SQLModel, table=True):
    __tablename__ = "restaurants"
    __table_args__ = (
        CheckConstraint("price_band BETWEEN 1 AND 4", name="restaurants_price_band_check"),
    )

    id: str = Field(primary_key=True)
    name: str
    city: str = Field(index=True)
    cuisine: str
    description: str
    lat: float
    lng: float
    rating: float
    open_hours: str
    is_open: bool
    price_band: int


class Dish(SQLModel, table=True):
    __tablename__ = "dishes"
    __table_args__ = (
        CheckConstraint(
            "veg_type IN ('veg', 'egg', 'nonveg')",
            name="dishes_veg_type_check",
        ),
        CheckConstraint(
            "spice_level BETWEEN 0 AND 5",
            name="dishes_spice_level_check",
        ),
    )

    id: str = Field(primary_key=True)
    restaurant_id: str = Field(
        sa_column=Column(
            String,
            ForeignKey("restaurants.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        )
    )
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str] = Field(
        default_factory=list,
        sa_column=Column(ARRAY(String), nullable=False, server_default="{}"),
    )
    price: int
    prep_minutes: int
    rating: float


class User(SQLModel, table=True):
    __tablename__ = "users"

    id: str = Field(default_factory=uid, primary_key=True)
    email: str = Field(unique=True, index=True)
    password_hash: str
    address: str | None = None
    city: str
    lat: float | None = None
    lng: float | None = None
    diet: str  # veg | jain | eggetarian | nonveg
    allergens: list[str] = Field(
        default_factory=list,
        sa_column=Column(JSON, nullable=False),
    )
    budget: int = Field(default=500)


class Cart(SQLModel, table=True):
    __tablename__ = "carts"

    id: str = Field(default_factory=uid, primary_key=True)
    user_id: str = Field(foreign_key="users.id", unique=True)
    restaurant_id: str | None = None

class CartItem(SQLModel, table=True):
    __tablename__ = "cart_items"
    __table_args__ = (UniqueConstraint("cart_id", "dish_id"),)

    id: str = Field(default_factory=uid, primary_key=True)
    cart_id: str = Field(
        sa_column=Column(
            String,
            ForeignKey("carts.id", ondelete="CASCADE"),
            nullable=False,
        )
    )
    dish_id: str
    quantity: int


class Confirmation(SQLModel, table=True):
    __tablename__ = "confirmations"

    id: str = Field(default_factory=uid, primary_key=True)
    user_id: str = Field(foreign_key="users.id")
    cart_hash: str 
    total: float
    expires_at: datetime = Field(
        sa_column=Column(DateTime(timezone=True), nullable=False)
    )
    used_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
    )


class Order(SQLModel, table=True):
    __tablename__ = "orders"

    id: str = Field(default_factory=uid, primary_key=True)
    user_id: str = Field(foreign_key="users.id", index=True)
    restaurant_id: str
    confirmation_id: str = Field(foreign_key="confirmations.id", unique=True)
    status: str = Field(default="PLACED")
    total: float
    eta_minutes: int
    created_at: datetime = Field(
        default_factory=now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class OrderItem(SQLModel, table=True):
    __tablename__ = "order_items"

    id: str = Field(default_factory=uid, primary_key=True)
    order_id: str = Field(
        sa_column=Column(
            String,
            ForeignKey("orders.id", ondelete="CASCADE"),
            nullable=False,
        )
    )
    dish_id: str
    name: str 
    price: float
    quantity: int


class ChatThread(SQLModel, table=True):
    __tablename__ = "chat_threads"

    id: str = Field(default_factory=uid, primary_key=True)
    user_id: str = Field(foreign_key="users.id", index=True)
    title: str | None = Field(default=None)
    created_at: datetime = Field(
        default_factory=now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    updated_at: datetime = Field(
        default_factory=now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class ChatMessageRecord(SQLModel, table=True):
    __tablename__ = "chat_messages"

    id: str = Field(default_factory=uid, primary_key=True)
    thread_id: str = Field(
        sa_column=Column(
            String,
            ForeignKey("chat_threads.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        )
    )
    role: str  # "user" | "assistant"
    content: str
    tool_calls: list[dict] = Field(
        default_factory=list,
        sa_column=Column(JSON, nullable=False, server_default="[]"),
    )
    recommended_dish_ids: list[str] = Field(
        default_factory=list,
        sa_column=Column(JSON, nullable=False, server_default="[]"),
    )
    recommended_dishes: list[dict] = Field(
        default_factory=list,
        sa_column=Column(JSON, nullable=False, server_default="[]"),
    )
    created_at: datetime = Field(
        default_factory=now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
