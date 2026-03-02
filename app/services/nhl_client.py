"""NHL API -client — hakee datan api-web.nhle.com:sta."""

from __future__ import annotations

import json
import logging
from datetime import date, datetime
from pathlib import Path

import httpx

from app.config import Settings
from app.models.game import Game, HeadToHead, PlayerStats, StandingsEntry, TeamStats

logger = logging.getLogger(__name__)

NHL_API_BASE = "https://api-web.nhle.com/v1"
NHL_STATS_API_BASE = "https://api.nhle.com/stats/rest/en"


class NHLClient:
    """Hakee NHL-dataa julkisesta API:sta tai mock-tiedostoista."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._client = httpx.AsyncClient(
            base_url=NHL_API_BASE,
            timeout=15.0,
            follow_redirects=True,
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

        # Ottelun ratkaisutyyppi: REG, OT tai SO
        period_type = g.get("gameOutcome", {}).get("lastPeriodType", "REG")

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
            period_type=period_type,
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

            # L10 maalit
            l10_gp = max(entry.get("l10GamesPlayed", 10), 1)
            l10_gf = entry.get("l10GoalsFor", 0)
            l10_ga = entry.get("l10GoalsAgainst", 0)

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
                streak_count=entry.get("streakCount", 0),
                last_10_wins=entry.get("l10Wins", 0),
                last_10_losses=entry.get("l10Losses", 0),
                l10_gf_per_game=round(l10_gf / l10_gp, 2),
                l10_ga_per_game=round(l10_ga / l10_gp, 2),
                regulation_win_pct=round(entry.get("regulationWinPctg", 0.0), 3),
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
        """Hae joukkueen pelaajatilastot ja rikasta top-pelaajat koti/vieras-spliteillä."""
        if self.settings.use_mock_data:
            data = self._load_mock(f"skater_stats_{team_abbrev}.json")
        else:
            resp = await self._client.get(f"/club-stats/{team_abbrev}/now")
            resp.raise_for_status()
            data = resp.json()

        players = self._parse_skater_stats(data, team_abbrev)

        # Rikasta top 5 pelaajaa koti/vieras-spliteillä game logista
        season = self._current_season()
        for player in players[:5]:
            try:
                splits = await self._get_player_home_away(player.player_id, season)
                player.home_goals = splits["home_goals"]
                player.home_assists = splits["home_assists"]
                player.home_points = splits["home_points"]
                player.home_games = splits["home_games"]
                player.home_points_per_game = splits["home_ppg"]
                player.away_goals = splits["away_goals"]
                player.away_assists = splits["away_assists"]
                player.away_points = splits["away_points"]
                player.away_games = splits["away_games"]
                player.away_points_per_game = splits["away_ppg"]
            except Exception:
                logger.debug("Game log ei saatavilla: %s (%s)", player.name, player.player_id)

        return players

    def _parse_skater_stats(self, data: dict, team_abbrev: str) -> list[PlayerStats]:
        players = []
        for s in data.get("skaters", []):
            gp = max(s.get("gamesPlayed", 1), 1)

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
            )
            # Koti/vieras-splitit täytetään myöhemmin game logista (top 5 pelaajalle)
            # Oletusarvo: kauden keskiarvo
            ps.home_points_per_game = ps.points_per_game
            ps.away_points_per_game = ps.points_per_game
            players.append(ps)

        players.sort(key=lambda p: p.points, reverse=True)
        return players

    async def _get_player_home_away(self, player_id: int, season: str) -> dict:
        """Hae pelaajan koti/vieras-splitit game logista."""
        if self.settings.use_mock_data:
            return self._default_splits()

        resp = await self._client.get(f"/player/{player_id}/game-log/{season}/2")
        resp.raise_for_status()
        data = resp.json()

        logs = data.get("gameLog", [])
        if not logs:
            return self._default_splits()

        home_g = [g for g in logs if g.get("homeRoadFlag") == "H"]
        road_g = [g for g in logs if g.get("homeRoadFlag") == "R"]

        h_gp = len(home_g) or 1
        r_gp = len(road_g) or 1
        h_goals = sum(g.get("goals", 0) for g in home_g)
        h_assists = sum(g.get("assists", 0) for g in home_g)
        h_pts = sum(g.get("points", 0) for g in home_g)
        r_goals = sum(g.get("goals", 0) for g in road_g)
        r_assists = sum(g.get("assists", 0) for g in road_g)
        r_pts = sum(g.get("points", 0) for g in road_g)

        return {
            "home_goals": h_goals,
            "home_assists": h_assists,
            "home_points": h_pts,
            "home_games": len(home_g),
            "home_ppg": round(h_pts / h_gp, 2),
            "away_goals": r_goals,
            "away_assists": r_assists,
            "away_points": r_pts,
            "away_games": len(road_g),
            "away_ppg": round(r_pts / r_gp, 2),
        }

    @staticmethod
    def _default_splits() -> dict:
        return {
            "home_goals": 0, "home_assists": 0, "home_points": 0,
            "home_games": 0, "home_ppg": 0.0,
            "away_goals": 0, "away_assists": 0, "away_points": 0,
            "away_games": 0, "away_ppg": 0.0,
        }

    # -- Keskinäiset ottelut (Head-to-Head) --

    async def get_head_to_head(self, team1: str, team2: str) -> HeadToHead:
        """Hae kauden keskinäiset ottelut kahden joukkueen välillä."""
        schedule = await self.get_team_schedule_season(team1)

        h2h = HeadToHead(team1=team1, team2=team2)
        last_game_str = ""

        for g in schedule:
            state = g.get("gameState", "")
            if state not in ("FINAL", "OFF", "OVER"):
                continue

            home_abbrev = g.get("homeTeam", {}).get("abbrev", "")
            away_abbrev = g.get("awayTeam", {}).get("abbrev", "")

            if not ({home_abbrev, away_abbrev} == {team1, team2}):
                continue

            home_score = g.get("homeTeam", {}).get("score", 0)
            away_score = g.get("awayTeam", {}).get("score", 0)

            h2h.games_played += 1

            if home_abbrev == team1:
                h2h.team1_goals += home_score
                h2h.team2_goals += away_score
                if home_score > away_score:
                    h2h.team1_wins += 1
                else:
                    h2h.team2_wins += 1
            else:
                h2h.team1_goals += away_score
                h2h.team2_goals += home_score
                if away_score > home_score:
                    h2h.team1_wins += 1
                else:
                    h2h.team2_wins += 1

            game_date = g.get("gameDate", "")
            if game_date > last_game_str:
                last_game_str = game_date
                winner = home_abbrev if home_score > away_score else away_abbrev
                h2h.last_meeting = f"{winner} {max(home_score, away_score)}-{min(home_score, away_score)} ({game_date})"

        return h2h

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

    # -- PP/PK-tilastot (erillinen stats-API) --

    async def get_special_teams_stats(self) -> dict[str, tuple[float, float]]:
        """Hae PP% ja PK% kaikille joukkueille. Palauttaa {teamFullName: (pp_pct, pk_pct)}."""
        if self.settings.use_mock_data:
            return {}

        season = self._current_season()
        pp_by_id: dict[int, float] = {}
        pk_by_id: dict[int, float] = {}
        name_by_id: dict[int, str] = {}

        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                pp_resp = await client.get(
                    f"{NHL_STATS_API_BASE}/team/powerplay",
                    params={"cayenneExp": f"seasonId={season}"},
                )
                pp_resp.raise_for_status()
                for row in pp_resp.json().get("data", []):
                    tid = row.get("teamId", 0)
                    pp_by_id[tid] = round(row.get("powerPlayPct", 0.0) * 100, 1)
                    name_by_id[tid] = row.get("teamFullName", "")

                pk_resp = await client.get(
                    f"{NHL_STATS_API_BASE}/team/penaltykill",
                    params={"cayenneExp": f"seasonId={season}"},
                )
                pk_resp.raise_for_status()
                for row in pk_resp.json().get("data", []):
                    tid = row.get("teamId", 0)
                    pk_by_id[tid] = round(row.get("penaltyKillPct", 0.0) * 100, 1)
        except Exception:
            logger.warning("PP/PK-tilastojen haku epäonnistui")
            return {}

        result: dict[str, tuple[float, float]] = {}
        for tid, name in name_by_id.items():
            result[name] = (pp_by_id.get(tid, 0.0), pk_by_id.get(tid, 0.0))
        return result

    # -- Maalivahtidata --

    async def get_team_goalie_stats(self, team_abbrev: str) -> dict:
        """Hae joukkueen aloitusmaalivahdin tilastot (save%, GAA).

        Palauttaa dictin: {"save_pct": float, "gaa": float, "name": str}
        """
        if self.settings.use_mock_data:
            return {"save_pct": 0.0, "gaa": 0.0, "name": ""}

        season = self._current_season()
        try:
            resp = await self._client.get(f"/club-stats/{team_abbrev}/{season}/2")
            resp.raise_for_status()
            data = resp.json()
        except Exception:
            logger.warning("Maalivahtitilaston haku epäonnistui: %s", team_abbrev)
            return {"save_pct": 0.0, "gaa": 0.0, "name": ""}

        goalies = data.get("goalies", [])
        if not goalies:
            return {"save_pct": 0.0, "gaa": 0.0, "name": ""}

        # Aloitusvahti = eniten otteluita aloittanut
        starter = max(goalies, key=lambda g: g.get("gamesStarted", 0))
        first = starter.get("firstName", {}).get("default", "")
        last = starter.get("lastName", {}).get("default", "")
        return {
            "save_pct": round(starter.get("savePercentage", 0.0), 3),
            "gaa": round(starter.get("goalsAgainstAverage", 0.0), 2),
            "name": f"{first} {last}".strip(),
        }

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


def detect_back_to_back(
    schedule_games: list[dict], team_abbrev: str, game_date: date
) -> tuple[bool, int]:
    """Tunnista peräkkäiset pelit (back-to-back ja 3-in-4).

    Palauttaa (is_b2b, games_last_4_days).
    """
    from datetime import timedelta

    yesterday = game_date - timedelta(days=1)
    four_days_ago = game_date - timedelta(days=4)

    is_b2b = False
    games_in_4d = 0

    for g in schedule_games:
        gd_str = g.get("gameDate", "")
        if not gd_str:
            continue
        state = g.get("gameState", "")
        if state not in ("FINAL", "OFF", "OVER"):
            continue

        gd = date.fromisoformat(gd_str)

        # Joukkue pelasi (koti tai vieras)
        home = g.get("homeTeam", {}).get("abbrev", "")
        away = g.get("awayTeam", {}).get("abbrev", "")
        if team_abbrev not in (home, away):
            continue

        if gd == yesterday:
            is_b2b = True
        if four_days_ago < gd < game_date:
            games_in_4d += 1

    return is_b2b, games_in_4d
