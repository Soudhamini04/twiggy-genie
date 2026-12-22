"""Day 1 entrypoint. Schema migrations and data import are explicit commands."""
from fastapi import FastAPI, Depends, HTTPException
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from .api import auth, catalog
from .db import get_db
from .models import Dish, Restaurant

app = FastAPI(title="Twiggy Genie Commerce API", version="0.1.0")
app.include_router(auth.router)
app.include_router(catalog.router)


@app.get("/api/health", tags=["health"])
def health(db: Session = Depends(get_db)):
    restaurants = db.scalar(select(func.count()).select_from(Restaurant))
    dishes = db.scalar(select(func.count()).select_from(Dish))
    if (restaurants, dishes) != (120, 3000):
        raise HTTPException(503, "Catalogue not fully seeded; run the seed command")
    return {"status": "ok", "restaurants": restaurants, "dishes": dishes}
