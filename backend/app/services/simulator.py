"""Simulated order status progression."""

from datetime import timezone

from sqlmodel import Session

from app.core.utils import now
from app.core.tables import Order

STAGES: list[tuple[int, str]] = [
    (0, "PLACED"),
    (1, "ACCEPTED"),
    (2, "PREPARING"),
    (4, "OUT_FOR_DELIVERY"),
    (6, "DELIVERED"),
]


def advance(order: Order, db: Session) -> Order:
    if order.status in ("CANCELLED", "DELIVERED"):
        return order

    created_at = order.created_at
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)

    mins = max(0.0, (now() - created_at).total_seconds() / 60)
    new_status = [status for start, status in STAGES if mins >= start][-1]

    if new_status != order.status:
        order.status = new_status
        db.add(order)
        db.commit()
        db.refresh(order)

    return order


def cancel(order: Order, db: Session) -> Order:
    if advance(order, db).status not in ("PLACED", "ACCEPTED"):
        raise ValueError(f"Cannot cancel an order that is {order.status}")

    order.status = "CANCELLED"
    db.add(order)
    db.commit()
    db.refresh(order)
    return order