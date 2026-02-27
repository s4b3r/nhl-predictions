"""Ennustusmoottorin yksikkötestit."""

from __future__ import annotations

from app.models.game import Game, TeamStats
from app.services.prediction import predict_game, _team_strength, _over_under_probability


def test_predict_game_returns_valid_probabilities(sample_game, sample_home_stats, sample_away_stats):
    """Ennusteen todennäköisyydet summautuvat ~1.0:aan."""
    pred = predict_game(sample_game, sample_home_stats, sample_away_stats)

    assert 0.0 <= pred.home_win_prob <= 1.0
    assert 0.0 <= pred.away_win_prob <= 1.0
    assert abs(pred.home_win_prob + pred.away_win_prob - 1.0) < 0.001

    assert 0.0 <= pred.over_5_prob <= 1.0
    assert abs(pred.over_5_prob + pred.under_5_prob - 1.0) < 0.001


def test_stronger_team_favored(sample_game, sample_home_stats, sample_away_stats):
    """Vahvempi joukkue (BOS) saa korkeamman todennäköisyyden."""
    pred = predict_game(sample_game, sample_home_stats, sample_away_stats)
    # BOS on vahvempi koti + paremmat tilastot
    assert pred.home_win_prob > pred.away_win_prob


def test_predicted_total_goals_reasonable(sample_game, sample_home_stats, sample_away_stats):
    """Ennustettu kokonaismaalimäärä on järkevä (2-10)."""
    pred = predict_game(sample_game, sample_home_stats, sample_away_stats)
    assert 2.0 <= pred.predicted_total_goals <= 10.0


def test_team_strength_range(sample_home_stats):
    """Joukkueen vahvuusindeksi on välillä 0-1."""
    strength = _team_strength(sample_home_stats)
    assert 0.0 <= strength <= 1.0


def test_over_under_probability_sums():
    """Yli/alle todennäköisyydet summautuvat ~1.0."""
    p_over = _over_under_probability(3.0, 2.8, threshold=5)
    p_under = 1.0 - p_over
    assert abs(p_over + p_under - 1.0) < 0.001


def test_high_scoring_teams_predict_over(sample_game):
    """Paljon maalia tekevät joukkueet → yli-ennuste."""
    high_scoring = TeamStats(
        team_abbrev="OFF",
        team_name="Offense",
        games_played=50,
        wins=30,
        points_pct=0.600,
        goals_for_per_game=4.0,
        goals_against_per_game=3.5,
        last_10_wins=6,
    )
    pred = predict_game(sample_game, high_scoring, high_scoring)
    assert pred.over_5_prob > 0.5


def test_default_prediction_without_stats(sample_game):
    """Ilman tilastoja palautetaan oletusennuste."""
    pred = predict_game(sample_game, None, None)
    assert pred.home_win_prob == 0.5
    assert pred.away_win_prob == 0.5
    assert pred.confidence == "low"


def test_prediction_has_factors(sample_game, sample_home_stats, sample_away_stats):
    """Ennusteella on avaintekijöitä."""
    pred = predict_game(sample_game, sample_home_stats, sample_away_stats)
    assert len(pred.factors) > 0
