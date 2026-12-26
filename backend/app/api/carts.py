from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.models import User
from app.db.session import get_db
from app.dependencies import get_current_user
from app.schemas.cart import CartAddItemRequest, CartOut, CartUpdateItemRequest
from app.services.cart_service import (
    add_item_to_cart,
    clear_cart,
    remove_item_from_cart,
    update_item_quantity,
    view_cart,
)

router = APIRouter(prefix="/api/carts", tags=["carts"])


@router.get("/me", response_model=CartOut)
def get_my_cart(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartOut:
    """View the authenticated user's active cart."""
    return view_cart(db, current_user)


@router.post("/me/items", response_model=CartOut)
def add_cart_item(
    payload: CartAddItemRequest,
    replace_cart: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartOut:
    """Add a dish to the authenticated user's active cart."""
    return add_item_to_cart(
        db,
        current_user,
        dish_id=payload.dish_id,
        quantity=payload.quantity,
        replace_cart=replace_cart,
    )


@router.patch("/me/items/{dish_id}", response_model=CartOut)
def update_cart_item(
    dish_id: str,
    payload: CartUpdateItemRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartOut:
    """Set quantity for a dish in the active cart (0 removes it)."""
    return update_item_quantity(db, current_user, dish_id=dish_id, quantity=payload.quantity)


@router.delete("/me/items/{dish_id}", response_model=CartOut)
def delete_cart_item(
    dish_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartOut:
    """Remove a dish from the active cart."""
    return remove_item_from_cart(db, current_user, dish_id=dish_id)


@router.delete("/me", response_model=CartOut)
def clear_my_cart(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartOut:
    """Clear all items from the active cart."""
    return clear_cart(db, current_user)
