from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session

from app.core.db import get_db
from app.core.tables import User
from app.schemas.orders import (
    OrderListResponse,
    OrderPreviewResponse,
    OrderResponse,
    PlaceOrderRequest,
)
from app.services.auth import current_user
from app.services.orders import (
    OrderConflictError,
    cancel_order,
    get_order,
    list_orders,
    place_order,
    preview_order,
)

router = APIRouter(prefix="/orders", tags=["orders"])


@router.post("/preview", response_model=OrderPreviewResponse)
def preview(
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
) -> OrderPreviewResponse:
    try:
        return preview_order(session, user)
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.post("", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
def create_order(
    body: PlaceOrderRequest,
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
) -> OrderResponse:
    try:
        return place_order(session, user, confirmation_id=body.confirmation_id)
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except OrderConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.get("", response_model=OrderListResponse)
def get_orders(
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
) -> OrderListResponse:
    return list_orders(session, user)


@router.get("/{order_id}", response_model=OrderResponse)
def track_order(
    order_id: str,
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
) -> OrderResponse:
    try:
        return get_order(session, user, order_id=order_id)
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@router.post("/{order_id}/cancel", response_model=OrderResponse)
def cancel_user_order(
    order_id: str,
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
) -> OrderResponse:
    try:
        return cancel_order(session, user, order_id=order_id)
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
