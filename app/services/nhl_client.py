"""NHL API -client — hakee datan api-web.nhle.com:sta."""

from __future__ import annotations

import json
import logging
from datetime import date, datetime
from pathlib import Path

import httpx

from app.config import Settings
from app.models.game import Game, PlayerStats, StandingsEntry, TeamStats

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
            gp = max(entry.get("gamesPlayed", 1), 1)
            home_gp = max(entry.get("homeGamesPlayed", 0), 1)
            away_gp = max(entry.get("roadGamesPlayed", 0), 1)

            # Koti/vieras-maalit (standings sisältää nämä)
            home_gf = entry.get("homeGoalsFor", 0)
            home_ga = entry.get("homeGoalsAgainst", 0)
            away_gf = entry.get("roadGoalsFor", 0)
            away_ga = entry.get("roadGoalsAgainst", 0)

            home_wins = entry.get("homeWins", 0)
            home_losses = entry.get("homeLosses", 0)
            home_ot = entry.get("homeOtLosses", 0)
            away_wins = entry.get("roadWins", 0)
            away_losses = entry.get("roadLosses", 0)
            away_ot = entry.get("roadOtLosses", 0)

            # Koti/vieras pisteet-%
            home_points = home_wins * 2 + home_ot
            away_points = away_wins * 2 + away_ot
            home_pts_pct = home_points / max(home_gp * 2, 1)
            away_pts_pct = away_points / max(away_gp * 2, 1)

            ts = TeamStats(
                team_abbrev=entry.get("teamAbbrev", {}).get("default", ""),
                team_name=entry.get("teamName", {}).get("default", ""),
                games_played=entry.get("gamesPlayed", 0),
                wins=entry.get("wins", 0),
                losses=entry.get("losses", 0),
                ot_losses=entry.get("otLosses", 0),
                points=entry.get("points", 0),
                points_pct=entry.get("pointPctg", 0.0),
                goals_for_per_game=round(entry.get("goalFor", 0) / gp, 2),
                goals_against_per_game=round(entry.get("goalAgainst", 0) / gp, 2),
                home_wins=home_wins,
                home_losses=home_losses,
                home_ot_losses=home_ot,
                away_wins=away_wins,
                away_losses=away_losses,
                away_ot_losses=away_ot,
                streak=entry.get("streakCode", ""),
                last_10_wins=entry.get("l10Wins", 0),
                last_10_losses=entry.get("l10Losses", 0),
                # Koti/vieras-erittelyt
                home_gf_per_game=round(home_gf / home_gp, 2),
                home_ga_per_game=round(home_ga / home_gp, 2),
                away_gf_per_game=round(away_gf / away_gp, 2),
                away_ga_per_game=round(away_ga / away_gp, 2),
                home_points_pct=round(home_pts_pct, 3),
                away_points_pct=round(away_pts_pct, 3),
            )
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

    # -- Pelaajatilastot --

    async def get_skater_stats(self, team_abbrev: str) -> list[PlayerStats]:
        """Hae joukkueen pelaajatilastot."""
        if self.settings.use_mock_data:
            data = self._load_mock(f"skater_stats_{team_abbrev}.json")
        else:
            resp = await self._client.get(f"/club-stats/{team_abbrev}/now")
            resp.raise_for_status()
            data = resp.json()

        return self._parse_skater_stats(data, team_abbrev)

    def _parse_skater_stats(self, data: dict, team_abbrev: str) -> list[PlayerStats]:
        players = []
        for s in data.get("skaters", []):
            gp = max(s.get("gamesPlayed", 1), 1)
            home_gp = max(s.get("homeGamesPlayed", 0), 1)
            away_gp = max(s.get("awayGamesPlayed", 0), 1)
            home_goals = s.get("homeGoals", 0)
            home_assists = s.get("homeAssists", 0)
            home_pts = s.get("homePoints", home_goals + home_assists)
            away_goals = s.get("awayGoals", 0)
            away_assists = s.get("awayAssists", 0)
            away_pts = s.get("awayPoints", away_goals + away_assists)

            ps = PlayerStats(
                player_id=s.get("playerId", 0),
                name=f"{s.get('firstName', {}).get('default', '')} {s.get('lastName', {}).get('default', '')}".strip(),
                team_abbrev=team_abbrev,
                position=s.get("positionCode", ""),
                games_played=gp,
                goals=s.get("goals", 0),
                assists=s.get("assists", 0),
                points=s.get("points", 0),
                points_per_game=round(s.get("points", 0) / gp, 2),
                goals_per_game=round(s.get("goals", 0) / gp, 2),
                shots_per_game=round(s.get("shots", 0) / gp, 1),
                shooting_pct=round(s.get("shootingPctg", 0.0) * 100, 1),
                home_goals=home_goals,
                home_assists=home_assists,
                home_points=home_pts,
                home_games=s.get("homeGamesPlayed", 0),
                home_points_per_game=round(home_pts / home_gp, 2),
                away_goals=away_goals,
                away_assists=away_assists,
                away_points=away_pts,
                away_games=s.get("awayGamesPlayed", 0),
                away_points_per_game=round(away_pts / away_gp, 2),
            )
            players.append(ps)

        # Järjestä pisteillä (eniten ensin)
        players.sort(key=lambda p: p.points, reverse=True)
        return players

    # -- Joukkuekalenteri & vieraskiertue --

    async def get_team_schedule_season(self, team_abbrev: str) -> list[dict]:
        """Hae joukkueen kauden otteluohjelma."""
        season = self._current_season()

        if self.settings.use_mock_data:
            data = self._load_mock(f"schedule_{team_abbrev}.json")
        else:
            resp = await self._client.get(
                f"/club-schedule-season/{team_abbrev}/{season}"
            )
            resp.raise_for_status()
            data = resp.json()

        return data.get("games", [])

    def _current_season(self) -> str:
        """Palauta nykyisen kauden tunnus, esim. '20252026'."""
        today = date.today()
        if today.month >= 9:
            return f"{today.year}{today.year + 1}"
        return f"{today.year - 1}{today.year}"


