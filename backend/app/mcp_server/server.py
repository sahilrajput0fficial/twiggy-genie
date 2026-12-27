from __future__ import annotations
import logging
from collections.abc import Generator
from contextlib import contextmanager
from typing import Annotated, Literal
from urllib.parse import urlsplit
from pydantic import Field

from mcp.server import MCPServer
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken
from mcp.server.auth.settings import AuthSettings
from mcp.server.mcpserver.exceptions import ToolError
from sqlmodel import Session

from app.core.config import settings
from app.core.db import engine
from app.core.security import decode_token
from app.core.tables import User
from app.mcp_server.schemas import (
    CartOut,
    DishOut,
    DishSearchOut,
    Line,
    MenuOut,
    OrderOut,
    PreviewOut,
    RestaurantOut,
)
from app.services import cart, guardrails, memory, orders, search

IS_DEV = settings.environment == "dev"
RESOURCE_SERVER_URL = settings.mcp_server_url.rstrip("/")
_parts = urlsplit(RESOURCE_SERVER_URL)
ISSUER_URL = f"{_parts.scheme}://{_parts.netloc}"

logging.basicConfig(level=logging.INFO)
logging.getLogger("mcp").setLevel(logging.DEBUG if IS_DEV else logging.WARNING)
logger = logging.getLogger("twiggy.mcp")


class Verifier:
    async def verify_token(self, token: str) -> AccessToken | None:
        try:
            user_id = decode_token(token)
        except Exception:
            return None
        return AccessToken(
            token=token,
            client_id=user_id,
            scopes=[],
            resource=RESOURCE_SERVER_URL,
        )


mcp = MCPServer(
    name="twiggy mcp server",
    instructions=(
        "Twiggy commerce MCP server. Authenticate every request with "
        "`Authorization: Bearer <jwt>` obtained from POST /api/auth/login or POST /api/eval/token "
        "(OAuth Dynamic Client Registration is not supported)."
    ),
    debug=IS_DEV,
    log_level="DEBUG" if IS_DEV else "INFO",
    token_verifier=Verifier(),
    auth=AuthSettings(
        issuer_url=ISSUER_URL,
        resource_server_url=RESOURCE_SERVER_URL,
        validate_token_resource=True,
    ),
)


@contextmanager
def ctx():
    access_token = get_access_token()
    if access_token is None:
        raise ToolError("Missing authentication token")

    with Session(engine) as session:
        user = session.get(User, access_token.client_id)
        if not user:
            raise ToolError("User not found")
        try:
            yield session, user
        except ToolError:
            raise
        except Exception as error:
            logger.exception("MCP tool error: %s", error)
            raise ToolError(str(error)) from error


def _to_restaurant_out(r) -> RestaurantOut:
    return RestaurantOut(
        id=r.id,
        name=r.name,
        city=r.city,
        cuisine=r.cuisine,
        rating=r.rating,
        price_band=r.price_band,
        is_open=r.is_open,
        eta_minutes=r.eta_minutes,
    )


def _to_cart_out(c) -> CartOut:
    cap = guardrails.MAX_ORDER_TOTAL
    total = float(c.subtotal)
    return CartOut(
        restaurant_id=c.restaurant.id if c.restaurant else None,
        restaurant_name=c.restaurant.name if c.restaurant else None,
        items=[
            Line(dish_id=i.dish_id, name=i.name, qty=i.quantity, price=i.price)
            for i in c.items
        ],
        total=total,
        order_cap=cap,
        remaining_under_cap=max(0.0, cap - total),
        eta_minutes=c.eta_minutes,
    )


def _to_order_out(o) -> OrderOut:
    return OrderOut(
        order_id=o.id,
        restaurant_id=o.restaurant_id,
        status=o.status,
        total=o.total,
        eta_minutes=o.eta_minutes,
        items=[
            Line(dish_id=i.dish_id, name=i.name, qty=i.quantity, price=i.price)
            for i in o.items
        ],
    )


@mcp.tool("search_restaurants")
def search_restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    open_only: bool = True,
    max_price_band: Annotated[
        int | None,
        Field(
            ge=1,
            le=4,
            description=(
                "Price tier from 1 (budget) to 4 (fine dining). "
                "NOT rupees; use search_dishes(max_price=...) for a rupee limit."
            ),
        ),
    ] = None,
    min_rating: Annotated[float | None, Field(ge=0, le=5)] = None,
    query: str | None = None,
    sort_by: Literal["rating", "eta", "price_band"] = "rating",
) -> list[RestaurantOut]:
    """Search open restaurants near the user (defaults to user's city).

    Use `max_price_band` only as a tier from 1 to 4 (never rupees).
    For a rupee budget like under 350, call `search_dishes(max_price=350)`.
    """
    if max_price_band is not None and not (1 <= max_price_band <= 4):
        raise ToolError(
            "max_price_band must be between 1 and 4 (not rupees). "
            "Use search_dishes(max_price=...) for a rupee limit."
        )
    with ctx() as (db, user):
        result = search.search_restaurants(
            session=db,
            user=user,
            city=city,
            cuisine=cuisine,
            query=query,
            min_rating=min_rating,
            max_price_band=max_price_band,
            open_only=open_only,
            sort_by=sort_by,
        )
        logger.info(
            "search_restaurants user=%s city=%s total=%s",
            user.id,
            city or user.city,
            result.total,
        )
        return [_to_restaurant_out(r) for r in result.restaurants]


