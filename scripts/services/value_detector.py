"""Ylikerroin-tunnistus: löydä arvovedot vertaamalla mallin ennusteita kertoimiin."""
from __future__ import annotations

from dataclasses import dataclass

# Vähimmäisreuna arvovedolle (3%)
EDGE_THRESHOLD = 0.03
# Fractional Kelly (25%)
KELLY_FRACTION = 0.25


@dataclass
class ValueBet:
    """Tunnistettu arvovetokohde."""

    game_id: int | None
    home: str
    away: str
    bet_type: str  # "moneyline" tai "over_under"
    selection: str  # joukkue tai "over"/"under"
    predicted_prob: float
    best_odds: float
    implied_prob: float
    edge: float  # predicted_prob * odds - 1
    kelly_pct: float  # suositeltu panos-%
    bookmaker: str


def implied_probability(decimal_odds: float) -> float:
    """Laske implisiittinen todennäköisyys desimaalikertoimen perusteella."""
    if decimal_odds <= 1.0:
        return 1.0
    return 1.0 / decimal_odds


def calculate_edge(predicted_prob: float, decimal_odds: float) -> float:
    """Laske arvoetu (edge): predicted_prob * odds - 1."""
    return predicted_prob * decimal_odds - 1.0


def kelly_stake(edge: float, decimal_odds: float, fraction: float = KELLY_FRACTION) -> float:
    """Laske Kelly Criterion -panos prosentteina (fraktionaali)."""
    if decimal_odds <= 1.0 or edge <= 0:
        return 0.0
    kelly = edge / (decimal_odds - 1.0)
    return max(0.0, kelly * fraction)


def detect_value_bets(predictions: list[dict], odds_data: list[dict]) -> list[ValueBet]:
    """Etsi arvovedot vertaamalla ennusteita kertoimiin.

    predictions: lista dictejä docs/data/predictions/*.json -tiedostosta
    odds_data: lista dictejä docs/data/odds/*.json -tiedostosta
    """
    value_bets = []

    # Indeksoi kertoimet joukkuepareittain
    odds_by_teams = {}
    for game_odds in odds_data:
        key = (game_odds.get("home", ""), game_odds.get("away", ""))
        odds_by_teams[key] = game_odds

    for pred in predictions:
        home = pred.get("home", "")
        away = pred.get("away", "")
        game_odds = odds_by_teams.get((home, away))
        if not game_odds:
            continue

        bookmakers = game_odds.get("bookmakers", [])
        if not bookmakers:
            continue

        # Moneyline — kotijoukkue
        p_home = pred.get("p_home_win", 0)
        best_home_odds = max((b.get("ml_home", 0) for b in bookmakers), default=0)
        best_home_bm = ""
        for b in bookmakers:
            if b.get("ml_home") == best_home_odds:
                best_home_bm = b.get("key", "")

        if best_home_odds > 1.0 and p_home > 0:
            edge_home = calculate_edge(p_home, best_home_odds)
            if edge_home > EDGE_THRESHOLD:
                value_bets.append(
                    ValueBet(
                        game_id=pred.get("game_id"),
                        home=home,
                        away=away,
                        bet_type="moneyline",
                        selection=home,
                        predicted_prob=round(p_home, 3),
                        best_odds=best_home_odds,
                        implied_prob=round(implied_probability(best_home_odds), 3),
                        edge=round(edge_home, 3),
                        kelly_pct=round(kelly_stake(edge_home, best_home_odds), 3),
                        bookmaker=best_home_bm,
                    )
                )

        # Moneyline — vierasjoukkue
        p_away = pred.get("p_away_win", 0)
        best_away_odds = max((b.get("ml_away", 0) for b in bookmakers), default=0)
        best_away_bm = ""
        for b in bookmakers:
            if b.get("ml_away") == best_away_odds:
                best_away_bm = b.get("key", "")

        if best_away_odds > 1.0 and p_away > 0:
            edge_away = calculate_edge(p_away, best_away_odds)
            if edge_away > EDGE_THRESHOLD:
                value_bets.append(
                    ValueBet(
                        game_id=pred.get("game_id"),
                        home=home,
                        away=away,
                        bet_type="moneyline",
                        selection=away,
                        predicted_prob=round(p_away, 3),
                        best_odds=best_away_odds,
                        implied_prob=round(implied_probability(best_away_odds), 3),
                        edge=round(edge_away, 3),
                        kelly_pct=round(kelly_stake(edge_away, best_away_odds), 3),
                        bookmaker=best_away_bm,
                    )
                )

        # Over/Under
        over_prob = pred.get("over_5_prob", 0)
        under_prob = pred.get("under_5_prob", 0) or (1.0 - over_prob)

        best_over_odds = max((b.get("over_odds", 0) for b in bookmakers), default=0)
        best_under_odds = max((b.get("under_odds", 0) for b in bookmakers), default=0)

        if best_over_odds > 1.0 and over_prob > 0:
            edge_over = calculate_edge(over_prob, best_over_odds)
            if edge_over > EDGE_THRESHOLD:
                bm = next((b.get("key", "") for b in bookmakers if b.get("over_odds") == best_over_odds), "")
                value_bets.append(
                    ValueBet(
                        game_id=pred.get("game_id"),
                        home=home,
                        away=away,
                        bet_type="over_under",
                        selection="over",
                        predicted_prob=round(over_prob, 3),
                        best_odds=best_over_odds,
                        implied_prob=round(implied_probability(best_over_odds), 3),
                        edge=round(edge_over, 3),
                        kelly_pct=round(kelly_stake(edge_over, best_over_odds), 3),
                        bookmaker=bm,
                    )
                )

        if best_under_odds > 1.0 and under_prob > 0:
            edge_under = calculate_edge(under_prob, best_under_odds)
            if edge_under > EDGE_THRESHOLD:
                bm = next((b.get("key", "") for b in bookmakers if b.get("under_odds") == best_under_odds), "")
                value_bets.append(
                    ValueBet(
                        game_id=pred.get("game_id"),
                        home=home,
                        away=away,
                        bet_type="over_under",
                        selection="under",
                        predicted_prob=round(under_prob, 3),
                        best_odds=best_under_odds,
                        implied_prob=round(implied_probability(best_under_odds), 3),
                        edge=round(edge_under, 3),
                        kelly_pct=round(kelly_stake(edge_under, best_under_odds), 3),
                        bookmaker=bm,
                    )
                )

    # Järjestä reunan mukaan (suurin ensin)
    value_bets.sort(key=lambda v: v.edge, reverse=True)
    return value_bets
