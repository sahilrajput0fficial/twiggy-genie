"""Restaurant and menu routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlmodel import Session

from app.core.cache import build_cache_key, cache_get_json, cache_set_json
from app.core.db import get_db
from app.core.metrics import CACHE_OPERATIONS_TOTAL
from app.core.tables import User
from app.services.auth import optional_user
from app.services.guardrails import normalise_allergens
from app.schemas.restaurants import (
    DishSearchResponse,
    MenuResponse,
    RestaurantSearchResponse,
    UnifiedSearchResponse,
)
from app.services.search import (
    get_menu,
    hybrid_search_dishes,
    search_dishes,
    search_restaurants,
    unified_search,
)

router = APIRouter(prefix="/restaurants", tags=["restaurants"])
search_router = APIRouter(prefix="/search", tags=["search"])


def _user_location_bucket(user: User | None) -> tuple[float | None, float | None]:
    """Round coordinates to ~100m buckets so nearby users share ETA cache safely."""
    if user is None or user.lat is None or user.lng is None:
        return (None, None)
    return (round(user.lat, 3), round(user.lng, 3))


@router.get("", response_model=RestaurantSearchResponse)
def list_restaurants(
    response: Response,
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
    effective_city = (city if city is not None else (user.city if user else None) or "").strip().lower()
    cache_key = build_cache_key(
        "restaurants",
        {
            "city": effective_city,
            "cuisine": (cuisine or "").strip().lower(),
            "query": (query or "").strip().lower(),
            "min_rating": min_rating,
            "max_price_band": max_price_band,
            "open_only": open_only,
            "sort_by": sort_by,
            "limit": limit,
            "offset": offset,
            "loc": _user_location_bucket(user),
        },
    )
    cached = cache_get_json(cache_key)
    if cached is not None:
        CACHE_OPERATIONS_TOTAL.labels("restaurants", "hit").inc()
        response.headers["X-Cache"] = "HIT"
        return RestaurantSearchResponse.model_validate(cached)

    CACHE_OPERATIONS_TOTAL.labels("restaurants", "miss").inc()

    result = search_restaurants(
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
    cache_set_json(cache_key, result.model_dump(mode="json"))
    response.headers["X-Cache"] = "MISS"
    return result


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
    mode: str = Query(default="hybrid", pattern="^(keyword|hybrid)$"),
    sort_by: str = Query(default="rating", pattern="^(rating|eta|price)$"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: User | None = Depends(optional_user),
    session: Session = Depends(get_db),
) -> DishSearchResponse:
    if mode == "hybrid" and query and query.strip():
        return hybrid_search_dishes(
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
            limit=limit,
            offset=offset,
        )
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
    response: Response,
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
    effective_diet = (diet if diet is not None else (user.diet if user else None) or "").strip().lower()
    raw_allergens = exclude_allergens if exclude_allergens is not None else (user.allergens if user else [])
    effective_allergens = sorted(set(normalise_allergens(raw_allergens)))

    cache_key = build_cache_key(
        f"menu:{restaurant_id}",
        {
            "diet": effective_diet,
            "allergens": effective_allergens,
            "jain_only": jain_only,
            "max_spice": max_spice,
            "max_price": max_price,
            "query": (query or "").strip().lower(),
            "safe_only": safe_only,
            "loc": _user_location_bucket(user),
        },
    )
    cached = cache_get_json(cache_key)
    if cached is not None:
        CACHE_OPERATIONS_TOTAL.labels("menu", "hit").inc()
        response.headers["X-Cache"] = "HIT"
        return MenuResponse.model_validate(cached)

    CACHE_OPERATIONS_TOTAL.labels("menu", "miss").inc()

    try:
        result = get_menu(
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

    cache_set_json(cache_key, result.model_dump(mode="json"))
    response.headers["X-Cache"] = "MISS"
    return result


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
