"""HTMX-osareitit — palauttavat HTML-fragmentteja."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

router = APIRouter(prefix="/partials")


@router.get("/games", response_class=HTMLResponse)
async def games_partial(request: Request, d: str | None = None):
    """Palauta ottelulista HTML-fragmenttina (HTMX)."""
    game_service = request.app.state.game_service

    if d:
        try:
            game_date = date.fromisoformat(d)
        except ValueError:
            game_date = date.today()
    else:
        game_date = date.today()

    predictions = await game_service.get_predictions(game_date)

    return request.app.state.templates.TemplateResponse(
        "partials/game_list.html",
        {
            "request": request,
            "predictions": predictions,
            "game_date": game_date,
        },
    )
