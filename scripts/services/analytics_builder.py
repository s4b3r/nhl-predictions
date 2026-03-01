"""Analytiikan koostaminen: kerää selvitystiedot yhteenvedoksi tarkkuussivua varten."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

from .settlement import DailySettlement, settle_date

# Kalibrointiluokat ennustetodennäköisyyksille
CALIBRATION_BINS: list[tuple[str, float, float]] = [
    ("50-55%", 0.50, 0.55),
    ("55-60%", 0.55, 0.60),
    ("60-65%", 0.60, 0.65),
    ("65-70%", 0.65, 0.70),
    ("70-75%", 0.70, 0.75),
    ("75%+", 0.75, 1.01),
]


def _find_settleable_dates(data_dir: Path) -> list[str]:
    """Etsi päivämäärät joille löytyy sekä ennuste- että tulostiedostot."""
    predictions_dir = data_dir / "predictions"
    results_dir = data_dir / "results"

    if not predictions_dir.exists() or not results_dir.exists():
        return []

    prediction_dates = {p.stem for p in predictions_dir.glob("*.json")}
    result_dates = {r.stem for r in results_dir.glob("*.json")}

    # Vain päivämäärät joille löytyy molemmat tiedostot
    common = sorted(prediction_dates & result_dates)
    return common


def _build_calibration(settlements: list[DailySettlement]) -> list[dict]:
    """Laske kalibraatiotilastot ennustetodennäköisyysluokittain."""
    bins: dict[str, list[tuple[float, float]]] = {label: [] for label, _, _ in CALIBRATION_BINS}

    for daily in settlements:
        for game in daily.games:
            # Käytä aina suurempaa todennäköisyyttä (ennustetun voittajan puolelta)
            p = game.p_home_win if game.predicted_winner == game.home else 1.0 - game.p_home_win
            outcome = 1.0 if game.ml_correct else 0.0

            for label, low, high in CALIBRATION_BINS:
                if low <= p < high:
                    bins[label].append((p, outcome))
                    break

    calibration = []
    for label, low, high in CALIBRATION_BINS:
        entries = bins[label]
        if not entries:
            continue
        predicted_avg = sum(p for p, _ in entries) / len(entries)
        actual_pct = sum(o for _, o in entries) / len(entries)
        calibration.append(
            {
                "bin": label,
                "predicted_avg": round(predicted_avg, 3),
                "actual_pct": round(actual_pct, 3),
                "count": len(entries),
            }
        )

    return calibration


def _build_recent_stats(settlements: list[DailySettlement], days: int = 7) -> dict:
    """Laske viimeisten N päivän tilastot."""
    cutoff = (date.today() - timedelta(days=days)).isoformat()
    recent = [s for s in settlements if s.date > cutoff]

    if not recent:
        return {
            "games": 0,
            "ml_accuracy": 0.0,
            "ou_accuracy": 0.0,
            "brier_score": 0.0,
            "ot_games": 0,
            "draw_rate": 0.0,
        }

    total_games = sum(s.total_games for s in recent)
    ml_correct = sum(s.ml_correct for s in recent)
    ou_correct = sum(s.ou_correct for s in recent)
    ot_games = sum(s.ot_games for s in recent)

    # Brier-pistemäärä lasketaan ottelukohtaisesti
    all_brier = [g.brier_component for s in recent for g in s.games]
    brier_score = sum(all_brier) / len(all_brier) if all_brier else 0.0

    return {
        "games": total_games,
        "ml_accuracy": round(ml_correct / total_games, 3) if total_games else 0.0,
        "ou_accuracy": round(ou_correct / total_games, 3) if total_games else 0.0,
        "brier_score": round(brier_score, 3),
        "ot_games": ot_games,
        "draw_rate": round(ot_games / total_games, 3) if total_games else 0.0,
    }


def build_analytics(data_dir: Path) -> dict:
    """Kokoa analytiikkayhteenveto kaikista selvitetyistä ennusteista.

    Skannaa kaikki päivämäärät joille löytyy sekä ennuste- että
    tulostiedostot, suorittaa selvityksen ja koostaa yhteenvedon.
    """
    dates = _find_settleable_dates(data_dir)
    settlements: list[DailySettlement] = []

    for date_str in dates:
        result = settle_date(date_str, data_dir)
        if result is not None:
            settlements.append(result)

    if not settlements:
        return {
            "updated": date.today().isoformat(),
            "total_games": 0,
            "ml_correct": 0,
            "ml_accuracy": 0.0,
            "ou_correct": 0,
            "ou_accuracy": 0.0,
            "brier_score": 0.0,
            "ot_games": 0,
            "draws": 0,
            "draw_rate": 0.0,
            "reg_games": 0,
            "reg_ml_accuracy": 0.0,
            "daily": [],
            "calibration": [],
            "recent_7d": {
                "games": 0,
                "ml_accuracy": 0.0,
                "ou_accuracy": 0.0,
                "brier_score": 0.0,
                "ot_games": 0,
                "draw_rate": 0.0,
            },
        }

    total_games = sum(s.total_games for s in settlements)
    ml_correct = sum(s.ml_correct for s in settlements)
    ou_correct = sum(s.ou_correct for s in settlements)
    ot_games = sum(s.ot_games for s in settlements)
    draws = sum(s.draws for s in settlements)
    reg_games = total_games - ot_games

    # Kokonais-Brier lasketaan kaikista otteluista
    all_brier = [g.brier_component for s in settlements for g in s.games]
    brier_score = sum(all_brier) / len(all_brier) if all_brier else 0.0

    # Varsinaisen ajan tarkkuus (vain REG-pelit)
    reg_ml_correct = sum(
        1 for s in settlements for g in s.games if g.ml_correct and not g.is_overtime
    )
    reg_ml_accuracy = round(reg_ml_correct / reg_games, 3) if reg_games else 0.0

    daily = [
        {
            "date": s.date,
            "games": s.total_games,
            "ml_correct": s.ml_correct,
            "ou_correct": s.ou_correct,
            "brier": round(s.brier_score, 3),
            "ot_games": s.ot_games,
            "draws": s.draws,
        }
        for s in settlements
    ]

    return {
        "updated": date.today().isoformat(),
        "total_games": total_games,
        "ml_correct": ml_correct,
        "ml_accuracy": round(ml_correct / total_games, 3) if total_games else 0.0,
        "ou_correct": ou_correct,
        "ou_accuracy": round(ou_correct / total_games, 3) if total_games else 0.0,
        "brier_score": round(brier_score, 3),
        "ot_games": ot_games,
        "draws": draws,
        "draw_rate": round(draws / total_games, 3) if total_games else 0.0,
        "reg_games": reg_games,
        "reg_ml_accuracy": reg_ml_accuracy,
        "daily": daily,
        "calibration": _build_calibration(settlements),
        "recent_7d": _build_recent_stats(settlements, days=7),
    }
