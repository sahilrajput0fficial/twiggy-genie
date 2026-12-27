from __future__ import annotations
from datetime import datetime
from pydantic import BaseModel, Field
from app.schemas.cart import CartItemOut, CartRestaurantOut


class OrderItemOut(BaseModel):
    dish_id: str
    name: str
    price: float
    quantity: int
    line_total: float


class OrderPreviewResponse(BaseModel):
    confirmation_id: str
    restaurant: CartRestaurantOut
    items: list[CartItemOut]
    item_count: int
    subtotal: int
    total: float
    eta_minutes: int
    cart_hash: str
    expires_at: datetime


class PlaceOrderRequest(BaseModel):
    confirmation_id: str


class OrderResponse(BaseModel):
    id: str
    restaurant_id: str
    confirmation_id: str
    status: str
    total: float
    eta_minutes: int
    created_at: datetime
    items: list[OrderItemOut] = Field(default_factory=list)


class OrderListResponse(BaseModel):
    count: int
    orders: list[OrderResponse] = Field(default_factory=list)
