"""FastAPI REST and remote official MCP on a single HTTP origin."""
from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from .api import auth, catalog, commerce
from .services.commerce import CommerceError
from .db import get_db, SessionLocal
from .models import Dish, Restaurant
from .mcp_tools.server import create_mcp


def create_app(session_factory=SessionLocal):
    mcp = create_mcp(session_factory)
    mcp_http = mcp.streamable_http_app()

    @asynccontextmanager
    async def lifespan(_app):
        # The official SDK's task group is needed for Streamable HTTP.
        async with mcp.session_manager.run():
            yield

    app = FastAPI(title="Twiggy Genie Commerce API", version="0.3.0", lifespan=lifespan)
    app.include_router(auth.router)
    app.include_router(catalog.router)
    app.include_router(commerce.router)

    if session_factory is not SessionLocal:
        def scoped_db():
            with session_factory() as db:
                yield db
        app.dependency_overrides[get_db] = scoped_db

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

    # Register after REST routes. SDK serves the exact path /mcp, no redirect.
    app.mount("/", mcp_http, name="mcp")
    return app


app = create_app()
