from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class PlayerStats:
    """Pelaajan tilastot."""

    player_id: int
    name: str
    team_abbrev: str
    position: str = ""  # C, LW, RW, D
    games_played: int = 0
    goals: int = 0
    assists: int = 0
    points: int = 0
    points_per_game: float = 0.0
    goals_per_game: float = 0.0
    shots_per_game: float = 0.0
    shooting_pct: float = 0.0
    # Koti/vieras-splitit
    home_goals: int = 0
    home_assists: int = 0
    home_points: int = 0
    home_games: int = 0
    home_points_per_game: float = 0.0
    away_goals: int = 0
    away_assists: int = 0
    away_points: int = 0
    away_games: int = 0
    away_points_per_game: float = 0.0


@dataclass
class PlayerScorer:
    """Todennäköinen pisteentekijä ottelussa."""

    name: str
    team_abbrev: str
    points_per_game: float  # kauden keskiarvo
    context_pts_per_game: float  # koti tai vieras pts/g kontekstin mukaan
    goals_per_game: float
    position: str = ""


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
    home_ot_losses: int = 0
    away_wins: int = 0
    away_losses: int = 0
    away_ot_losses: int = 0
    streak: str = ""
    streak_count: int = 0  # voitto-/tappioputken pituus
    last_10_wins: int = 0
    last_10_losses: int = 0
    goals_for_recent: float = 0.0  # viimeiset 10 ottelua GF/G
    goals_against_recent: float = 0.0  # viimeiset 10 ottelua GA/G
    l10_gf_per_game: float = 0.0  # L10 maalit tehty per ottelu
    l10_ga_per_game: float = 0.0  # L10 maalit päästetty per ottelu
    regulation_win_pct: float = 0.0  # varsinaisen ajan voittoprosentti
    # Maalivahtidata
    starter_save_pct: float = 0.0  # aloitusmaalivahdin torjuntaprosentti
    starter_gaa: float = 0.0  # aloitusmaalivahdin GAA
    # Koti/vieras-erittelyt
    home_gf_per_game: float = 0.0  # maalit tehty kotona per ottelu
    home_ga_per_game: float = 0.0  # maalit päästetty kotona per ottelu
    away_gf_per_game: float = 0.0  # maalit tehty vieraissa per ottelu
    away_ga_per_game: float = 0.0  # maalit päästetty vieraissa per ottelu
    home_points_pct: float = 0.0  # pisteet-% kotona
    away_points_pct: float = 0.0  # pisteet-% vieraissa
    # Vieraskiertue
    road_trip_games: int = 0  # peräkkäiset vierasottelut nyt
    days_since_home_game: int = 0  # päiviä viime kotiottelusta
    # Peräkkäiset pelit (back-to-back)
    is_back_to_back: bool = False  # pelasiko joukkue eilen
    games_last_4_days: int = 0  # otteluita viimeisen 4 päivän aikana


@dataclass
class HeadToHead:
    """Keskinäiset ottelut kahden joukkueen välillä kaudella."""

    team1: str  # joukkue 1 lyhenne
    team2: str  # joukkue 2 lyhenne
    games_played: int = 0
    team1_wins: int = 0
    team2_wins: int = 0
    team1_goals: int = 0
    team2_goals: int = 0
    last_meeting: str = ""  # "TOR 4-2 MTL (2025-12-06)"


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
    period_type: str = "REG"  # REG, OT, SO — miten peli ratkesi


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
    # Pelaajatilastot
    home_top_scorers: list[PlayerScorer] = field(default_factory=list)
    away_top_scorers: list[PlayerScorer] = field(default_factory=list)
    # Koti/vieras-suoritukset
    home_home_record: str = ""  # "18-5-2"
    away_away_record: str = ""  # "10-12-3"
    home_home_gf: float = 0.0  # kotijoukkueen maalit/ottelu kotona
    away_away_gf: float = 0.0  # vierasjoukkueen maalit/ottelu vieraissa
    # Vieraskiertue
    home_road_trip: int = 0  # pitäisi olla 0 (pelaa kotona)
    away_road_trip: int = 0  # vieraskiertue-pituus
    # Keskinäiset ottelut
    h2h: HeadToHead | None = None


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
