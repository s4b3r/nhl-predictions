"""Testien fixtures ja konfiguraatio."""

from __future__ import annotations

import pytest

from app.models.game import Game, TeamStats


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
        away_wins=12,
        away_losses=10,
        streak="W3",
        last_10_wins=7,
        last_10_losses=3,
        goals_for_recent=3.6,
        goals_against_recent=2.4,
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
        away_wins=10,
        away_losses=10,
        streak="L2",
        last_10_wins=5,
        last_10_losses=5,
        goals_for_recent=3.0,
        goals_against_recent=3.0,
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
