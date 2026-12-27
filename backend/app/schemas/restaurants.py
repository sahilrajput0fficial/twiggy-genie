"""Pydantic schemas for restaurant search and menu responses."""

from __future__ import annotations
from pydantic import BaseModel, Field
class RestaurantOut(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    description: str
    lat: float
    lng: float
    rating: float
    open_hours: str
    is_open: bool
    price_band: int
    distance_km: float | None = None
    eta_minutes: int


class RestaurantSearchResponse(BaseModel):
    total: int
    limit: int
    offset: int
    restaurants: list[RestaurantOut]


class DishOut(BaseModel):
    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str] = Field(default_factory=list)
    price: int
    prep_minutes: int
    rating: float
    eta_minutes: int
    diet_ok: bool
    allergen_conflicts: list[str] = Field(default_factory=list)
    safe: bool


class MenuResponse(BaseModel):
    restaurant: RestaurantOut
    distance_km: float | None = None
    count: int
    dishes: list[DishOut]


class DishSearchOut(DishOut):
    restaurant_name: str
    restaurant_cuisine: str
    restaurant_city: str
    restaurant_rating: float
    restaurant_is_open: bool
    distance_km: float | None = None


class DishSearchResponse(BaseModel):
    total: int
    limit: int
    offset: int
    dishes: list[DishSearchOut]


class UnifiedSearchResponse(BaseModel):
    query: str
    restaurants: RestaurantSearchResponse
    dishes: DishSearchResponse
