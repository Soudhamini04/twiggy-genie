"""REST adapters: authenticate first, then call shared services."""
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..db import get_db
from ..models import User, Order
from ..security import current_user
from ..commerce_schemas import (
    SearchInput, SearchOutput, CartMutation, CartOutput, Constraints,
    PreviewOutput, PlaceInput, PlaceOutput, OrderOutput,
)
from ..services.commerce import search_restaurants, mutate_cart, view_cart
from ..services.checkout import preview_order, place_order
from ..services.simulator import track_order, cancel_order, order_dto

router = APIRouter(prefix="/api", tags=["commerce"])


@router.post("/catalog/search", response_model=SearchOutput)
def search(body: SearchInput, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return search_restaurants(db, user.id, body)


@router.get("/cart", response_model=CartOutput)
def cart(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return view_cart(db, user.id)


@router.post("/cart/items", response_model=CartOutput)
def update_cart(body: CartMutation, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return mutate_cart(db, user.id, body)


@router.post("/orders/preview", response_model=PreviewOutput)
def preview(body: Constraints | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return preview_order(db, user.id, body)


@router.post("/orders/place", response_model=PlaceOutput)
def place(body: PlaceInput, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return place_order(db, user.id, body.confirmation_id)


@router.get("/orders", response_model=list[OrderOutput])
def orders(user: User = Depends(current_user), db: Session = Depends(get_db)):
    # Independent persisted history; never trust agent narration that an order exists.
    rows = db.scalars(select(Order).where(Order.user_id == user.id)
                      .order_by(Order.placed_at.desc()).limit(50)).all()
    return [order_dto(db, row) for row in rows]


@router.get("/orders/{order_id}", response_model=OrderOutput)
def track(order_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return track_order(db, user.id, order_id)


@router.post("/orders/{order_id}/cancel", response_model=OrderOutput)
def cancel(order_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return cancel_order(db, user.id, order_id)
