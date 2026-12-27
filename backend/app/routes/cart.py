"""Cart routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session

from app.services.auth import current_user
from app.core.db import get_db
from app.core.tables import User
from app.schemas.cart import (
    AddCartItemRequest,
    CartResponse,
    UpdateCartItemRequest,
)
from app.services.cart import (
    CartConflictError,
    add_to_cart,
    clear_cart,
    get_cart_view,
    remove_from_cart,
    update_item_quantity,
)

router = APIRouter(prefix="/cart", tags=["cart"])


@router.get("", response_model=CartResponse)
def get_cart(
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
) -> CartResponse:
    return get_cart_view(session, user)


@router.post("/items", response_model=CartResponse)
def add_item(
    body: AddCartItemRequest,
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
) -> CartResponse:
    try:
        return add_to_cart(
            session,
            user,
            dish_id=body.dish_id,
            quantity=body.quantity,
            replace_cart=body.replace_cart,
        )
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except CartConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.patch("/items/{dish_id}", response_model=CartResponse)
def update_item(
    dish_id: str,
    body: UpdateCartItemRequest,
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
) -> CartResponse:
    try:
        return update_item_quantity(
            session,
            user,
            dish_id=dish_id,
            quantity=body.quantity,
        )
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


@router.delete("/items/{dish_id}", response_model=CartResponse)
def delete_item(
    dish_id: str,
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
) -> CartResponse:
    try:
        return remove_from_cart(session, user, dish_id=dish_id)
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@router.delete("", response_model=CartResponse)
def empty_cart(
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
) -> CartResponse:
    return clear_cart(session, user)
