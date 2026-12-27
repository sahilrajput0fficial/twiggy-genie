"""Restaurant and menu routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlmodel import Session

from app.services.auth import optional_user
from app.core.db import get_db
from app.core.tables import User
from app.schemas.restaurants import (
    DishSearchResponse,
    MenuResponse,
    RestaurantSearchResponse,
    UnifiedSearchResponse,
)
from app.services.search import (
    get_menu,
    search_dishes,
    search_restaurants,
    unified_search,
)

router = APIRouter(prefix="/restaurants", tags=["restaurants"])
search_router = APIRouter(prefix="/search", tags=["search"])


@router.get("", response_model=RestaurantSearchResponse)
def list_restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    query: str | None = None,
    min_rating: float | None = Query(default=None, ge=0, le=5),
    max_price_band: int | None = Query(default=None, ge=1, le=4),
    open_only: bool = True,
    sort_by: str = Query(default="rating", pattern="^(rating|eta|price_band)$"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: User | None = Depends(optional_user),
    session: Session = Depends(get_db),
) -> RestaurantSearchResponse:
    return search_restaurants(
        session,
        user=user,
        city=city,
        cuisine=cuisine,
        query=query,
        min_rating=min_rating,
        max_price_band=max_price_band,
        open_only=open_only,
        sort_by=sort_by,
        limit=limit,
        offset=offset,
    )


@router.get("/dishes", response_model=DishSearchResponse)
def list_dishes(
    city: str | None = None,
    cuisine: str | None = None,
    query: str | None = None,
    diet: str | None = None,
    jain_only: bool = False,
    max_spice: int | None = Query(default=None, ge=0, le=5),
    max_price: int | None = Query(default=None, gt=0),
    exclude_allergens: list[str] | None = Query(default=None),
    open_only: bool = True,
    safe_only: bool = False,
    sort_by: str = Query(default="rating", pattern="^(rating|eta|price)$"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: User | None = Depends(optional_user),
    session: Session = Depends(get_db),
) -> DishSearchResponse:
    return search_dishes(
        session,
        user=user,
        city=city,
        cuisine=cuisine,
        query=query,
        diet=diet,
        jain_only=jain_only,
        max_spice=max_spice,
        max_price=max_price,
        exclude_allergens=exclude_allergens,
        open_only=open_only,
        safe_only=safe_only,
        sort_by=sort_by,
        limit=limit,
        offset=offset,
    )


@router.get("/{restaurant_id}/menu", response_model=MenuResponse)
def restaurant_menu(
    restaurant_id: str,
    diet: str | None = None,
    jain_only: bool = False,
    max_spice: int | None = Query(default=None, ge=0, le=5),
    max_price: int | None = Query(default=None, gt=0),
    exclude_allergens: list[str] | None = Query(default=None),
    query: str | None = None,
    safe_only: bool = True,
    user: User | None = Depends(optional_user),
    session: Session = Depends(get_db),
) -> MenuResponse:
    try:
        return get_menu(
            session,
            restaurant_id=restaurant_id,
            user=user,
            diet=diet,
            jain_only=jain_only,
            max_spice=max_spice,
            max_price=max_price,
            exclude_allergens=exclude_allergens,
            query=query,
            safe_only=safe_only,
        )
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@search_router.get("", response_model=UnifiedSearchResponse)
def search_all(
    query: str = "",
    city: str | None = None,
    cuisine: str | None = None,
    diet: str | None = None,
    jain_only: bool = False,
    max_spice: int | None = Query(default=None, ge=0, le=5),
    max_price: int | None = Query(default=None, gt=0),
    min_rating: float | None = Query(default=None, ge=0, le=5),
    max_price_band: int | None = Query(default=None, ge=1, le=4),
    exclude_allergens: list[str] | None = Query(default=None),
    open_only: bool = True,
    safe_only: bool = False,
    restaurant_sort: str = Query(
        default="rating", pattern="^(rating|eta|price_band)$"
    ),
    dish_sort: str = Query(default="rating", pattern="^(rating|eta|price)$"),
    restaurant_limit: int = Query(default=12, ge=1, le=100),
    restaurant_offset: int = Query(default=0, ge=0),
    dish_limit: int = Query(default=12, ge=1, le=100),
    dish_offset: int = Query(default=0, ge=0),
    user: User | None = Depends(optional_user),
    session: Session = Depends(get_db),
) -> UnifiedSearchResponse:
    return unified_search(
        session,
        user=user,
        query=query,
        city=city,
        cuisine=cuisine,
        diet=diet,
        jain_only=jain_only,
        max_spice=max_spice,
        max_price=max_price,
        min_rating=min_rating,
        max_price_band=max_price_band,
        exclude_allergens=exclude_allergens,
        open_only=open_only,
        safe_only=safe_only,
        restaurant_sort=restaurant_sort,
        dish_sort=dish_sort,
        restaurant_limit=restaurant_limit,
        restaurant_offset=restaurant_offset,
        dish_limit=dish_limit,
        dish_offset=dish_offset,
    )