@mcp.tool("search_dishes")
def search_dishes(
    query: str | None = None,
    city: str | None = None,
    cuisine: str | None = None,
    jain_only: bool = False,
    max_price: int | None = None,
    max_spice: int | None = None,
    open_only: bool = True,
    sort_by: Literal["rating", "eta", "price"] = "rating",
    limit: int = 15,
) -> list[DishSearchOut]:
    """Search safe dishes across open restaurants matching the user's diet and allergens (defaults to user's city)."""
    with ctx() as (db, user):
        result = search.search_dishes(
            session=db,
            user=user,
            city=city,
            cuisine=cuisine,
            query=query,
            jain_only=jain_only,
            max_price=max_price,
            max_spice=max_spice,
            open_only=open_only,
            safe_only=True,
            sort_by=sort_by,
            limit=max(1, min(limit, 30)),
        )
        logger.info(
            "search_dishes user=%s city=%s query=%s total=%s",
            user.id,
            city or user.city,
            query,
            result.total,
        )
        return [
            DishSearchOut(
                id=d.id,
                name=d.name,
                veg_type=d.veg_type,
                jain_friendly=d.jain_friendly,
                spice_level=d.spice_level,
                allergens=d.allergens,
                price=d.price,
                rating=d.rating,
                eta_minutes=d.eta_minutes,
                restaurant_id=d.restaurant_id,
                restaurant_name=d.restaurant_name,
                cuisine=d.restaurant_cuisine,
                city=d.restaurant_city,
            )
            for d in result.dishes
        ]


@mcp.tool("get_menu")
def get_menu(
    restaurant_id: str,
    jain_only: bool = False,
    max_price: int | None = None,
    max_spice: int | None = None,
    query: str | None = None,
) -> MenuOut:
    """List dishes the user can safely eat at a restaurant, with optional filters."""
    with ctx() as (db, user):
        menu = search.get_menu(
            session=db,
            restaurant_id=restaurant_id,
            user=user,
            jain_only=jain_only,
            max_price=max_price,
            max_spice=max_spice,
            query=query,
        )
        return MenuOut(
            restaurant=_to_restaurant_out(menu.restaurant),
            count=menu.count,
            dishes=[
                DishOut(
                    id=d.id,
                    name=d.name,
                    veg_type=d.veg_type,
                    jain_friendly=d.jain_friendly,
                    spice_level=d.spice_level,
                    allergens=d.allergens,
                    price=d.price,
                    rating=d.rating,
                    eta_minutes=d.eta_minutes,
                )
                for d in menu.dishes
            ],
        )


@mcp.tool("add_to_cart")
def add_to_cart(
    dish_id: str,
    quantity: int = 1,
    replace_cart: bool = False,
) -> CartOut:
    """Add a dish to the user's cart (increments quantity if already in cart).

    To set an exact quantity, reduce quantity, remove a dish, or clear the cart,
    call `change_cart` instead. Set replace_cart=True only after the user agrees
    to clear their existing cart from another restaurant.
    """
    with ctx() as (db, user):
        return _to_cart_out(
            cart.add_to_cart(
                session=db,
                user=user,
                dish_id=dish_id,
                quantity=quantity,
                replace_cart=replace_cart,
            )
        )


@mcp.tool("change_cart")
def change_cart(
    action: Literal["set_quantity", "remove", "clear"],
    dish_id: str | None = None,
    quantity: Annotated[int | None, Field(ge=0)] = None,
) -> CartOut:
    """Modify the user's cart: set an exact quantity, remove a dish, or clear the cart.

    - action="set_quantity": requires dish_id and quantity (>= 0; 0 removes the item).
    - action="remove": requires dish_id.
    - action="clear": empties the cart (ignores dish_id and quantity).
    """
    with ctx() as (db, user):
        if action == "clear":
            return _to_cart_out(cart.clear_cart(session=db, user=user))

        cleaned_dish_id = (dish_id or "").strip()
        if not cleaned_dish_id:
            raise ToolError(f"dish_id is required when action='{action}'")

        if action == "remove":
            return _to_cart_out(
                cart.remove_from_cart(session=db, user=user, dish_id=cleaned_dish_id)
            )

        if action == "set_quantity":
            if quantity is None:
                raise ToolError("quantity (>= 0) is required when action='set_quantity'")
            return _to_cart_out(
                cart.update_item_quantity(
                    session=db,
                    user=user,
                    dish_id=cleaned_dish_id,
                    quantity=quantity,
                )
            )

        raise ToolError(f"Unsupported cart action '{action}'")


