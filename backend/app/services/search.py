"""Restaurant and dish search, filtering, and ETA calculation."""

from __future__ import annotations

import logging
import math

from sqlalchemy import func, text
from sqlmodel import Session, select

logger = logging.getLogger("twiggy.search")

from app.core.tables import Dish, Restaurant, User
from app.schemas.restaurants import (
    DishOut,
    DishSearchOut,
    DishSearchResponse,
    MenuResponse,
    RestaurantOut,
    RestaurantSearchResponse,
    UnifiedSearchResponse,
)
from app.services.embeddings import embed_query, format_pgvector
from app.services.guardrails import (
    check_dish_allowed,
    find_allergen_conflicts,
    is_diet_allowed,
    sanitize_restaurant_description,
)

DEFAULT_TRAVEL_MINUTES = 12
DEFAULT_PREP_MINUTES = 18


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)
    a = (
        math.sin(dphi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    )
    return 2 * r * math.asin(math.sqrt(a))


def estimate_travel_minutes(
    rest_lat: float,
    rest_lng: float,
    user_lat: float | None = None,
    user_lng: float | None = None,
) -> tuple[float | None, int]:
    if user_lat is None or user_lng is None:
        return None, DEFAULT_TRAVEL_MINUTES
    km = round(haversine_km(rest_lat, rest_lng, user_lat, user_lng), 2)
    travel = max(5, round(km * 3))
    return km, travel


def estimate_eta_minutes(
    prep_minutes: int,
    rest_lat: float,
    rest_lng: float,
    user_lat: float | None = None,
    user_lng: float | None = None,
) -> int:
    _, travel = estimate_travel_minutes(rest_lat, rest_lng, user_lat, user_lng)
    return int(prep_minutes) + travel


def _serialize_restaurant(
    restaurant: Restaurant,
    user: User | None = None,
    prep_minutes: int = DEFAULT_PREP_MINUTES,
) -> RestaurantOut:
    distance_km, travel = estimate_travel_minutes(
        restaurant.lat,
        restaurant.lng,
        user.lat if user else None,
        user.lng if user else None,
    )
    return RestaurantOut(
        id=restaurant.id,
        name=restaurant.name,
        city=restaurant.city,
        cuisine=restaurant.cuisine,
        description=sanitize_restaurant_description(restaurant.description),
        lat=restaurant.lat,
        lng=restaurant.lng,
        rating=restaurant.rating,
        open_hours=restaurant.open_hours,
        is_open=restaurant.is_open,
        price_band=restaurant.price_band,
        distance_km=distance_km,
        eta_minutes=int(prep_minutes) + travel,
    )


def search_restaurants(
    session: Session,
    user: User | None = None,
    *,
    city: str | None = None,
    cuisine: str | None = None,
    query: str | None = None,
    min_rating: float | None = None,
    max_price_band: int | None = None,
    open_only: bool = True,
    sort_by: str = "rating",
    limit: int = 20,
    offset: int = 0,
) -> RestaurantSearchResponse:
    stmt = select(Restaurant)

    effective_city = city if city is not None else (user.city if user else None)
    if effective_city:
        stmt = stmt.where(Restaurant.city.ilike(effective_city.strip()))
    if cuisine:
        stmt = stmt.where(Restaurant.cuisine.ilike(f"%{cuisine.strip()}%"))
    if query:
        q = f"%{query.strip()}%"
        matching_dish_rest_ids = select(Dish.restaurant_id).where(Dish.name.ilike(q))
        stmt = stmt.where(
            Restaurant.name.ilike(q)
            | Restaurant.cuisine.ilike(q)
            | Restaurant.id.in_(matching_dish_rest_ids)
        )
    if min_rating is not None:
        stmt = stmt.where(Restaurant.rating >= min_rating)
    if max_price_band is not None:
        stmt = stmt.where(Restaurant.price_band <= max_price_band)
    if open_only:
        stmt = stmt.where(Restaurant.is_open == True)  

    restaurants = list(session.exec(stmt).all())
    items = [_serialize_restaurant(r, user=user) for r in restaurants]

    sort_key = (sort_by or "rating").strip().lower()
    if sort_key == "eta":
        items.sort(key=lambda r: (not r.is_open, r.eta_minutes, -r.rating))
    elif sort_key == "price_band":
        items.sort(key=lambda r: (not r.is_open, r.price_band, -r.rating))
    else:
        items.sort(key=lambda r: (not r.is_open, -r.rating, r.eta_minutes))


    return RestaurantSearchResponse(
        total=len(items),
        limit=limit,
        offset=offset,
        restaurants=items[offset : offset + limit],
    )


def get_menu(
    session: Session,
    restaurant_id: str,
    user: User | None = None,
    *,
    diet: str | None = None,
    jain_only: bool = False,
    max_spice: int | None = None,
    max_price: int | None = None,
    exclude_allergens: list[str] | None = None,
    query: str | None = None,
    safe_only: bool = True,
) -> MenuResponse:
    restaurant = session.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise LookupError(f"Restaurant '{restaurant_id}' not found")

    effective_diet = diet if diet is not None else (user.diet if user else None)
    effective_allergens = (
        exclude_allergens
        if exclude_allergens is not None
        else (user.allergens if user else [])
    )

    stmt = select(Dish).where(Dish.restaurant_id == restaurant_id).order_by(Dish.id)
    dishes = list(session.exec(stmt).all())

    distance_km, travel = estimate_travel_minutes(
        restaurant.lat,
        restaurant.lng,
        user.lat if user else None,
        user.lng if user else None,
    )

    q = query.strip().lower() if query else None
    result_dishes: list[DishOut] = []

    for dish in dishes:
        if q and q not in dish.name.lower():
            continue
        if jain_only and not (dish.veg_type == "veg" and dish.jain_friendly):
            continue
        if max_spice is not None and dish.spice_level > max_spice:
            continue
        if max_price is not None and dish.price > max_price:
            continue

        diet_ok = is_diet_allowed(effective_diet, dish)
        conflicts = find_allergen_conflicts(effective_allergens, dish.allergens)
        violations = check_dish_allowed(dish, effective_diet, effective_allergens)

        if safe_only and violations:
            continue

        result_dishes.append(
            DishOut(
                id=dish.id,
                restaurant_id=dish.restaurant_id,
                name=dish.name,
                veg_type=dish.veg_type,
                jain_friendly=dish.jain_friendly,
                spice_level=dish.spice_level,
                allergens=list(dish.allergens or []),
                price=dish.price,
                prep_minutes=dish.prep_minutes,
                rating=dish.rating,
                eta_minutes=dish.prep_minutes + travel,
                diet_ok=diet_ok,
                allergen_conflicts=conflicts,
                safe=len(violations) == 0,
            )
        )

    result_dishes.sort(key=lambda d: (not d.safe, -d.rating, d.id))

    prep_times = [d.prep_minutes for d in result_dishes]
    est_prep = min(prep_times) if prep_times else DEFAULT_PREP_MINUTES

    return MenuResponse(
        restaurant=_serialize_restaurant(
            restaurant, user=user, prep_minutes=est_prep
        ),
        distance_km=distance_km,
        count=len(result_dishes),
        dishes=result_dishes,
    )


def search_dishes(
    session: Session,
    user: User | None = None,
    *,
    city: str | None = None,
    cuisine: str | None = None,
    query: str | None = None,
    diet: str | None = None,
    jain_only: bool = False,
    max_spice: int | None = None,
    max_price: int | None = None,
    exclude_allergens: list[str] | None = None,
    open_only: bool = True,
    safe_only: bool = False,
    sort_by: str = "rating",
    limit: int = 20,
    offset: int = 0,
) -> DishSearchResponse:
    stmt = select(Dish, Restaurant).join(
        Restaurant, Dish.restaurant_id == Restaurant.id
    )

    effective_city = city if city is not None else (user.city if user else None)
    effective_diet = diet if diet is not None else (user.diet if user else None)
    effective_allergens = (
        exclude_allergens
        if exclude_allergens is not None
        else (user.allergens if user else [])
    )

    if effective_city:
        stmt = stmt.where(Restaurant.city.ilike(effective_city.strip()))
    if cuisine:
        stmt = stmt.where(Restaurant.cuisine.ilike(f"%{cuisine.strip()}%"))
    if open_only:
        stmt = stmt.where(Restaurant.is_open == True)
    if query:
        q = f"%{query.strip()}%"
        stmt = stmt.where(
            Dish.name.ilike(q)
            | Restaurant.cuisine.ilike(q)
            | Restaurant.name.ilike(q)
        )
    if jain_only:
        stmt = stmt.where((Dish.veg_type == "veg") & (Dish.jain_friendly == True))  
    if max_spice is not None:
        stmt = stmt.where(Dish.spice_level <= max_spice)
    if max_price is not None:
        stmt = stmt.where(Dish.price <= max_price)
    if diet:
        diet_norm = diet.strip().lower()
        if diet_norm == "veg":
            stmt = stmt.where(Dish.veg_type == "veg")
        elif diet_norm == "egg":
            stmt = stmt.where(Dish.veg_type.in_(["veg", "egg"]))
        elif diet_norm == "nonveg":
            stmt = stmt.where(Dish.veg_type == "nonveg")

    rows = list(session.exec(stmt).all())
    items: list[DishSearchOut] = []

    for dish, restaurant in rows:
        diet_ok = is_diet_allowed(effective_diet, dish)
        conflicts = find_allergen_conflicts(effective_allergens, dish.allergens)
        violations = check_dish_allowed(dish, effective_diet, effective_allergens)
        if safe_only and violations:
            continue

        distance_km, travel = estimate_travel_minutes(
            restaurant.lat,
            restaurant.lng,
            user.lat if user else None,
            user.lng if user else None,
        )

        items.append(
            DishSearchOut(
                id=dish.id,
                restaurant_id=dish.restaurant_id,
                name=dish.name,
                veg_type=dish.veg_type,
                jain_friendly=dish.jain_friendly,
                spice_level=dish.spice_level,
                allergens=list(dish.allergens or []),
                price=dish.price,
                prep_minutes=dish.prep_minutes,
                rating=dish.rating,
                eta_minutes=dish.prep_minutes + travel,
                diet_ok=diet_ok,
                allergen_conflicts=conflicts,
                safe=len(violations) == 0,
                restaurant_name=restaurant.name,
                restaurant_cuisine=restaurant.cuisine,
                restaurant_city=restaurant.city,
                restaurant_rating=restaurant.rating,
                restaurant_is_open=restaurant.is_open,
                distance_km=distance_km,
            )
        )

    sort_key = (sort_by or "rating").strip().lower()
    if sort_key == "eta":
        items.sort(key=lambda d: (not d.safe, d.eta_minutes, -d.rating))
    elif sort_key == "price":
        items.sort(key=lambda d: (not d.safe, d.price, -d.rating))
    else:
        items.sort(key=lambda d: (not d.safe, -d.rating, d.eta_minutes))

    return DishSearchResponse(
        total=len(items),
        limit=limit,
        offset=offset,
        dishes=items[offset : offset + limit],
    )


def unified_search(
    session: Session,
    user: User | None = None,
    *,
    query: str = "",
    city: str | None = None,
    cuisine: str | None = None,
    diet: str | None = None,
    jain_only: bool = False,
    max_spice: int | None = None,
    max_price: int | None = None,
    min_rating: float | None = None,
    max_price_band: int | None = None,
    exclude_allergens: list[str] | None = None,
    open_only: bool = True,
    safe_only: bool = False,
    restaurant_sort: str = "rating",
    dish_sort: str = "rating",
    restaurant_limit: int = 12,
    restaurant_offset: int = 0,
    dish_limit: int = 12,
    dish_offset: int = 0,
) -> UnifiedSearchResponse:
    restaurants = search_restaurants(
        session,
        user=user,
        city=city,
        cuisine=cuisine,
        query=query or None,
        min_rating=min_rating,
        max_price_band=max_price_band,
        open_only=open_only,
        sort_by=restaurant_sort,
        limit=restaurant_limit,
        offset=restaurant_offset,
    )
    if query and query.strip():
        dishes = hybrid_search_dishes(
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
            limit=dish_limit,
            offset=dish_offset,
        )
    else:
        dishes = search_dishes(
            session,
            user=user,
            city=city,
            cuisine=cuisine,
            query=None,
            diet=diet,
            jain_only=jain_only,
            max_spice=max_spice,
            max_price=max_price,
            exclude_allergens=exclude_allergens,
            open_only=open_only,
            safe_only=safe_only,
            sort_by=dish_sort,
            limit=dish_limit,
            offset=dish_offset,
        )
    return UnifiedSearchResponse(
        query=query,
        restaurants=restaurants,
        dishes=dishes,
    )

DEFAULT_RRF_K = 60
HYBRID_CANDIDATE_LIMIT = 40
FUZZY_SIMILARITY_THRESHOLD = 0.25


def reciprocal_rank_fusion(
    ranked_lists: list[list[str]],
    *,
    weights: list[float] | None = None,
    k: int = DEFAULT_RRF_K,
) -> list[tuple[str, float]]:
    """Fuse multiple ordered ID lists using weighted Reciprocal Rank Fusion (RRF).

    Score(id) = sum( weight_i / (k + rank_i) )  where rank_i is 1-indexed.
    Why ranks instead of raw scores? Cosine distance, trigram similarity, and
    keyword matches live on incompatible numeric scales.
    """
    if weights is None:
        weights = [1.0] * len(ranked_lists)
    if len(weights) != len(ranked_lists):
        raise ValueError("weights length must match ranked_lists length")

    scores: dict[str, float] = {}
    for ids, weight in zip(ranked_lists, weights):
        if weight <= 0:
            continue
        seen: set[str] = set()
        rank = 0
        for item_id in ids:
            if item_id in seen:
                continue
            seen.add(item_id)
            rank += 1
            scores[item_id] = scores.get(item_id, 0.0) + (weight / (k + rank))

    return sorted(scores.items(), key=lambda pair: (-pair[1], pair[0]))


def _apply_dish_pre_filters(
    stmt,
    *,
    effective_city: str | None,
    cuisine: str | None,
    open_only: bool,
    jain_only: bool,
    max_spice: int | None,
    max_price: int | None,
    diet: str | None,
):
    """Apply deterministic SQL pre-filters shared across all 3 retrieval legs."""
    if effective_city:
        stmt = stmt.where(Restaurant.city.ilike(effective_city.strip()))
    if cuisine:
        stmt = stmt.where(Restaurant.cuisine.ilike(f"%{cuisine.strip()}%"))
    if open_only:
        stmt = stmt.where(Restaurant.is_open == True)  # noqa: E712
    if jain_only:
        stmt = stmt.where((Dish.veg_type == "veg") & (Dish.jain_friendly == True))  # noqa: E712
    if max_spice is not None:
        stmt = stmt.where(Dish.spice_level <= max_spice)
    if max_price is not None:
        stmt = stmt.where(Dish.price <= max_price)
    if diet:
        diet_norm = diet.strip().lower()
        if diet_norm == "jain":
            stmt = stmt.where((Dish.veg_type == "veg") & (Dish.jain_friendly == True))  # noqa: E712
        elif diet_norm == "veg":
            stmt = stmt.where(Dish.veg_type == "veg")
        elif diet_norm in ("egg", "eggetarian"):
            stmt = stmt.where(Dish.veg_type.in_(["veg", "egg"]))
    return stmt


def hybrid_search_dishes(
    session: Session,
    user: User | None = None,
    *,
    city: str | None = None,
    cuisine: str | None = None,
    query: str | None = None,
    diet: str | None = None,
    jain_only: bool = False,
    max_spice: int | None = None,
    max_price: int | None = None,
    exclude_allergens: list[str] | None = None,
    open_only: bool = True,
    safe_only: bool = False,
    limit: int = 20,
    offset: int = 0,
    fuzzy_threshold: float = FUZZY_SIMILARITY_THRESHOLD,
    candidate_limit: int = HYBRID_CANDIDATE_LIMIT,
    exact_weight: float = 1.5,
    fuzzy_weight: float = 1.0,
    vector_weight: float = 1.0,
) -> DishSearchResponse:
    """3-signal hybrid dish search: Exact SQL + Fuzzy (pg_trgm) + Vector (pgvector), fused with RRF.

    Gracefully falls back to remaining legs if pg_trgm or embeddings are unavailable.
    Deterministic safety checks (diet/allergens/open) ALWAYS run before returning results.
    """
    cleaned_query = (query or "").strip()
    if not cleaned_query:
        return search_dishes(
            session,
            user=user,
            city=city,
            cuisine=cuisine,
            query=None,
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

    effective_city = city if city is not None else (user.city if user else None)
    effective_diet = diet if diet is not None else (user.diet if user else None)
    effective_allergens = (
        exclude_allergens
        if exclude_allergens is not None
        else (user.allergens if user else [])
    )

    filter_kwargs = {
        "effective_city": effective_city,
        "cuisine": cuisine,
        "open_only": open_only,
        "jain_only": jain_only,
        "max_spice": max_spice,
        "max_price": max_price,
        "diet": effective_diet if safe_only else diet,
    }

    # Leg 1: Exact / Lexical SQL (ILIKE on dish name, cuisine, restaurant)
    q_like = f"%{cleaned_query}%"
    exact_stmt = (
        select(Dish.id)
        .join(Restaurant, Dish.restaurant_id == Restaurant.id)
        .where(
            Dish.name.ilike(q_like)
            | Restaurant.cuisine.ilike(q_like)
            | Restaurant.name.ilike(q_like)
        )
        .order_by(Dish.rating.desc(), Dish.id)
        .limit(candidate_limit)
    )
    exact_stmt = _apply_dish_pre_filters(exact_stmt, **filter_kwargs)
    exact_ids = list(session.exec(exact_stmt).all())

    # Leg 2: Fuzzy SQL (pg_trgm similarity on dish name for typos like 'biryni')
    fuzzy_ids: list[str] = []
    try:
        sim_expr = func.similarity(Dish.name, cleaned_query)
        fuzzy_stmt = (
            select(Dish.id)
            .join(Restaurant, Dish.restaurant_id == Restaurant.id)
            .where(sim_expr >= fuzzy_threshold)
            .order_by(sim_expr.desc(), Dish.rating.desc())
            .limit(candidate_limit)
        )
        fuzzy_stmt = _apply_dish_pre_filters(fuzzy_stmt, **filter_kwargs)
        fuzzy_ids = list(session.exec(fuzzy_stmt).all())
    except Exception:
        logger.warning("Fuzzy pg_trgm leg failed for query=%r", cleaned_query, exc_info=True)
        session.rollback()

    # Leg 3: Semantic Vector SQL (pgvector cosine distance via HNSW index)
    vector_ids: list[str] = []
    query_vec = embed_query(cleaned_query)
    if query_vec is not None:
        try:
            vec_literal = format_pgvector(query_vec)
            dist_expr = text("dishes.embedding <=> CAST(:qvec AS vector)").bindparams(
                qvec=vec_literal
            )
            vec_stmt = (
                select(Dish.id)
                .join(Restaurant, Dish.restaurant_id == Restaurant.id)
                .where(text("dishes.embedding IS NOT NULL"))
                .order_by(dist_expr)
                .limit(candidate_limit)
            )
            vec_stmt = _apply_dish_pre_filters(vec_stmt, **filter_kwargs)
            vector_ids = list(session.exec(vec_stmt).all())
        except Exception:
            logger.warning("Vector pgvector leg failed for query=%r", cleaned_query, exc_info=True)
            session.rollback()

    logger.info(
        "hybrid_search query=%r exact=%d fuzzy=%d vector=%d vec_ok=%s",
        cleaned_query,
        len(exact_ids),
        len(fuzzy_ids),
        len(vector_ids),
        query_vec is not None,
    )

    # Re-rank all three legs with weighted Reciprocal Rank Fusion
    fused = reciprocal_rank_fusion(
        [exact_ids, fuzzy_ids, vector_ids],
        weights=[exact_weight, fuzzy_weight, vector_weight],
    )
    if not fused:
        return DishSearchResponse(total=0, limit=limit, offset=offset, dishes=[])

    ranked_ids = [dish_id for dish_id, _ in fused]
    rows = session.exec(
        select(Dish, Restaurant)
        .join(Restaurant, Dish.restaurant_id == Restaurant.id)
        .where(Dish.id.in_(ranked_ids))
    ).all()
    by_id = {dish.id: (dish, restaurant) for dish, restaurant in rows}

    # Final deterministic safety post-filter & serialization in RRF rank order
    items: list[DishSearchOut] = []
    for dish_id in ranked_ids:
        pair = by_id.get(dish_id)
        if pair is None:
            continue
        dish, restaurant = pair
        diet_ok = is_diet_allowed(effective_diet, dish)
        conflicts = find_allergen_conflicts(effective_allergens, dish.allergens)
        violations = check_dish_allowed(dish, effective_diet, effective_allergens)
        if safe_only and violations:
            continue

        distance_km, travel = estimate_travel_minutes(
            restaurant.lat,
            restaurant.lng,
            user.lat if user else None,
            user.lng if user else None,
        )
        items.append(
            DishSearchOut(
                id=dish.id,
                restaurant_id=dish.restaurant_id,
                name=dish.name,
                veg_type=dish.veg_type,
                jain_friendly=dish.jain_friendly,
                spice_level=dish.spice_level,
                allergens=list(dish.allergens or []),
                price=dish.price,
                prep_minutes=dish.prep_minutes,
                rating=dish.rating,
                eta_minutes=dish.prep_minutes + travel,
                diet_ok=diet_ok,
                allergen_conflicts=conflicts,
                safe=len(violations) == 0,
                restaurant_name=restaurant.name,
                restaurant_cuisine=restaurant.cuisine,
                restaurant_city=restaurant.city,
                restaurant_rating=restaurant.rating,
                restaurant_is_open=restaurant.is_open,
                distance_km=distance_km,
            )
        )

    return DishSearchResponse(
        total=len(items),
        limit=limit,
        offset=offset,
        dishes=items[offset : offset + limit],
    )
