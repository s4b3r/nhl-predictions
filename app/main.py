"""NHL Ennusteet — FastAPI-sovellus."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.config import Settings
from app.routers import api, pages, partials
from app.services.cache import Cache
from app.services.game_service import GameService
from app.services.nhl_client import NHLClient

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")

APP_DIR = Path(__file__).parent


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Käynnistä ja sulje palvelut."""
    settings = Settings()

    # Alusta palvelut
    cache = Cache(settings.nhl_cache_db)
    await cache.init()

    nhl_client = NHLClient(settings)
    game_service = GameService(nhl_client, cache, settings)

    # Templatet
    templates = Jinja2Templates(directory=str(APP_DIR / "templates"))

    # Tallenna sovelluksen tilaan
    app.state.settings = settings
    app.state.cache = cache
    app.state.nhl_client = nhl_client
    app.state.game_service = game_service
    app.state.templates = templates

    yield

    # Sulje
    await nhl_client.close()
    await cache.close()


app = FastAPI(
    title="NHL Ennusteet",
    description="NHL-tulosten ennustussovellus",
    version="0.1.0",
    lifespan=lifespan,
)

# Static files
app.mount("/static", StaticFiles(directory=str(APP_DIR / "static")), name="static")

# Reitittimet
app.include_router(pages.router)
app.include_router(partials.router)
app.include_router(api.router)


@app.get("/health")
async def health():
    return {"status": "ok"}
