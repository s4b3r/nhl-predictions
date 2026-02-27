"""Game service — orkestroi NHL-datan haun, välimuistauksen ja ennustuksen."""

from __future__ import annotations

import json
import logging
from datetime import date

from app.config import Settings
from app.models.game import Game, GamePrediction, StandingsEntry, TeamStats
from app.services.cache import Cache
from app.services.nhl_client import NHLClient
from app.services.prediction import predict_game

logger = logging.getLogger(__name__)


class GameService:
    """Yhdistää NHL-datan haun, välimuistauksen ja ennustamisen."""

    def __init__(self, nhl_client: NHLClient, cache: Cache, settings: Settings) -> None:
        self.nhl = nhl_client
        self.cache = cache
        self.settings = settings
        self._team_stats: dict[str, TeamStats] = {}

    async def get_predictions(self, game_date: date | None = None) -> list[GamePrediction]:
        """Hae päivän ottelut ja ennusta tulokset."""
        games = await self._get_games(game_date)
        await self._ensure_team_stats()

        predictions = []
        for game in games:
            home_stats = self._team_stats.get(game.home_team_abbrev)
            away_stats = self._team_stats.get(game.away_team_abbrev)
            pred = predict_game(game, home_stats, away_stats)
            predictions.append(pred)

        return predictions

    async def get_standings(self) -> list[StandingsEntry]:
        """Hae sarjataulukko (välimuistitettu)."""
        cache_key = "standings"
        cached = await self.cache.get(cache_key, self.settings.standings_ttl)
        if cached:
            return [StandingsEntry(**e) for e in cached]

        try:
            entries = await self.nhl.get_standings_entries()
            await self.cache.set(
                cache_key, [e.__dict__ for e in entries]
            )
            return entries
        except Exception:
            logger.exception("Sarjataulukon haku epäonnistui")
            stale = await self.cache.get_stale(cache_key)
            if stale:
                return [StandingsEntry(**e) for e in stale]
            return []

    async def _get_games(self, game_date: date | None) -> list[Game]:
        """Hae ottelut välimuistin kautta."""
        if game_date is None:
            game_date = date.today()

        cache_key = f"schedule:{game_date.isoformat()}"
        ttl = self.settings.schedule_ttl

        cached = await self.cache.get(cache_key, ttl)
        if cached:
            return [Game(**g) for g in cached]

        try:
            games = await self.nhl.get_schedule(game_date)
            await self.cache.set(cache_key, [g.__dict__ for g in games])
            return games
        except Exception:
            logger.exception("Otteluohjelman haku epäonnistui")
            stale = await self.cache.get_stale(cache_key)
            if stale:
                return [Game(**g) for g in stale]
            return []

    async def _ensure_team_stats(self) -> None:
        """Lataa joukkuetilastot välimuistista tai API:sta."""
        if self._team_stats:
            return

        cache_key = "team_stats"
        cached = await self.cache.get(cache_key, self.settings.team_stats_ttl)
        if cached:
            for d in cached:
                ts = TeamStats(**d)
                self._team_stats[ts.team_abbrev] = ts
            return

        try:
            teams = await self.nhl.get_standings()
            for ts in teams:
                self._team_stats[ts.team_abbrev] = ts
            await self.cache.set(cache_key, [t.__dict__ for t in teams])
        except Exception:
            logger.exception("Joukkuetilastojen haku epäonnistui")
            stale = await self.cache.get_stale(cache_key)
            if stale:
                for d in stale:
                    ts = TeamStats(**d)
                    self._team_stats[ts.team_abbrev] = ts
