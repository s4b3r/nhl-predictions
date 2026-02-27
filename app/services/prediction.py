"""Ennustusmoottori — laskee voittotodennäköisyydet ja yli/alle-ennusteet."""

from __future__ import annotations

import math

import numpy as np
from scipy.stats import poisson

from app.models.game import Game, GamePrediction, TeamStats

# Kotietu NHL:ssä (historiallinen ~54%)
HOME_ADVANTAGE = 0.08  # lisätään kotijoukkueen voittotodennäköisyyteen


def predict_game(
    game: Game,
    home_stats: TeamStats | None,
    away_stats: TeamStats | None,
) -> GamePrediction:
    """Ennusta ottelun lopputulos tilastojen perusteella."""

    if home_stats is None or away_stats is None:
        return _default_prediction(game)

    # -- Voittotodennäköisyys --
    home_strength = _team_strength(home_stats)
    away_strength = _team_strength(away_stats)

    # Logistinen ero + kotietu
    strength_diff = home_strength - away_strength + HOME_ADVANTAGE
    home_win_prob = _sigmoid(strength_diff * 2.5)  # skaalataan erottelua
    away_win_prob = 1.0 - home_win_prob

    # -- Maalimääräennuste (Poisson) --
    lambda_home = _expected_goals(home_stats, away_stats, is_home=True)
    lambda_away = _expected_goals(away_stats, home_stats, is_home=False)

    predicted_total = lambda_home + lambda_away
    over_5_prob = _over_under_probability(lambda_home, lambda_away, threshold=5)

    # -- Luottamustaso --
    confidence = _confidence_level(home_stats, away_stats, abs(home_win_prob - 0.5))

    # -- Avaintekijät --
    factors = _generate_factors(home_stats, away_stats, home_win_prob, predicted_total)

    return GamePrediction(
        game=game,
        home_win_prob=round(home_win_prob, 3),
        away_win_prob=round(away_win_prob, 3),
        predicted_total_goals=round(predicted_total, 1),
        over_5_prob=round(over_5_prob, 3),
        under_5_prob=round(1.0 - over_5_prob, 3),
        predicted_home_goals=round(lambda_home, 1),
        predicted_away_goals=round(lambda_away, 1),
        confidence=confidence,
        factors=factors,
    )


def _default_prediction(game: Game) -> GamePrediction:
    """Oletusennuste kun tilastoja ei ole saatavilla."""
    return GamePrediction(
        game=game,
        home_win_prob=0.5,
        away_win_prob=0.5,
        predicted_total_goals=5.5,
        over_5_prob=0.5,
        under_5_prob=0.5,
        predicted_home_goals=2.8,
        predicted_away_goals=2.7,
        confidence="low",
        factors=["Tilastoja ei saatavilla — oletusennuste"],
    )


def _team_strength(stats: TeamStats) -> float:
    """Laske joukkueen vahvuusindeksi (0-1 skaala)."""
    pts_pct = stats.points_pct

    # Maalierokerroin
    gf = stats.goals_for_per_game
    ga = stats.goals_against_per_game
    goal_ratio = gf / max(ga, 0.5)
    goal_factor = min(goal_ratio / 2.0, 1.0)  # normalisoi 0-1

    # Erikoistilanteet
    special_teams = (stats.pp_pct + stats.pk_pct) / 200.0  # normalisoi 0-1

    # Viimeaikainen vire (L10)
    recent_form = stats.last_10_wins / 10.0

    # Painotettu yhdistelmä
    strength = (
        pts_pct * 0.35
        + goal_factor * 0.25
        + recent_form * 0.25
        + special_teams * 0.15
    )
    return strength


def _expected_goals(
    attack_stats: TeamStats,
    defense_stats: TeamStats,
    is_home: bool,
) -> float:
    """Laske odotettu maalimäärä joukkueelle Poisson-lambdaksi."""
    # Joukkueen hyökkäysvoima vs vastustajan puolustus
    attack = attack_stats.goals_for_per_game
    defense = defense_stats.goals_against_per_game

    # NHL:n keskimääräinen maalimäärä per joukkue per peli (~3.1)
    league_avg = 3.1

    # Lambda = (joukkueen hyökkäys / liga-ka) * (vastustajan puolustus / liga-ka) * liga-ka
    lambda_goals = (attack / league_avg) * (defense / league_avg) * league_avg

    # Kotietu maaleihin (~+0.15 maalia kotona)
    if is_home:
        lambda_goals += 0.15

    return max(lambda_goals, 0.5)  # vähintään 0.5


def _over_under_probability(
    lambda_home: float,
    lambda_away: float,
    threshold: int = 5,
) -> float:
    """Laske P(yhteismaalit > threshold) Poisson-jakaumalla."""
    max_goals = 15
    p_home = poisson.pmf(np.arange(max_goals + 1), mu=lambda_home)
    p_away = poisson.pmf(np.arange(max_goals + 1), mu=lambda_away)
    joint = np.outer(p_home, p_away)

    # Summa kaikista (i, j) missä i + j > threshold
    prob_over = 0.0
    for i in range(max_goals + 1):
        for j in range(max_goals + 1):
            if i + j > threshold:
                prob_over += joint[i, j]

    return prob_over


def _sigmoid(x: float) -> float:
    """Logistinen sigmoidi-funktio."""
    return 1.0 / (1.0 + math.exp(-x))


def _confidence_level(
    home: TeamStats, away: TeamStats, prob_distance: float
) -> str:
    """Arvioi ennusteen luottamustaso."""
    total_games = home.games_played + away.games_played
    if total_games < 20:
        return "low"
    if prob_distance > 0.2:
        return "high"
    if prob_distance > 0.1:
        return "medium"
    return "low"


def _generate_factors(
    home: TeamStats,
    away: TeamStats,
    home_win_prob: float,
    predicted_total: float,
) -> list[str]:
    """Luo ihmisluettavat avaintekijät ennusteelle."""
    factors = []

    # Pisteet-%
    if home.points_pct > away.points_pct + 0.05:
        factors.append(f"{home.team_abbrev} vahvempi pisteet-%: {home.points_pct:.3f} vs {away.points_pct:.3f}")
    elif away.points_pct > home.points_pct + 0.05:
        factors.append(f"{away.team_abbrev} vahvempi pisteet-%: {away.points_pct:.3f} vs {home.points_pct:.3f}")

    # Maalivauhti
    factors.append(
        f"Maalit/ottelu: {home.team_abbrev} {home.goals_for_per_game:.1f} tehty, "
        f"{away.team_abbrev} {away.goals_for_per_game:.1f} tehty"
    )

    # Kotietu
    factors.append(f"Kotietu: {home.team_abbrev} pelaa kotona")

    # Viimeaikainen vire
    if home.last_10_wins >= 7:
        factors.append(f"{home.team_abbrev} kuumassa vireessä: {home.last_10_wins}-{home.last_10_losses} (L10)")
    if away.last_10_wins >= 7:
        factors.append(f"{away.team_abbrev} kuumassa vireessä: {away.last_10_wins}-{away.last_10_losses} (L10)")

    return factors
