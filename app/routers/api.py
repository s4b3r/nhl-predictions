"""JSON API -reitit."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Request

router = APIRouter(prefix="/api/v1")


@router.get("/games")
async def api_games(request: Request, d: str | None = None):
    """JSON: päivän ottelut ja ennusteet."""
    game_service = request.app.state.game_service

    if d:
        try:
            game_date = date.fromisoformat(d)
        except ValueError:
            game_date = date.today()
    else:
        game_date = date.today()

    predictions = await game_service.get_predictions(game_date)

    return [
        {
            "game_id": p.game.game_id,
            "date": p.game.date,
            "start_time": p.game.start_time,
            "home_team": p.game.home_team,
            "home_team_abbrev": p.game.home_team_abbrev,
            "away_team": p.game.away_team,
            "away_team_abbrev": p.game.away_team_abbrev,
            "venue": p.game.venue,
            "game_state": p.game.game_state,
            "prediction": {
                "home_win_prob": p.home_win_prob,
                "away_win_prob": p.away_win_prob,
                "predicted_total_goals": p.predicted_total_goals,
                "over_5_prob": p.over_5_prob,
                "under_5_prob": p.under_5_prob,
                "predicted_home_goals": p.predicted_home_goals,
                "predicted_away_goals": p.predicted_away_goals,
                "confidence": p.confidence,
                "factors": p.factors,
            },
        }
        for p in predictions
    ]


@router.get("/standings")
async def api_standings(request: Request):
    """JSON: sarjataulukko."""
    game_service = request.app.state.game_service
    entries = await game_service.get_standings()
    return [e.__dict__ for e in entries]
