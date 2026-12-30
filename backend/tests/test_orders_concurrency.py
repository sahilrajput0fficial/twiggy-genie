"""Integration test proving atomic conditional UPDATE prevents double orders.

Fires two threads at the exact same instant using threading.Barrier(2) with the
same confirmation_id and asserts:
  - Exactly 1 call succeeds
  - Exactly 1 call raises OrderConflictError (HTTP 409)
  - Exactly 1 Order row exists in PostgreSQL

Cleanly skips if PostgreSQL is unreachable (e.g. offline CI sandbox).
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import threading

import pytest
from sqlalchemy import text
from sqlmodel import Session, select

from app.core.db import engine
from app.core.tables import (
    Cart,
    CartItem,
    Confirmation,
    Dish,
    Order,
    Restaurant,
    User,
)
from app.core.utils import now, uid
from app.services.cart import get_cart_view
from app.services.orders import OrderConflictError, place_order


def _postgres_is_reachable() -> bool:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


@pytest.mark.skipif(
    not _postgres_is_reachable(),
    reason="PostgreSQL database is not reachable from this environment",
)
def test_concurrent_place_order_allows_only_one_winner() -> None:
    # Arrange: create isolated temporary test records
    user_id = f"test_u_{uid()}"
    rest_id = f"test_r_{uid()}"
    dish_id = f"test_d_{uid()}"
    cart_id = f"test_c_{uid()}"
    conf_id = f"test_cf_{uid()}"

    with Session(engine) as session:
        user = User(
            id=user_id,
            email=f"{user_id}@example.com",
            password_hash="not-used-in-service-test",
            city="Mumbai",
            diet="veg",
            allergens=[],
            budget=1000,
        )
        rest = Restaurant(
            id=rest_id,
            name="Concurrency Test Kitchen",
            city="Mumbai",
            cuisine="Indian",
            description="Test restaurant",
            lat=19.076,
            lng=72.8777,
            rating=4.5,
            open_hours="00:00-23:59",
            is_open=True,
            price_band=2,
        )
        dish = Dish(
            id=dish_id,
            restaurant_id=rest_id,
            name="Test Dal",
            veg_type="veg",
            jain_friendly=True,
            spice_level=1,
            allergens=[],
            price=200,
            prep_minutes=10,
            rating=4.5,
        )
        cart = Cart(id=cart_id, user_id=user_id, restaurant_id=rest_id)
        cart_item = CartItem(cart_id=cart_id, dish_id=dish_id, quantity=1)
        # Flush parent rows before child rows: SQLAlchemy only auto-orders
        # INSERTs for ORM relationship() links, not raw foreign-key ID strings.
        session.add_all([user, rest])
        session.flush()
        session.add_all([dish, cart])
        session.flush()
        session.add(cart_item)
        session.commit()

        cart_view = get_cart_view(session, user)
        conf = Confirmation(
            id=conf_id,
            user_id=user_id,
            cart_hash=cart_view.cart_hash,
            total=float(cart_view.subtotal),
            expires_at=now() + timedelta(minutes=10),
        )
        session.add(conf)
        session.commit()

    barrier = threading.Barrier(2)

    def attempt_place(_: int) -> str:
        with Session(engine) as worker_session:
            worker_user = worker_session.get(User, user_id)
            assert worker_user is not None
            # Wait until BOTH threads are ready so they hit UPDATE simultaneously
            barrier.wait(timeout=5)
            try:
                order = place_order(worker_session, worker_user, conf_id)
                return f"ok:{order.id}"
            except OrderConflictError:
                return "conflict"

    try:
        # Act: launch 2 simultaneous place_order calls
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(attempt_place, [0, 1]))

        # Assert: exactly 1 winner and 1 clean 409 conflict
        assert sorted(results)[0] == "conflict"
        assert sum(r.startswith("ok:") for r in results) == 1
        assert results.count("conflict") == 1

        with Session(engine) as check_session:
            orders = check_session.exec(
                select(Order).where(Order.confirmation_id == conf_id)
            ).all()
            assert len(orders) == 1
    finally:
        # Clean up all temporary test rows (respecting FK order)
        with Session(engine) as cleanup:
            for order in cleanup.exec(
                select(Order).where(Order.user_id == user_id)
            ).all():
                cleanup.delete(order)
            cleanup.commit()
            for row in [
                cleanup.get(Confirmation, conf_id),
                cleanup.get(Cart, cart_id),
                cleanup.get(Dish, dish_id),
                cleanup.get(Restaurant, rest_id),
                cleanup.get(User, user_id),
            ]:
                if row is not None:
                    cleanup.delete(row)
            cleanup.commit()
