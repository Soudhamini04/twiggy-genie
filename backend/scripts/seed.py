"""Validate the dataset's identifiers then import in one transaction."""
import json
from collections import Counter
from pathlib import Path
from sqlalchemy import select, func, insert

from app.db import SessionLocal
from app.models import Restaurant, Dish

DATA = Path(__file__).resolve().parents[2] / "data"


def read_catalogue():
    restaurants = json.loads((DATA / "restaurants.json").read_text())
    dishes = json.loads((DATA / "dishes.json").read_text())
    restaurant_ids = {r["id"] for r in restaurants}
    expected_ids = {f"R{i:03d}" for i in range(1, 121)}
    dish_ids = {d["id"] for d in dishes}
    if len(restaurants) != 120 or restaurant_ids != expected_ids:
        raise ValueError("Restaurant IDs/count do not match v1")
    if len(dishes) != 3000 or dish_ids != {f"D{i:04d}" for i in range(1, 3001)}:
        raise ValueError("Dish IDs/count do not match v1")
    if Counter(d["restaurant_id"] for d in dishes) != Counter({i: 25 for i in restaurant_ids}):
        raise ValueError("Invalid restaurant references or menu counts")
    return restaurants, dishes


def seed(db):
    restaurants, dishes = read_catalogue()
    # Bulk insert on an empty database to avoid thousands of remote round trips.
    if (db.scalar(select(func.count()).select_from(Restaurant)) == 0 and
            db.scalar(select(func.count()).select_from(Dish)) == 0):
        db.execute(insert(Restaurant), restaurants)
        db.execute(insert(Dish), [{**{k:v for k,v in row.items() if k != "price"},
                                  "price_paise":row["price"] * 100} for row in dishes])
        db.commit()
        return
    for row in restaurants:
        db.merge(Restaurant(**row))
    db.flush()  # Parents must exist before inserting dishes.
    for row in dishes:
        values = {key: value for key, value in row.items() if key != "price"}
        db.merge(Dish(**values, price_paise=row["price"] * 100))
    db.commit()


def main():
    with SessionLocal() as db:
        seed(db)
        restaurants = db.scalar(select(func.count()).select_from(Restaurant))
        dishes = db.scalar(select(func.count()).select_from(Dish))
        print(f"Seeded database: {restaurants} restaurants, {dishes} dishes")


if __name__ == "__main__":
    main()