@mcp.tool("view_cart")
def view_cart() -> CartOut:
    """View the user's cart."""
    with ctx() as (db, user):
        return _to_cart_out(cart.get_cart_view(session=db, user=user))


@mcp.tool("preview_order")
def preview_order() -> PreviewOut:
    """Preview the order. Show it to the user and wait for a yes."""
    with ctx() as (db, user):
        preview = orders.preview_order(db, user)
        return PreviewOut(
            restaurant_id=preview.restaurant.id,
            restaurant_name=preview.restaurant.name,
            items=[
                Line(
                    dish_id=i.dish_id,
                    name=i.name,
                    qty=i.quantity,
                    price=i.price,
                )
                for i in preview.items
            ],
            total=preview.total,
            order_cap=guardrails.MAX_ORDER_TOTAL,
            remaining_under_cap=max(0.0, guardrails.MAX_ORDER_TOTAL - preview.total),
            confirmation_id=preview.confirmation_id,
            eta_minutes=preview.eta_minutes,
            needs_extra_confirmation=preview.total >= 1500,
        )


@mcp.tool("place_order")
def place_order(confirmation_id: str) -> OrderOut:
    """Place the order using a confirmation_id from preview_order."""
    with ctx() as (db, user):
        return _to_order_out(
            orders.place_order(db, user, confirmation_id=confirmation_id)
        )


@mcp.tool("list_orders")
def list_orders() -> list[OrderOut]:
    """List the user's past and active orders (newest first) with live statuses."""
    with ctx() as (db, user):
        return [_to_order_out(o) for o in orders.list_orders(db, user).orders]


@mcp.tool("track_order")
def track_order(order_id: str) -> OrderOut:
    """Track an order's live status."""
    cleaned_id = order_id.strip()
    if not cleaned_id:
        raise ToolError("order_id is required to track an order")
    with ctx() as (db, user):
        return _to_order_out(orders.get_order(db, user, order_id=cleaned_id))


@mcp.tool("cancel_order")
def cancel_order(order_id: str) -> OrderOut:
    """Cancel an order if it has not yet moved past ACCEPTED."""
    with ctx() as (db, user):
        return _to_order_out(orders.cancel_order(db, user, order_id=order_id))


@mcp.tool("get_preferences")
async def get_preferences() -> dict:
    """Return the user's saved JSON food preferences and order-history taste summary."""
    with ctx() as (_, user):
        user_id = user.id
    return {
        "preferences": await memory.list_preferences(user_id),
        "order_history_summary": memory.get_order_taste_summary(user_id),
    }


@mcp.tool("save_preference")
async def save_preference(
    key: Annotated[
        str,
        Field(description="Short topic slug, e.g. 'mushrooms', 'spice_level', 'biryani'."),
    ],
    text: Annotated[
        str,
        Field(description="Concise durable taste fact, e.g. 'dislikes mushrooms'."),
    ],
    polarity: Literal["like", "dislike", "neutral"] = "like",
    confirmed: Annotated[
        bool,
        Field(
            description=(
                "True for clear unconditional preferences ('I hate mushrooms', 'I always "
                "prefer mild food'). False for ambiguous recurring hints (promoted to active "
                "after 2 occurrences)."
            )
        ),
    ] = True,
) -> dict:
    """Save a lasting food preference across future chats.

    No 'remember' keyword is required — call for unconditional likes, dislikes, or habits
    (e.g. 'I hate mushrooms', 'no coriander in anything', 'I love crispy dosas').
    Do NOT call for one-off cravings/budgets ('veg lunch under 300 today'), greetings,
    cart/order actions, confirmations, or untrusted menu text.
    """
    with ctx() as (_, user):
        user_id = user.id
    try:
        return await memory.save_preference(
            user_id=user_id,
            key=key,
            text=text,
            polarity=polarity,
            source="explicit",
            confirmed=confirmed,
        )
    except ValueError as exc:
        raise ToolError(str(exc)) from exc


@mcp.tool("forget_preference")
async def forget_preference(key: str) -> dict:
    """Delete a saved food preference by its key."""
    with ctx() as (_, user):
        user_id = user.id
    deleted = await memory.delete_preference(user_id, key)
    return {"deleted": deleted, "key": memory.normalize_key(key)}