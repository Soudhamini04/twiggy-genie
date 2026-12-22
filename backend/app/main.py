"""Commerce entrypoint. Schema migrations and data import are explicit commands."""
from fastapi import FastAPI, Depends, HTTPException, Request
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from fastapi.responses import JSONResponse
from .api import auth, catalog, commerce
from .services.commerce import CommerceError
from .db import get_db
from .models import Dish, Restaurant

app = FastAPI(title="Twiggy Genie Commerce API", version="0.2.0")
app.include_router(auth.router)
app.include_router(catalog.router)
app.include_router(commerce.router)


@app.exception_handler(CommerceError)
async def commerce_error(_request: Request, exc: CommerceError):
    return JSONResponse(status_code=exc.status, content={
        "code": exc.code, "detail": exc.message, "reasons": exc.reasons,
    })


@app.get("/api/health", tags=["health"])
def health(db: Session = Depends(get_db)):
    restaurants = db.scalar(select(func.count()).select_from(Restaurant))
    dishes = db.scalar(select(func.count()).select_from(Dish))
    if (restaurants, dishes) != (120, 3000):
        raise HTTPException(503, "Catalogue not fully seeded; run the seed command")
    return {"status": "ok", "restaurants": restaurants, "dishes": dishes}
