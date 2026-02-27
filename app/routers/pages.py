"""HTML-sivureitit."""

from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

router = APIRouter()


@router.get("/", response_class=HTMLResponse)
async def index(request: Request, d: str | None = None):
    """Pääsivu — päivän ottelut ja ennusteet."""
    game_service = request.app.state.game_service

    if d:
        try:
            game_date = date.fromisoformat(d)
        except ValueError:
            game_date = date.today()
    else:
        game_date = date.today()

    predictions = await game_service.get_predictions(game_date)

    prev_date = (game_date - timedelta(days=1)).isoformat()
    next_date = (game_date + timedelta(days=1)).isoformat()

    return request.app.state.templates.TemplateResponse(
        "index.html",
        {
            "request": request,
            "predictions": predictions,
            "game_date": game_date,
            "prev_date": prev_date,
            "next_date": next_date,
            "today": date.today().isoformat(),
        },
    )


@router.get("/standings", response_class=HTMLResponse)
async def standings(request: Request):
    """Sarjataulukkosivu."""
    game_service = request.app.state.game_service
    entries = await game_service.get_standings()

    # Ryhmittele divisioonittain
    divisions: dict[str, list] = {}
    for e in entries:
        div_name = e.division or "Muu"
        divisions.setdefault(div_name, []).append(e)

    return request.app.state.templates.TemplateResponse(
        "standings.html",
        {
            "request": request,
            "divisions": divisions,
        },
    )


@router.get("/about", response_class=HTMLResponse)
async def about(request: Request):
    """Tietoa-sivu — mallin selitys."""
    return request.app.state.templates.TemplateResponse(
        "about.html", {"request": request}
    )
