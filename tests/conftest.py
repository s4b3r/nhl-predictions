"""Testien fixtures ja konfiguraatio."""

from __future__ import annotations

import pytest

from app.models.game import Game, PlayerStats, TeamStats


@pytest.fixture
def sample_home_stats() -> TeamStats:
    return TeamStats(
        team_abbrev="BOS",
        team_name="Bruins",
        games_played=50,
        wins=30,
        losses=15,
        ot_losses=5,
        points=65,
        points_pct=0.650,
        goals_for_per_game=3.4,
        goals_against_per_game=2.6,
        pp_pct=22.5,
        pk_pct=82.0,
        home_wins=18,
        home_losses=5,
        home_ot_losses=2,
        away_wins=12,
        away_losses=10,
        away_ot_losses=3,
        streak="W",
        streak_count=3,
        last_10_wins=7,
        last_10_losses=3,
        goals_for_recent=3.6,
        goals_against_recent=2.4,
        l10_gf_per_game=3.6,
        l10_ga_per_game=2.4,
        regulation_win_pct=0.560,
        starter_save_pct=0.912,
        starter_gaa=2.55,
        # Koti/vieras-erittelyt
        home_gf_per_game=3.8,
        home_ga_per_game=2.3,
        away_gf_per_game=3.0,
        away_ga_per_game=2.9,
        home_points_pct=0.760,
        away_points_pct=0.540,
        road_trip_games=0,
        days_since_home_game=0,
    )


@pytest.fixture
def sample_away_stats() -> TeamStats:
    return TeamStats(
        team_abbrev="TOR",
        team_name="Maple Leafs",
        games_played=50,
        wins=25,
        losses=18,
        ot_losses=7,
        points=57,
        points_pct=0.570,
        goals_for_per_game=3.1,
        goals_against_per_game=2.9,
        pp_pct=20.0,
        pk_pct=79.0,
        home_wins=15,
        home_losses=8,
        home_ot_losses=2,
        away_wins=10,
        away_losses=10,
        away_ot_losses=5,
        streak="L",
        streak_count=2,
        last_10_wins=5,
        last_10_losses=5,
        goals_for_recent=3.0,
        goals_against_recent=3.0,
        l10_gf_per_game=3.0,
        l10_ga_per_game=3.0,
        regulation_win_pct=0.440,
        starter_save_pct=0.905,
        starter_gaa=2.90,
        # Koti/vieras-erittelyt
        home_gf_per_game=3.4,
        home_ga_per_game=2.6,
        away_gf_per_game=2.8,
        away_ga_per_game=3.2,
        home_points_pct=0.640,
        away_points_pct=0.500,
        road_trip_games=4,  # pitkä vieraskiertue
        days_since_home_game=8,
    )


@pytest.fixture
def sample_game() -> Game:
    return Game(
        game_id=2025020001,
        date="2026-02-27",
        start_time="2026-02-27T00:00:00Z",
        home_team="Bruins",
        home_team_abbrev="BOS",
        away_team="Maple Leafs",
        away_team_abbrev="TOR",
        venue="TD Garden",
        game_state="FUT",
    )


@pytest.fixture
def sample_home_players() -> list[PlayerStats]:
    return [
        PlayerStats(
            player_id=1, name="David Pastrnak", team_abbrev="BOS", position="RW",
            games_played=50, goals=30, assists=35, points=65,
            points_per_game=1.30, goals_per_game=0.60, shots_per_game=4.5,
            home_goals=18, home_assists=20, home_points=38, home_games=25,
            home_points_per_game=1.52,
            away_goals=12, away_assists=15, away_points=27, away_games=25,
            away_points_per_game=1.08,
        ),
        PlayerStats(
            player_id=2, name="Brad Marchand", team_abbrev="BOS", position="LW",
            games_played=48, goals=20, assists=30, points=50,
            points_per_game=1.04, goals_per_game=0.42, shots_per_game=3.2,
            home_goals=12, home_assists=18, home_points=30, home_games=24,
            home_points_per_game=1.25,
            away_goals=8, away_assists=12, away_points=20, away_games=24,
            away_points_per_game=0.83,
        ),
        PlayerStats(
            player_id=3, name="Charlie McAvoy", team_abbrev="BOS", position="D",
            games_played=50, goals=8, assists=32, points=40,
            points_per_game=0.80, goals_per_game=0.16, shots_per_game=2.8,
            home_goals=5, home_assists=18, home_points=23, home_games=25,
            home_points_per_game=0.92,
            away_goals=3, away_assists=14, away_points=17, away_games=25,
            away_points_per_game=0.68,
        ),
    ]


@pytest.fixture
def sample_away_players() -> list[PlayerStats]:
    return [
        PlayerStats(
            player_id=10, name="Auston Matthews", team_abbrev="TOR", position="C",
            games_played=45, goals=28, assists=25, points=53,
            points_per_game=1.18, goals_per_game=0.62, shots_per_game=4.8,
            home_goals=16, home_assists=14, home_points=30, home_games=22,
            home_points_per_game=1.36,
            away_goals=12, away_assists=11, away_points=23, away_games=23,
            away_points_per_game=1.00,
        ),
        PlayerStats(
            player_id=11, name="Mitch Marner", team_abbrev="TOR", position="RW",
            games_played=50, goals=18, assists=42, points=60,
            points_per_game=1.20, goals_per_game=0.36, shots_per_game=3.0,
            home_goals=10, home_assists=24, home_points=34, home_games=25,
            home_points_per_game=1.36,
            away_goals=8, away_assists=18, away_points=26, away_games=25,
            away_points_per_game=1.04,
        ),
    ]
