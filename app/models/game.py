from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class TeamStats:
    """Joukkueen tilastot ennustusta varten."""

    team_abbrev: str
    team_name: str
    games_played: int = 0
    wins: int = 0
    losses: int = 0
    ot_losses: int = 0
    points: int = 0
    points_pct: float = 0.0
    goals_for_per_game: float = 0.0
    goals_against_per_game: float = 0.0
    pp_pct: float = 0.0  # ylivoimaprosentti
    pk_pct: float = 0.0  # alivoimaprosentti
    home_wins: int = 0
    home_losses: int = 0
    away_wins: int = 0
    away_losses: int = 0
    streak: str = ""
    last_10_wins: int = 0
    last_10_losses: int = 0
    goals_for_recent: float = 0.0  # viimeiset 10 ottelua GF/G
    goals_against_recent: float = 0.0  # viimeiset 10 ottelua GA/G


@dataclass
class Game:
    """NHL-ottelu."""

    game_id: int
    date: str
    start_time: str
    home_team: str
    home_team_abbrev: str
    away_team: str
    away_team_abbrev: str
    venue: str = ""
    game_state: str = "FUT"  # FUT, LIVE, OFF, FINAL
    home_score: int = 0
    away_score: int = 0


@dataclass
class GamePrediction:
    """Ottelun ennuste."""

    game: Game
    home_win_prob: float  # 0.0–1.0
    away_win_prob: float  # 0.0–1.0
    predicted_total_goals: float
    over_5_prob: float  # P(maalit > 5)
    under_5_prob: float  # P(maalit <= 5)
    predicted_home_goals: float = 0.0
    predicted_away_goals: float = 0.0
    confidence: str = "medium"  # high, medium, low
    factors: list[str] = field(default_factory=list)


@dataclass
class StandingsEntry:
    """Sarjataulukon rivi."""

    team_abbrev: str
    team_name: str
    conference: str
    division: str
    games_played: int
    wins: int
    losses: int
    ot_losses: int
    points: int
    points_pct: float
    goals_for: int
    goals_against: int
    goal_diff: int
    streak: str
    last_10: str
