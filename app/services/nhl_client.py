"""NHL API -client — hakee datan api-web.nhle.com:sta."""

from __future__ import annotations

import json
import logging
from datetime import date, datetime
from pathlib import Path

import httpx

from app.config import Settings
from app.models.game import Game, StandingsEntry, TeamStats

logger = logging.getLogger(__name__)

NHL_API_BASE = "https://api-web.nhle.com/v1"


class NHLClient:
    """Hakee NHL-dataa julkisesta API:sta tai mock-tiedostoista."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._client = httpx.AsyncClient(
            base_url=NHL_API_BASE,
            timeout=15.0,
            headers={"User-Agent": "NHL-Predictions/1.0"},
        )

    async def close(self) -> None:
        await self._client.aclose()

    # -- Mock-data helpers --

    def _load_mock(self, filename: str) -> dict:
        path = Path("data/mock") / filename
        if path.exists():
            return json.loads(path.read_text())
        return {}

    # -- Schedule --

    async def get_schedule(self, game_date: date | None = None) -> list[Game]:
        """Hae päivän otteluohjelma."""
        if game_date is None:
            game_date = date.today()

        date_str = game_date.strftime("%Y-%m-%d")

        if self.settings.use_mock_data:
            data = self._load_mock("schedule.json")
        else:
            resp = await self._client.get(f"/schedule/{date_str}")
            resp.raise_for_status()
            data = resp.json()

        return self._parse_schedule(data, date_str)

    def _parse_schedule(self, data: dict, date_str: str) -> list[Game]:
        games = []
        for game_week in data.get("gameWeek", []):
            if game_week.get("date") != date_str:
                continue
            for g in game_week.get("games", []):
                games.append(self._parse_game(g))
        return games

    def _parse_game(self, g: dict) -> Game:
        home = g.get("homeTeam", {})
        away = g.get("awayTeam", {})
        start_utc = g.get("startTimeUTC", "")

        return Game(
            game_id=g.get("id", 0),
            date=g.get("gameDate", ""),
            start_time=start_utc,
            home_team=home.get("placeName", {}).get("default", ""),
            home_team_abbrev=home.get("abbrev", ""),
            away_team=away.get("placeName", {}).get("default", ""),
            away_team_abbrev=away.get("abbrev", ""),
            venue=g.get("venue", {}).get("default", ""),
            game_state=g.get("gameState", "FUT"),
            home_score=home.get("score", 0),
            away_score=away.get("score", 0),
        )

    # -- Standings --

    async def get_standings(self) -> list[TeamStats]:
        """Hae sarjataulukko ja muunna TeamStats-olioiksi."""
        if self.settings.use_mock_data:
            data = self._load_mock("standings.json")
        else:
            now = date.today().strftime("%Y-%m-%d")
            resp = await self._client.get(f"/standings/{now}")
            resp.raise_for_status()
            data = resp.json()

        return self._parse_standings(data)

    def _parse_standings(self, data: dict) -> list[TeamStats]:
        teams = []
        for entry in data.get("standings", []):
            ts = TeamStats(
                team_abbrev=entry.get("teamAbbrev", {}).get("default", ""),
                team_name=entry.get("teamName", {}).get("default", ""),
                games_played=entry.get("gamesPlayed", 0),
                wins=entry.get("wins", 0),
                losses=entry.get("losses", 0),
                ot_losses=entry.get("otLosses", 0),
                points=entry.get("points", 0),
                points_pct=entry.get("pointPctg", 0.0),
                goals_for_per_game=round(
                    entry.get("goalFor", 0) / max(entry.get("gamesPlayed", 1), 1), 2
                ),
                goals_against_per_game=round(
                    entry.get("goalAgainst", 0) / max(entry.get("gamesPlayed", 1), 1), 2
                ),
                home_wins=entry.get("homeWins", 0),
                home_losses=entry.get("homeLosses", 0),
                away_wins=entry.get("roadWins", 0),
                away_losses=entry.get("roadLosses", 0),
                streak=entry.get("streakCode", ""),
                last_10_wins=entry.get("l10Wins", 0),
                last_10_losses=entry.get("l10Losses", 0),
            )
            # Viimeaikainen maalivauhti (approx: käytetään kauden keskiarvoa jos ei rolling dataa)
            ts.goals_for_recent = ts.goals_for_per_game
            ts.goals_against_recent = ts.goals_against_per_game
            teams.append(ts)
        return teams

    # -- Standings for display --

    async def get_standings_entries(self) -> list[StandingsEntry]:
        """Hae sarjataulukko näyttömuodossa."""
        if self.settings.use_mock_data:
            data = self._load_mock("standings.json")
        else:
            now = date.today().strftime("%Y-%m-%d")
            resp = await self._client.get(f"/standings/{now}")
            resp.raise_for_status()
            data = resp.json()

        entries = []
        for e in data.get("standings", []):
            gp = max(e.get("gamesPlayed", 1), 1)
            gf = e.get("goalFor", 0)
            ga = e.get("goalAgainst", 0)
            entries.append(
                StandingsEntry(
                    team_abbrev=e.get("teamAbbrev", {}).get("default", ""),
                    team_name=e.get("teamName", {}).get("default", ""),
                    conference=e.get("conferenceName", ""),
                    division=e.get("divisionName", ""),
                    games_played=e.get("gamesPlayed", 0),
                    wins=e.get("wins", 0),
                    losses=e.get("losses", 0),
                    ot_losses=e.get("otLosses", 0),
                    points=e.get("points", 0),
                    points_pct=round(e.get("pointPctg", 0.0), 3),
                    goals_for=gf,
                    goals_against=ga,
                    goal_diff=gf - ga,
                    streak=e.get("streakCode", ""),
                    last_10=f"{e.get('l10Wins', 0)}-{e.get('l10Losses', 0)}-{e.get('l10OtLosses', 0)}",
                )
            )
        return entries
