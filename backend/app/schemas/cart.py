"""Pydantic schemas for cart requests and responses."""

from __future__ import annotations

from pydantic import BaseModel, Field


class AddCartItemRequest(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=1)
    replace_cart: bool = False


class UpdateCartItemRequest(BaseModel):
    quantity: int = Field(ge=0)


class CartRestaurantOut(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    description: str
    is_open: bool


class CartItemOut(BaseModel):
    dish_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    allergens: list[str] = Field(default_factory=list)
    price: int
    quantity: int
    line_total: int
    prep_minutes: int


class CartResponse(BaseModel):
    cart_id: str
    restaurant: CartRestaurantOut | None = None
    items: list[CartItemOut] = Field(default_factory=list)
    item_count: int = 0
    subtotal: int = 0
    max_order_total: int
    eta_minutes: int | None = None
    cart_hash: str
