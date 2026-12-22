"""Day 1 catalogue read: data only, no free-text descriptions in response."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Dish, Restaurant, User
from ..schemas import DishOutput, MenuOutput, RestaurantOutput
from ..security import current_user

router = APIRouter(prefix="/api/catalog", tags=["catalogue"])


@router.get("/restaurants/{restaurant_id}/menu", response_model=MenuOutput)
def menu(restaurant_id: str, db: Session = Depends(get_db),
         _user: User = Depends(current_user)):
    r = db.get(Restaurant, restaurant_id)
    if r is None:
        raise HTTPException(404, "Restaurant not found")
    dishes = db.scalars(select(Dish).where(Dish.restaurant_id == r.id).order_by(Dish.id)).all()
    return MenuOutput(
        restaurant=RestaurantOutput(id=r.id, name=r.name, city=r.city, cuisine=r.cuisine,
                                    rating=r.rating, is_open=r.is_open, open_hours=r.open_hours),
        dishes=[DishOutput(id=d.id, restaurant_id=d.restaurant_id, name=d.name,
                           veg_type=d.veg_type, jain_friendly=d.jain_friendly,
                           spice_level=d.spice_level, allergens=d.allergens,
                           price=d.price_paise / 100, prep_minutes=d.prep_minutes,
                           rating=d.rating) for d in dishes],
    )
