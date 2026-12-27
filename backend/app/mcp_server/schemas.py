"""Compact Pydantic output schemas exposed by Twiggy MCP tools."""

from __future__ import annotations

from pydantic import BaseModel, Field


class RestaurantOut(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    rating: float
    price_band: int
    is_open: bool
    eta_minutes: int


class DishOut(BaseModel):
    id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str] = Field(default_factory=list)
    price: int
    rating: float
    eta_minutes: int


class DishSearchOut(DishOut):
    restaurant_id: str
    restaurant_name: str
    cuisine: str
    city: str


class MenuOut(BaseModel):
    restaurant: RestaurantOut
    count: int
    dishes: list[DishOut] = Field(default_factory=list)


class Line(BaseModel):
    dish_id: str
    name: str
    qty: int
    price: float


class CartOut(BaseModel):
    restaurant_id: str | None = None
    restaurant_name: str | None = None
    items: list[Line] = Field(default_factory=list)
    total: float = 0.0
    order_cap: int = 2000
    remaining_under_cap: float = 2000.0
    eta_minutes: int | None = None


class PreviewOut(CartOut):
    confirmation_id: str
    eta_minutes: int
    needs_extra_confirmation: bool


class OrderOut(BaseModel):
    order_id: str
    restaurant_id: str
    status: str
    total: float
    eta_minutes: int
    items: list[Line] = Field(default_factory=list)
