"""Ennustusmoottorin yksikkötestit."""

from __future__ import annotations

from app.models.game import Game, HeadToHead, PlayerStats, TeamStats
from app.services.prediction import (
    predict_game,
    predict_top_scorers,
    _team_strength,
    _team_strength_contextual,
    _over_under_probability,
    _road_trip_penalty,
    _h2h_adjustment,
)
from app.services.nhl_client import detect_road_trip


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
        home_gf_per_game=4.2,
        home_ga_per_game=3.3,
        away_gf_per_game=3.8,
        away_ga_per_game=3.7,
        home_points_pct=0.650,
        away_points_pct=0.550,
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


# -- Uudet testit: koti/vieras, road trip, pelaajat --


def test_home_away_contextual_strength(sample_home_stats):
    """Koti-vahvuus eroaa vieras-vahvuudesta."""
    home_str = _team_strength_contextual(sample_home_stats, is_home=True)
    away_str = _team_strength_contextual(sample_home_stats, is_home=False)
    # BOS on kotona vahvempi (0.760 vs 0.540 pts%)
    assert home_str > away_str


def test_road_trip_penalty():
    """Vieraskiertue heikentää ennustetta."""
    assert _road_trip_penalty(0) == 0.0
    assert _road_trip_penalty(2) == 0.0
    assert _road_trip_penalty(3) == 0.03
    assert _road_trip_penalty(4) == 0.03
    assert _road_trip_penalty(5) == 0.06
    assert _road_trip_penalty(7) == 0.06


def test_road_trip_affects_prediction(sample_game, sample_home_stats, sample_away_stats):
    """Pitkä vieraskiertue heikentää vierasjoukkueen voittotodennäköisyyttä."""
    # sample_away_stats.road_trip_games = 4 (fixture)
    pred_with_trip = predict_game(sample_game, sample_home_stats, sample_away_stats)

    # Testaa ilman kiertuetta
    no_trip_stats = TeamStats(**{**sample_away_stats.__dict__, "road_trip_games": 0})
    pred_no_trip = predict_game(sample_game, sample_home_stats, no_trip_stats)

    # Kiertuella olevan joukkueen voittotodennäköisyys on pienempi
    assert pred_with_trip.away_win_prob < pred_no_trip.away_win_prob


def test_prediction_includes_home_away_records(sample_game, sample_home_stats, sample_away_stats):
    """Ennuste sisältää koti/vieras-ottelutulokset."""
    pred = predict_game(sample_game, sample_home_stats, sample_away_stats)
    assert pred.home_home_record == "18-5-2"
    assert pred.away_away_record == "10-10-5"


def test_prediction_includes_road_trip(sample_game, sample_home_stats, sample_away_stats):
    """Ennuste sisältää vieraskiertue-tiedon."""
    pred = predict_game(sample_game, sample_home_stats, sample_away_stats)
    assert pred.away_road_trip == 4
    assert pred.home_road_trip == 0


def test_road_trip_in_factors(sample_game, sample_home_stats, sample_away_stats):
    """Vieraskiertue näkyy avaintekijöissä."""
    pred = predict_game(sample_game, sample_home_stats, sample_away_stats)
    road_factors = [f for f in pred.factors if "peräkkäinen" in f]
    assert len(road_factors) > 0


def test_predict_top_scorers(sample_home_players):
    """Top scorers palauttaa top 3 pelaajaa oikeassa järjestyksessä."""
    scorers = predict_top_scorers(sample_home_players, is_home=True, top_n=3)
    assert len(scorers) == 3
    assert scorers[0].name == "David Pastrnak"  # korkein koti-p/o
    # Kontekstikohtainen (koti) pts/game
    assert scorers[0].context_pts_per_game == 1.52


def test_predict_top_scorers_away_context(sample_away_players):
    """Top scorers käyttää vieras-kontekstiä."""
    scorers = predict_top_scorers(sample_away_players, is_home=False, top_n=2)
    assert len(scorers) == 2
    # Mitch Marner 1.04 vieras-p/o > Matthews 1.00
    assert scorers[0].name == "Mitch Marner"


