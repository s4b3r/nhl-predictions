"""Ennusteiden selvitys: vertaa ennusteita todellisiin tuloksiin ja pisteyttää ne."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass
class GameSettlement:
    """Yksittäisen ottelun tuloksen arviointi."""

    game_id: int
    home: str
    away: str
    predicted_winner: str
    actual_winner: str  # Lopullinen voittaja (OT/SO mukaan lukien)
    ml_correct: bool  # Voittajaennuste oikein (varsinainen aika)
    predicted_ou: str  # "over" tai "under"
    actual_total: int
    ou_correct: bool
    p_home_win: float
    brier_component: float  # (p - outcome)²
    period_type: str = "REG"  # REG, OT, SO
    is_overtime: bool = False  # True jos peli ratkesi JA/VL:ssa
    regulation_result: str = ""  # "home", "away" tai "draw"


@dataclass
class DailySettlement:
    """Päivän ennusteiden tulokset."""

    date: str
    games: list[GameSettlement]
    total_games: int
    ml_correct: int  # Varsinaisen ajan voittaja oikein (OT-pelit = väärin)
    ou_correct: int
    brier_score: float  # brier-komponenttien keskiarvo
    ot_games: int = 0  # JA/VL-pelejä
    draws: int = 0  # Varsinaisen ajan tasapelejä (= ot_games)


def _load_json(path: Path) -> dict | list | None:
    """Lataa JSON-tiedosto. Palauttaa None jos tiedostoa ei löydy."""
    if not path.exists():
        return None
    with open(path, encoding="utf-8") as f:
        return json.loads(f.read())


def _settle_game(prediction: dict, result: dict) -> GameSettlement:
    """Selvitä yksittäisen ottelun ennuste todellista tulosta vasten.

    Tasapelilogiikka: jos peli ratkesi jatkoajalla (OT) tai voittolaukauksilla (SO),
    varsinaisen ajan tulos on tasapeli. Voittajaennuste on oikein vain jos
    peli ratkesi varsinaisella peliajalla ja ennustettu joukkue voitti.
    """
    home = prediction["home"]
    away = prediction["away"]
    predicted_winner = prediction.get("pick_ml", prediction.get("predicted_winner", ""))
    p_home_win = float(prediction["p_home_win"])

    home_score = int(result["home_score"])
    away_score = int(result["away_score"])
    actual_total = home_score + away_score
    actual_winner = home if home_score > away_score else away

    # Ottelun ratkaisutyyppi — vanhat JSON:t eivät sisällä kenttää
    period_type = result.get("period_type", "REG")
    is_overtime = period_type in ("OT", "SO")

    # Varsinaisen ajan tulos: JA/VL-peleissä tasapeli
    if is_overtime:
        regulation_result = "draw"
    elif home_score > away_score:
        regulation_result = "home"
    else:
        regulation_result = "away"

    # ML-ennuste: oikein vain jos varsinaisella ajalla ennustettu joukkue voitti
    if is_overtime:
        # Peli päättyi tasan varsinaisella ajalla → ennuste väärin (tasapeli)
        ml_correct = False
    else:
        ml_correct = predicted_winner == actual_winner

    predicted_ou = prediction.get("pick_ou", prediction.get("predicted_ou", "under"))
    # Yli/alle-raja on 5 maalia (huom: OT/SO-maalit lasketaan mukaan)
    ou_correct = (predicted_ou == "over" and actual_total > 5) or (
        predicted_ou == "under" and actual_total <= 5
    )

    # Brier-komponentti: JA/VL-peleissä kotijoukkueen tulos = 0.5 (tasapeli)
    if is_overtime:
        outcome = 0.5
    elif home_score > away_score:
        outcome = 1.0
    else:
        outcome = 0.0
    brier_component = (p_home_win - outcome) ** 2

    return GameSettlement(
        game_id=int(prediction["game_id"]),
        home=home,
        away=away,
        predicted_winner=predicted_winner,
        actual_winner=actual_winner,
        ml_correct=ml_correct,
        predicted_ou=predicted_ou,
        actual_total=actual_total,
        ou_correct=ou_correct,
        p_home_win=p_home_win,
        brier_component=brier_component,
        period_type=period_type,
        is_overtime=is_overtime,
        regulation_result=regulation_result,
    )


def settle_date(date_str: str, data_dir: Path) -> DailySettlement | None:
    """Selvitä yhden päivän ennusteet todellisia tuloksia vasten.

    Lukee ennusteet tiedostosta data_dir/predictions/YYYY-MM-DD.json
    ja tulokset tiedostosta data_dir/results/YYYY-MM-DD.json.
    Palauttaa None jos jompikumpi tiedosto puuttuu.
    """
    predictions_path = data_dir / "predictions" / f"{date_str}.json"
    results_path = data_dir / "results" / f"{date_str}.json"

    predictions = _load_json(predictions_path)
    results = _load_json(results_path)

    if predictions is None or results is None:
        return None

    # JSON-tiedostot sisältävät {"date": ..., "games": [...]} -rakenteen
    pred_games = predictions.get("games", []) if isinstance(predictions, dict) else predictions
    result_games = results.get("games", []) if isinstance(results, dict) else results

    # Indeksoi tulokset game_id:n mukaan nopeaa hakua varten
    results_by_id = {int(r["game_id"]): r for r in result_games}

    settlements: list[GameSettlement] = []
    for pred in pred_games:
        game_id = int(pred["game_id"])
        result = results_by_id.get(game_id)
        if result is None:
            continue
        settlements.append(_settle_game(pred, result))

    if not settlements:
        return None

    ml_correct = sum(1 for g in settlements if g.ml_correct)
    ou_correct = sum(1 for g in settlements if g.ou_correct)
    brier_score = sum(g.brier_component for g in settlements) / len(settlements)
    ot_games = sum(1 for g in settlements if g.is_overtime)

    return DailySettlement(
        date=date_str,
        games=settlements,
        total_games=len(settlements),
        ml_correct=ml_correct,
        ou_correct=ou_correct,
        brier_score=brier_score,
        ot_games=ot_games,
        draws=ot_games,  # JA/VL-pelit = varsinaisen ajan tasapelit
    )
