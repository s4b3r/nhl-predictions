"""Game service — orkestroi NHL-datan haun, välimuistauksen ja ennustuksen."""

from __future__ import annotations

import logging
from datetime import date

from app.config import Settings
from app.models.game import Game, GamePrediction, HeadToHead, PlayerStats, StandingsEntry, TeamStats
from app.services.cache import Cache
from app.services.nhl_client import NHLClient, detect_road_trip, calc_days_since_home, detect_back_to_back
from app.services.prediction import predict_game

logger = logging.getLogger(__name__)


class GameService:
    """Yhdistää NHL-datan haun, välimuistauksen ja ennustamisen."""

    def __init__(self, nhl_client: NHLClient, cache: Cache, settings: Settings) -> None:
        self.nhl = nhl_client
        self.cache = cache
        self.settings = settings
        self._team_stats: dict[str, TeamStats] = {}
        self._player_stats: dict[str, list[PlayerStats]] = {}  # team_abbrev → players
        self._league_avg_gpg: float = 0.0  # liigan maalikeskiarvo per joukkue

    async def get_predictions(self, game_date: date | None = None) -> list[GamePrediction]:
        """Hae päivän ottelut ja ennusta tulokset."""
        if game_date is None:
            game_date = date.today()

        games = await self._get_games(game_date)
        await self._ensure_team_stats()

        # Kerää tarvittavat joukkueet
        needed_teams = set()
        for game in games:
            needed_teams.add(game.home_team_abbrev)
            needed_teams.add(game.away_team_abbrev)

        # Lataa pelaajatilastot ja vieraskiertue-data rinnakkain
        for abbrev in needed_teams:
            await self._ensure_player_stats(abbrev)
            await self._ensure_road_trip_data(abbrev, game_date)

        predictions = []
        for game in games:
            home_stats = self._team_stats.get(game.home_team_abbrev)
            away_stats = self._team_stats.get(game.away_team_abbrev)
            home_players = self._player_stats.get(game.home_team_abbrev, [])
            away_players = self._player_stats.get(game.away_team_abbrev, [])
            h2h = await self._get_h2h(game.home_team_abbrev, game.away_team_abbrev)

            pred = predict_game(
                game, home_stats, away_stats,
                home_players=home_players,
                away_players=away_players,
                h2h=h2h,
                league_avg_gpg=self._league_avg_gpg or 3.1,
            )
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
            self._calc_league_avg()
            return

        try:
            teams = await self.nhl.get_standings()
            for ts in teams:
                self._team_stats[ts.team_abbrev] = ts

            # Rikasta PP/PK-tilastoilla
            await self._enrich_special_teams()
            # Rikasta maalivahtidata
            await self._enrich_goalie_stats()

            self._calc_league_avg()
            await self.cache.set(cache_key, [t.__dict__ for t in teams])
        except Exception:
            logger.exception("Joukkuetilastojen haku epäonnistui")
            stale = await self.cache.get_stale(cache_key)
            if stale:
                for d in stale:
                    ts = TeamStats(**d)
                    self._team_stats[ts.team_abbrev] = ts
                self._calc_league_avg()

    def _calc_league_avg(self) -> None:
        """Laske liigan maalikeskiarvo per joukkue standings-datasta."""
        if not self._team_stats:
            return
        total_gf = sum(s.goals_for_per_game * s.games_played for s in self._team_stats.values())
        total_gp = sum(s.games_played for s in self._team_stats.values())
        if total_gp > 0:
            self._league_avg_gpg = round(total_gf / total_gp, 2)

    async def _enrich_special_teams(self) -> None:
        """Rikasta joukkuetilastot PP/PK-prosenteilla."""
        try:
            st_data = await self.nhl.get_special_teams_stats()
        except Exception:
            logger.warning("PP/PK-rikastus epäonnistui")
            return

        for ts in self._team_stats.values():
            # Matchaa joukkueen nimellä (stats-API palauttaa teamFullName)
            for name, (pp, pk) in st_data.items():
                if ts.team_name and ts.team_name in name:
                    ts.pp_pct = pp
                    ts.pk_pct = pk
                    break

    async def _enrich_goalie_stats(self) -> None:
        """Rikasta joukkuetilastot aloitusmaalivahdin datalla."""
        for abbrev, ts in self._team_stats.items():
            try:
                cache_key = f"goalie:{abbrev}"
                cached = await self.cache.get(cache_key, self.settings.team_stats_ttl)
                if cached:
                    ts.starter_save_pct = cached.get("save_pct", 0.0)
                    ts.starter_gaa = cached.get("gaa", 0.0)
                    continue

                goalie = await self.nhl.get_team_goalie_stats(abbrev)
                ts.starter_save_pct = goalie.get("save_pct", 0.0)
                ts.starter_gaa = goalie.get("gaa", 0.0)
                await self.cache.set(cache_key, goalie)
            except Exception:
                logger.debug("Maalivahtidata ei saatavilla: %s", abbrev)

    async def get_all_player_stats(self) -> dict[str, list[PlayerStats]]:
        """Hae kaikkien joukkueiden pelaajatilastot."""
        await self._ensure_team_stats()
        for abbrev in self._team_stats:
            await self._ensure_player_stats(abbrev)
        return dict(self._player_stats)

    async def get_team_player_stats(self, team_abbrev: str) -> list[PlayerStats]:
        """Hae yhden joukkueen pelaajatilastot."""
        await self._ensure_player_stats(team_abbrev)
        return self._player_stats.get(team_abbrev, [])

    async def _ensure_player_stats(self, team_abbrev: str) -> None:
        """Lataa joukkueen pelaajatilastot."""
        if team_abbrev in self._player_stats:
            return

        cache_key = f"players:{team_abbrev}"
        cached = await self.cache.get(cache_key, self.settings.team_stats_ttl)
        if cached:
            self._player_stats[team_abbrev] = [PlayerStats(**p) for p in cached]
            return

        try:
            players = await self.nhl.get_skater_stats(team_abbrev)
            self._player_stats[team_abbrev] = players
            await self.cache.set(cache_key, [p.__dict__ for p in players])
        except Exception:
            logger.warning("Pelaajatilastojen haku epäonnistui: %s", team_abbrev)
            self._player_stats[team_abbrev] = []

    async def _ensure_road_trip_data(self, team_abbrev: str, game_date: date) -> None:
        """Laske vieraskiertue-pituus joukkueen kalenterista."""
        stats = self._team_stats.get(team_abbrev)
        if not stats or stats.road_trip_games > 0:
            return  # jo laskettu

        cache_key = f"team_schedule:{team_abbrev}"
        cached = await self.cache.get(cache_key, 21600)  # 6h TTL
        schedule_games = None

        if cached:
            schedule_games = cached
        else:
            try:
                schedule_games = await self.nhl.get_team_schedule_season(team_abbrev)
                await self.cache.set(cache_key, schedule_games)
            except Exception:
                logger.warning("Joukkuekalenterin haku epäonnistui: %s", team_abbrev)
                return

        if schedule_games:
            road_trip = detect_road_trip(schedule_games, team_abbrev, game_date)
            days_since = calc_days_since_home(schedule_games, team_abbrev, game_date)
            is_b2b, games_4d = detect_back_to_back(schedule_games, team_abbrev, game_date)
            stats.road_trip_games = road_trip
            stats.days_since_home_game = days_since
            stats.is_back_to_back = is_b2b
            stats.games_last_4_days = games_4d

    async def _get_h2h(self, home_abbrev: str, away_abbrev: str) -> HeadToHead | None:
        """Hae keskinäiset ottelut välimuistista tai API:sta."""
        # Käytä aakkosjärjestystä avaimessa jotta AB == BA
        pair = tuple(sorted([home_abbrev, away_abbrev]))
        cache_key = f"h2h:{pair[0]}:{pair[1]}"

        cached = await self.cache.get(cache_key, 86400)  # 24h TTL
        if cached:
            return HeadToHead(**cached)

        try:
            h2h = await self.nhl.get_head_to_head(home_abbrev, away_abbrev)
            await self.cache.set(cache_key, h2h.__dict__)
            return h2h
        except Exception:
            logger.warning("H2H-haku epäonnistui: %s vs %s", home_abbrev, away_abbrev)
            return None