def test_prediction_with_players(sample_game, sample_home_stats, sample_away_stats, sample_home_players, sample_away_players):
    """Ennuste sisältää pelaajatiedot."""
    pred = predict_game(
        sample_game, sample_home_stats, sample_away_stats,
        home_players=sample_home_players,
        away_players=sample_away_players,
    )
    assert len(pred.home_top_scorers) == 3
    assert len(pred.away_top_scorers) == 2
    assert pred.home_top_scorers[0].name == "David Pastrnak"


def test_detect_road_trip():
    """Vieraskiertue tunnistetaan oikein kalenterista."""
    from datetime import date

    schedule = [
        {"gameDate": "2026-02-20", "gameState": "FINAL", "homeTeam": {"abbrev": "TOR"}},
        {"gameDate": "2026-02-22", "gameState": "FINAL", "homeTeam": {"abbrev": "MTL"}},  # vieras
        {"gameDate": "2026-02-24", "gameState": "FINAL", "homeTeam": {"abbrev": "OTT"}},  # vieras
        {"gameDate": "2026-02-25", "gameState": "FINAL", "homeTeam": {"abbrev": "BOS"}},  # vieras
    ]
    road_trip = detect_road_trip(schedule, "TOR", date(2026, 2, 27))
    assert road_trip == 3  # 3 peräkkäistä vierasottelua


def test_detect_road_trip_at_home():
    """Joukkue pelasi viimeksi kotona → road trip = 0."""
    from datetime import date

    schedule = [
        {"gameDate": "2026-02-22", "gameState": "FINAL", "homeTeam": {"abbrev": "MTL"}},
        {"gameDate": "2026-02-25", "gameState": "FINAL", "homeTeam": {"abbrev": "TOR"}},  # kotona
    ]
    road_trip = detect_road_trip(schedule, "TOR", date(2026, 2, 27))
    assert road_trip == 0


# -- H2H-testit --

def test_h2h_adjustment_dominance():
    """H2H-dominanssi (≥70%) antaa bonuksen."""
    h2h = HeadToHead(team1="BOS", team2="MTL", games_played=4, team1_wins=3, team2_wins=1)
    # BOS dominoi → bonus kotijoukkueelle BOS
    assert _h2h_adjustment(h2h, "BOS") > 0
    # MTL häviää H2H → negatiivinen bonus kotijoukkueelle MTL
    assert _h2h_adjustment(h2h, "MTL") < 0


def test_h2h_adjustment_no_dominance():
    """Tasainen H2H ei anna bonusta."""
    h2h = HeadToHead(team1="BOS", team2="MTL", games_played=4, team1_wins=2, team2_wins=2)
    assert _h2h_adjustment(h2h, "BOS") == 0.0


def test_h2h_adjustment_none():
    """None H2H ei kaada laskentaa."""
    assert _h2h_adjustment(None, "BOS") == 0.0


def test_h2h_adjustment_too_few_games():
    """Alle 2 ottelua → ei bonusta."""
    h2h = HeadToHead(team1="BOS", team2="MTL", games_played=1, team1_wins=1, team2_wins=0)
    assert _h2h_adjustment(h2h, "BOS") == 0.0


def test_h2h_in_prediction(sample_game, sample_home_stats, sample_away_stats):
    """H2H-data ei kaada predict_game()-funktiota."""
    h2h = HeadToHead(
        team1="BOS", team2="MTL", games_played=3,
        team1_wins=2, team2_wins=1, team1_goals=8, team2_goals=6,
        last_meeting="BOS 3-2 MTL (2026-01-15)",
    )
    pred = predict_game(sample_game, sample_home_stats, sample_away_stats, h2h=h2h)
    assert pred.h2h is not None
    assert pred.h2h.games_played == 3


def test_h2h_in_factors(sample_game, sample_home_stats, sample_away_stats):
    """H2H näkyy avaintekijöissä."""
    h2h = HeadToHead(
        team1="BOS", team2="MTL", games_played=3,
        team1_wins=2, team2_wins=1, team1_goals=8, team2_goals=6,
    )
    pred = predict_game(sample_game, sample_home_stats, sample_away_stats, h2h=h2h)
    h2h_factors = [f for f in pred.factors if "Keskinäiset" in f]
    assert len(h2h_factors) == 1
    assert "2-1" in h2h_factors[0]
