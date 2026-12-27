"""Cart management business logic."""

from __future__ import annotations

import hashlib
import json

from sqlmodel import Session, select

from app.core.tables import Cart, CartItem, Dish, Restaurant, User
from app.schemas.cart import CartItemOut, CartResponse, CartRestaurantOut
from app.services.guardrails import (
    MAX_ORDER_TOTAL,
    check_dish_allowed,
    ensure_restaurant_open,
    ensure_within_order_cap,
    sanitize_restaurant_description,
)
from app.services.search import estimate_eta_minutes


class CartConflictError(ValueError):
    """Raised when adding a dish conflicts with the active cart restaurant."""


def get_or_create_cart(session: Session, user: User) -> Cart:
    cart = session.exec(select(Cart).where(Cart.user_id == user.id)).first()
    if cart is None:
        cart = Cart(user_id=user.id, restaurant_id=None)
        session.add(cart)
        session.commit()
        session.refresh(cart)
    return cart


def compute_cart_hash(
    restaurant_id: str | None,
    items: list[CartItemOut],
) -> str:
    canonical = {
        "restaurant_id": restaurant_id,
        "items": sorted(
            [
                {
                    "dish_id": item.dish_id,
                    "quantity": item.quantity,
                    "price": item.price,
                }
                for item in items
            ],
            key=lambda x: x["dish_id"],
        ),
    }
    payload = json.dumps(canonical, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def get_cart_view(session: Session, user: User) -> CartResponse:
    cart = get_or_create_cart(session, user)
    cart_items = list(
        session.exec(
            select(CartItem)
            .where(CartItem.cart_id == cart.id)
            .order_by(CartItem.dish_id)
        ).all()
    )

    if not cart_items:
        if cart.restaurant_id is not None:
            cart.restaurant_id = None
            session.add(cart)
            session.commit()
        return CartResponse(
            cart_id=cart.id,
            max_order_total=MAX_ORDER_TOTAL,
            cart_hash=compute_cart_hash(None, []),
        )

    restaurant = (
        session.get(Restaurant, cart.restaurant_id) if cart.restaurant_id else None
    )
    dish_ids = [ci.dish_id for ci in cart_items]
    dishes = {
        d.id: d
        for d in session.exec(select(Dish).where(Dish.id.in_(dish_ids))).all()
    }

    items: list[CartItemOut] = []
    subtotal = 0
    item_count = 0
    max_prep = 0

    for ci in cart_items:
        dish = dishes.get(ci.dish_id)
        if dish is None:
            continue
        line_total = dish.price * ci.quantity
        subtotal += line_total
        item_count += ci.quantity
        max_prep = max(max_prep, dish.prep_minutes)
        items.append(
            CartItemOut(
                dish_id=dish.id,
                name=dish.name,
                veg_type=dish.veg_type,
                jain_friendly=dish.jain_friendly,
                allergens=list(dish.allergens or []),
                price=dish.price,
                quantity=ci.quantity,
                line_total=line_total,
                prep_minutes=dish.prep_minutes,
            )
        )

    eta_minutes = None
    restaurant_info = None
    if restaurant is not None:
        eta_minutes = estimate_eta_minutes(
            max_prep,
            restaurant.lat,
            restaurant.lng,
            user.lat,
            user.lng,
        )
        restaurant_info = CartRestaurantOut(
            id=restaurant.id,
            name=restaurant.name,
            city=restaurant.city,
            cuisine=restaurant.cuisine,
            description=sanitize_restaurant_description(restaurant.description),
            is_open=restaurant.is_open,
        )

    return CartResponse(
        cart_id=cart.id,
        restaurant=restaurant_info,
        items=items,
        item_count=item_count,
        subtotal=subtotal,
        max_order_total=MAX_ORDER_TOTAL,
        eta_minutes=eta_minutes,
        cart_hash=compute_cart_hash(cart.restaurant_id, items),
    )


def _current_subtotal(session: Session, cart: Cart) -> int:
    cart_items = list(
        session.exec(select(CartItem).where(CartItem.cart_id == cart.id)).all()
    )
    if not cart_items:
        return 0
    dish_ids = [ci.dish_id for ci in cart_items]
    dishes = {
        d.id: d.price
        for d in session.exec(select(Dish).where(Dish.id.in_(dish_ids))).all()
    }
    return sum(dishes.get(ci.dish_id, 0) * ci.quantity for ci in cart_items)


def _clear_cart_items(session: Session, cart: Cart) -> None:
    existing_items = list(
        session.exec(select(CartItem).where(CartItem.cart_id == cart.id)).all()
    )
    for item in existing_items:
        session.delete(item)
    cart.restaurant_id = None
    session.add(cart)


def add_to_cart(
    session: Session,
    user: User,
    dish_id: str,
    quantity: int = 1,
    replace_cart: bool = False,
) -> CartResponse:
    if quantity < 1:
        raise ValueError("Quantity must be at least 1")

    dish = session.get(Dish, dish_id)
    if dish is None:
        raise LookupError(f"Dish '{dish_id}' not found")

    restaurant = session.get(Restaurant, dish.restaurant_id)
    if restaurant is None:
        raise LookupError(f"Restaurant '{dish.restaurant_id}' not found")

    ensure_restaurant_open(restaurant)

    violations = check_dish_allowed(dish, user.diet, user.allergens)
    if violations:
        raise ValueError("; ".join(violations))

    cart = get_or_create_cart(session, user)

    if cart.restaurant_id and cart.restaurant_id != restaurant.id:
        if not replace_cart:
            raise CartConflictError(
                f"Cart already contains items from restaurant '{cart.restaurant_id}'. "
                "Clear your cart or pass replace_cart=True to switch restaurants."
            )
        _clear_cart_items(session, cart)
        session.flush()

    existing_item = session.exec(
        select(CartItem).where(
            CartItem.cart_id == cart.id,
            CartItem.dish_id == dish.id,
        )
    ).first()

    projected_total = _current_subtotal(session, cart) + (dish.price * quantity)
    ensure_within_order_cap(projected_total)

    cart.restaurant_id = restaurant.id
    session.add(cart)

    if existing_item is not None:
        existing_item.quantity += quantity
        session.add(existing_item)
    else:
        session.add(CartItem(cart_id=cart.id, dish_id=dish.id, quantity=quantity))

    session.commit()
    return get_cart_view(session, user)


def update_item_quantity(
    session: Session,
    user: User,
    dish_id: str,
    quantity: int,
) -> CartResponse:
    if quantity < 0:
        raise ValueError("Quantity cannot be negative")

    cart = get_or_create_cart(session, user)
    existing_item = session.exec(
        select(CartItem).where(
            CartItem.cart_id == cart.id,
            CartItem.dish_id == dish_id,
        )
    ).first()
    if existing_item is None:
        raise LookupError(f"Dish '{dish_id}' is not in your cart")

    if quantity == 0:
        session.delete(existing_item)
        session.flush()
        remaining = session.exec(
            select(CartItem).where(CartItem.cart_id == cart.id)
        ).first()
        if remaining is None:
            cart.restaurant_id = None
            session.add(cart)
        session.commit()
        return get_cart_view(session, user)

    dish = session.get(Dish, dish_id)
    if dish is None:
        raise LookupError(f"Dish '{dish_id}' not found")

    delta = quantity - existing_item.quantity
    projected_total = _current_subtotal(session, cart) + (delta * dish.price)
    ensure_within_order_cap(projected_total)

    existing_item.quantity = quantity
    session.add(existing_item)
    session.commit()
    return get_cart_view(session, user)


def remove_from_cart(session: Session, user: User, dish_id: str) -> CartResponse:
    return update_item_quantity(session, user, dish_id, 0)


def clear_cart(session: Session, user: User) -> CartResponse:
    cart = get_or_create_cart(session, user)
    _clear_cart_items(session, cart)
    session.commit()
    return get_cart_view(session, user)