def detect_road_trip(schedule_games: list[dict], team_abbrev: str, game_date: date) -> int:
    """Laske peräkkäiset vierasottelut ennen annettua päivää.

    Palauttaa vieraskiertue-pituuden (0 = ei kiertuetta / kotona viimeksi).
    """
    # Suodata pelatut ottelut ennen game_date, aikajärjestyksessä
    past_games = []
    for g in schedule_games:
        gd = g.get("gameDate", "")
        if gd and gd < game_date.isoformat():
            state = g.get("gameState", "")
            if state in ("FINAL", "OFF", "OVER"):
                past_games.append(g)

    # Järjestä päivämäärän mukaan uusin ensin
    past_games.sort(key=lambda g: g.get("gameDate", ""), reverse=True)

    road_trip = 0
    for g in past_games:
        home_abbrev = g.get("homeTeam", {}).get("abbrev", "")
        if home_abbrev == team_abbrev:
            break  # viimeisin kotiottelu löytyi
        road_trip += 1

    return road_trip


def calc_days_since_home(schedule_games: list[dict], team_abbrev: str, game_date: date) -> int:
    """Laske päivät viime kotiottelusta."""
    past_games = []
    for g in schedule_games:
        gd = g.get("gameDate", "")
        if gd and gd < game_date.isoformat():
            state = g.get("gameState", "")
            if state in ("FINAL", "OFF", "OVER"):
                past_games.append(g)

    past_games.sort(key=lambda g: g.get("gameDate", ""), reverse=True)

    for g in past_games:
        home_abbrev = g.get("homeTeam", {}).get("abbrev", "")
        if home_abbrev == team_abbrev:
            last_home_date = date.fromisoformat(g["gameDate"])
            return (game_date - last_home_date).days

    return 0
