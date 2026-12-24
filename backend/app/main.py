"""FastAPI REST and remote official MCP on a single HTTP origin."""
from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path
import os
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from .api import auth, catalog, commerce, chat
from .agent.orchestrator import Agent
from .rate_limit import RateLimits
from .services.commerce import CommerceError
from .db import get_db, SessionLocal
from .models import Dish, Restaurant
from .mcp_tools.server import create_mcp


def create_app(session_factory=SessionLocal, *, mcp_url=None, provider=None):
    mcp = create_mcp(session_factory)
    mcp_http = mcp.streamable_http_app()

    @asynccontextmanager
    async def lifespan(_app):
        # The official SDK's task group is needed for Streamable HTTP.
        async with mcp.session_manager.run():
            yield

    app = FastAPI(title="Twiggy Genie Commerce API", version="0.5.0", lifespan=lifespan)
    app.state.agent = Agent(mcp_url or os.getenv("MCP_INTERNAL_URL", f"http://127.0.0.1:{os.getenv('PORT', '8000')}/mcp"), provider)
    if os.getenv("PUBLIC_RATE_LIMITS") == "1":
        limits = RateLimits()
        app.middleware("http")(limits.middleware)
    app.include_router(auth.router)
    app.include_router(catalog.router)
    app.include_router(commerce.router)
    app.include_router(chat.router)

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

    frontend = Path(__file__).resolve().parents[2] / "frontend"
    app.mount("/assets", StaticFiles(directory=frontend / "assets"), name="assets")

    @app.get("/", include_in_schema=False)
    def web():
        return FileResponse(frontend / "index.html", headers={"Cache-Control": "no-cache",
            "Content-Security-Policy": "default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self' data:; connect-src 'self'; font-src 'self'; base-uri 'self'; frame-ancestors 'none'"})

    # Register after REST routes. SDK serves the exact path /mcp, no redirect.
    app.mount("/", mcp_http, name="mcp")
    return app


app = create_app()
