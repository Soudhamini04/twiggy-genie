"""Seed a fresh deployment DB; skip unchanged catalogue on restart."""
from sqlalchemy import select, func
from app.db import SessionLocal
from app.models import Restaurant, Dish
from scripts.seed import seed


def main():
    with SessionLocal() as db:
        counts = (db.scalar(select(func.count()).select_from(Restaurant)),
                  db.scalar(select(func.count()).select_from(Dish)))
        if counts == (0, 0):
            seed(db)
            print("Seeded fresh catalogue", flush=True)
        elif counts == (120, 3000):
            print("Catalogue already present; skipping seed", flush=True)
        else:
            raise RuntimeError("Partial catalogue: inspect database before reseeding")


if __name__ == "__main__":
    main()
