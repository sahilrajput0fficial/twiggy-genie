from __future__ import annotations
from datetime import timedelta, timezone
from sqlmodel import Session, select

from app.core.tables import (
    Cart,
    CartItem,
    Confirmation,
    Dish,
    Order,
    OrderItem,
    Restaurant,
    User,
)
from app.core.utils import now
from app.schemas.orders import (
    OrderItemOut,
    OrderListResponse,
    OrderPreviewResponse,
    OrderResponse,
)
from app.services import simulator
from app.services.cart import get_cart_view
from app.services.guardrails import (
    check_dish_allowed,
    ensure_restaurant_open,
    ensure_within_order_cap,
)

CONFIRMATION_TTL = timedelta(minutes=10)
DEFAULT_ETA_MINUTES = 30


class OrderConflictError(ValueError):
    """Raised when a confirmation is already used or the cart changed after preview."""


def _as_utc(dt):
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def _validate_cart_for_checkout(session: Session, user: User):
    cart_view = get_cart_view(session, user)
    if not cart_view.items or cart_view.restaurant is None:
        raise ValueError("Your cart is empty")

    restaurant = session.get(Restaurant, cart_view.restaurant.id)
    if restaurant is None:
        raise LookupError(f"Restaurant '{cart_view.restaurant.id}' not found")
    ensure_restaurant_open(restaurant)

    dish_ids = [item.dish_id for item in cart_view.items]
    dishes = {
        d.id: d
        for d in session.exec(select(Dish).where(Dish.id.in_(dish_ids))).all()
    }
    for item in cart_view.items:
        dish = dishes.get(item.dish_id)
        if dish is None:
            raise LookupError(f"Dish '{item.dish_id}' not found")
        violations = check_dish_allowed(dish, user.diet, user.allergens)
        if violations:
            raise ValueError("; ".join(violations))

    ensure_within_order_cap(cart_view.subtotal)
    return cart_view, restaurant


def _build_order_response(session: Session, order: Order) -> OrderResponse:
    rows = list(
        session.exec(
            select(OrderItem)
            .where(OrderItem.order_id == order.id)
            .order_by(OrderItem.dish_id)
        ).all()
    )
    items = [
        OrderItemOut(
            dish_id=row.dish_id,
            name=row.name,
            price=row.price,
            quantity=row.quantity,
            line_total=row.price * row.quantity,
        )
        for row in rows
    ]
    return OrderResponse(
        id=order.id,
        restaurant_id=order.restaurant_id,
        confirmation_id=order.confirmation_id,
        status=order.status,
        total=order.total,
        eta_minutes=order.eta_minutes,
        created_at=order.created_at,
        items=items,
    )


def _get_user_order(session: Session, user: User, order_id: str) -> Order:
    order = session.get(Order, order_id)
    if order is None or order.user_id != user.id:
        raise LookupError(f"Order '{order_id}' not found")
    return order


def preview_order(session: Session, user: User) -> OrderPreviewResponse:
    cart_view, _ = _validate_cart_for_checkout(session, user)
    expires_at = now() + CONFIRMATION_TTL
    total = float(cart_view.subtotal)

    confirmation = Confirmation(
        user_id=user.id,
        cart_hash=cart_view.cart_hash,
        total=total,
        expires_at=expires_at,
    )
    session.add(confirmation)
    session.commit()
    session.refresh(confirmation)

    return OrderPreviewResponse(
        confirmation_id=confirmation.id,
        restaurant=cart_view.restaurant,
        items=cart_view.items,
        item_count=cart_view.item_count,
        subtotal=cart_view.subtotal,
        total=total,
        eta_minutes=cart_view.eta_minutes or DEFAULT_ETA_MINUTES,
        cart_hash=cart_view.cart_hash,
        expires_at=confirmation.expires_at,
    )


def place_order(
    session: Session,
    user: User,
    confirmation_id: str,
) -> OrderResponse:
    confirmation = session.get(Confirmation, confirmation_id)
    if confirmation is None or confirmation.user_id != user.id:
        raise LookupError(f"Confirmation '{confirmation_id}' not found")

    if confirmation.used_at is not None:
        raise OrderConflictError("Confirmation has already been used")

    if _as_utc(confirmation.expires_at) < now():
        raise ValueError("Confirmation has expired; please preview your order again")

    cart_view, restaurant = _validate_cart_for_checkout(session, user)
    if cart_view.cart_hash != confirmation.cart_hash:
        raise OrderConflictError(
            "Cart changed after preview; please preview your order again"
        )

    confirmation.used_at = now()
    session.add(confirmation)

    order = Order(
        user_id=user.id,
        restaurant_id=restaurant.id,
        confirmation_id=confirmation.id,
        status="PLACED",
        total=float(cart_view.subtotal),
        eta_minutes=cart_view.eta_minutes or DEFAULT_ETA_MINUTES,
    )
    session.add(order)
    session.flush()

    for item in cart_view.items:
        session.add(
            OrderItem(
                order_id=order.id,
                dish_id=item.dish_id,
                name=item.name,
                price=float(item.price),
                quantity=item.quantity,
            )
        )

    # Clear cart atomically in the same transaction as order creation
    cart = session.exec(select(Cart).where(Cart.user_id == user.id)).first()
    if cart is not None:
        for ci in session.exec(
            select(CartItem).where(CartItem.cart_id == cart.id)
        ).all():
            session.delete(ci)
        cart.restaurant_id = None
        session.add(cart)

    session.commit()
    session.refresh(order)
    return _build_order_response(session, order)


def list_orders(session: Session, user: User) -> OrderListResponse:
    orders = list(
        session.exec(
            select(Order)
            .where(Order.user_id == user.id)
            .order_by(Order.created_at.desc())
        ).all()
    )
    responses = [
        _build_order_response(session, simulator.advance(order, session))
        for order in orders
    ]
    return OrderListResponse(count=len(responses), orders=responses)


def get_order(session: Session, user: User, order_id: str) -> OrderResponse:
    order = _get_user_order(session, user, order_id)
    order = simulator.advance(order, session)
    return _build_order_response(session, order)


def cancel_order(session: Session, user: User, order_id: str) -> OrderResponse:
    order = _get_user_order(session, user, order_id)
    order = simulator.cancel(order, session)
    return _build_order_response(session, order)



def track_order(session : Session , user : User , order_id : str) -> OrderResponse:
    order = _get_user_order(session, user, order_id)
    order = simulator.advance(order, session)
    return _build_order_response(session, order)


# webhook