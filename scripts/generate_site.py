#!/usr/bin/env python3
"""Generoi staattinen sivusto docs/-kansioon GitHub Pages -julkaisua varten."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import shutil
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

# Lisää projektin juuri sys.path:iin jotta app-paketti löytyy
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from jinja2 import Environment, FileSystemLoader

from app.config import Settings
from app.models.game import PlayerStats
from app.services.cache import Cache
from app.services.game_service import GameService
from app.services.nhl_client import NHLClient
from scripts.services.analytics_builder import build_analytics

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

DOCS_DIR = PROJECT_ROOT / "docs"
TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"


def get_jinja_env() -> Environment:
    """Luo Jinja2-ympäristö staattisille templateille."""
    return Environment(
        loader=FileSystemLoader(str(TEMPLATES_DIR)),
        autoescape=True,
    )


async def fetch_predictions(
    service: GameService, game_date: date
) -> list:
    """Hae ennusteet päivälle, palauta tyhjä lista virhetilanteessa."""
    try:
        return await service.get_predictions(game_date)
    except Exception:
        logger.exception("Ennusteiden haku epäonnistui: %s", game_date)
        return []


async def fetch_standings(service: GameService) -> list:
    """Hae sarjataulukko."""
    try:
        return await service.get_standings()
    except Exception:
        logger.exception("Sarjataulukon haku epäonnistui")
        return []


async def fetch_player_stats(
    service: GameService, team_abbrevs: set[str]
) -> dict[str, list[PlayerStats]]:
    """Hae pelaajatilastot päivän joukkueille."""
    result: dict[str, list[PlayerStats]] = {}
    for abbrev in sorted(team_abbrevs):
        try:
            players = await service.get_team_player_stats(abbrev)
            result[abbrev] = players
        except Exception:
            logger.warning("Pelaajatilastot epäonnistui: %s", abbrev)
            result[abbrev] = []
    return result


def group_standings_by_division(entries: list) -> dict[str, list]:
    """Ryhmittele sarjataulukko divisioonittain."""
    divisions: dict[str, list] = defaultdict(list)
    for entry in entries:
        div_key = f"{entry.conference} — {entry.division}"
        divisions[div_key].append(entry)
    # Järjestä joukkueet pisteillä divisioonan sisällä
    for teams in divisions.values():
        teams.sort(key=lambda t: t.points, reverse=True)
    return dict(divisions)


def render_index_page(
    env: Environment,
    predictions: list,
    game_date: date,
    today: date,
    generated_at: str,
    error_message: str = "",
) -> str:
    """Renderöi ottelusivun HTML."""
    template = env.get_template("index_static.html")
    prev_date = (game_date - timedelta(days=1)).isoformat()
    next_date = (game_date + timedelta(days=1)).isoformat()
    return template.render(
        predictions=predictions,
        game_date=game_date,
        today=today.isoformat(),
        prev_date=prev_date,
        next_date=next_date,
        generated_at=generated_at,
        active_page="games",
        error_message=error_message,
    )


def render_standings_page(
    env: Environment,
    entries: list,
    generated_at: str,
) -> str:
    """Renderöi sarjataulukkosivun HTML."""
    template = env.get_template("standings_static.html")
    divisions = group_standings_by_division(entries)
    return template.render(
        divisions=divisions,
        generated_at=generated_at,
        active_page="standings",
    )


def render_players_page(
    env: Environment,
    team_players: dict[str, list[PlayerStats]],
    generated_at: str,
) -> str:
    """Renderöi pelaajasivun HTML."""
    template = env.get_template("players_static.html")
    return template.render(
        team_players=team_players,
        generated_at=generated_at,
        active_page="players",
    )


def render_about_page(env: Environment, generated_at: str) -> str:
    """Renderöi tietoa-sivun HTML."""
    template = env.get_template("about_static.html")
    return template.render(
        generated_at=generated_at,
        active_page="about",
    )


def render_accuracy_page(
    env: Environment,
    analytics: dict,
    generated_at: str,
) -> str:
    """Renderöi tarkkuussivun HTML."""
    template = env.get_template("tarkkuus_static.html")
    return template.render(
        analytics=analytics,
        generated_at=generated_at,
        active_page="tarkkuus",
    )


def render_vedot_page(
    env: Environment,
    predictions: list,
    generated_at: str,
) -> str:
    """Renderöi vetosivun HTML."""
    template = env.get_template("vedot_static.html")
    return template.render(
        predictions=predictions,
        generated_at=generated_at,
        active_page="vedot",
    )


def render_historia_page(
    env: Environment,
    predictions: list,
    generated_at: str,
) -> str:
    """Renderöi vetohistoriasivun HTML."""
    template = env.get_template("historia_static.html")
    return template.render(
        predictions=predictions,
        generated_at=generated_at,
        active_page="historia",
    )


def render_ylikerroin_page(
    env: Environment,
    value_bets: list,
    generated_at: str,
) -> str:
    """Renderöi ylikerroin-sivun HTML."""
    template = env.get_template("ylikerroin_static.html")
    return template.render(
        value_bets=value_bets,
        generated_at=generated_at,
        active_page="ylikerroin",
    )


def write_file(path: Path, content: str) -> None:
    """Kirjoita tiedosto ja luo kansiot tarvittaessa."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    logger.info("Kirjoitettu: %s", path)


def save_prediction_snapshot(
    predictions: list,
    game_date: date,
    output_dir: Path,
    generated_at_iso: str,
) -> bool:
    """Tallenna otteluennusteet JSON-tilannekuvana."""
    output_dir.mkdir(parents=True, exist_ok=True)
    snapshot_path = output_dir / f"{game_date.isoformat()}.json"
    games = []
    for pred in predictions:
        pick_ml = (
            pred.game.home_team_abbrev
            if pred.home_win_prob >= pred.away_win_prob
            else pred.game.away_team_abbrev
        )
        pick_ou = "over" if pred.predicted_total_goals > 5 else "under"
        games.append(
            {
                "game_id": pred.game.game_id,
                "home": pred.game.home_team_abbrev,
                "away": pred.game.away_team_abbrev,
                "p_home_win": pred.home_win_prob,
                "p_away_win": pred.away_win_prob,
                "predicted_total": pred.predicted_total_goals,
                "predicted_home_goals": pred.predicted_home_goals,
                "predicted_away_goals": pred.predicted_away_goals,
                "pick_ml": pick_ml,
                "pick_ou": pick_ou,
                "confidence": pred.confidence,
                "over_5_prob": pred.over_5_prob,
                "under_5_prob": pred.under_5_prob,
            }
        )
    payload = {
        "date": game_date.isoformat(),
        "generated_at": generated_at_iso,
        "games": games,
    }
    snapshot_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    logger.info("Ennustesnapshot tallennettu: %s", snapshot_path)
    return bool(games)


def save_results_snapshot(predictions: list, game_date: date, output_dir: Path) -> bool:
    """Tallenna päättyneiden otteluiden tulokset JSON-tilannekuvana."""
    output_dir.mkdir(parents=True, exist_ok=True)
    snapshot_path = output_dir / f"{game_date.isoformat()}.json"
    final_games = []
    for pred in predictions:
        if pred.game.game_state not in {"FINAL", "OFF"}:
            continue
        home_score = pred.game.home_score
        away_score = pred.game.away_score
        winner = (
            pred.game.home_team_abbrev
            if home_score > away_score
            else pred.game.away_team_abbrev
        )
        final_games.append(
            {
                "game_id": pred.game.game_id,
                "home": pred.game.home_team_abbrev,
                "away": pred.game.away_team_abbrev,
                "home_score": home_score,
                "away_score": away_score,
                "winner": winner,
                "total_goals": home_score + away_score,
                "period_type": pred.game.period_type,  # REG, OT, SO
                "status": pred.game.game_state,
            }
        )
    if not final_games:
        return False
    payload = {"date": game_date.isoformat(), "games": final_games}
    snapshot_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    logger.info("Tulossnapshot tallennettu: %s", snapshot_path)
    return True


def save_data_index(
    available_dates: list[str],
    predictions_available: list[str],
    results_available: list[str],
    output_path: Path,
) -> None:
    """Tallenna dataindeksi saatavilla olevista päivistä."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "latest": available_dates[-1] if available_dates else "",
        "available_dates": available_dates,
        "predictions_available": predictions_available,
        "results_available": results_available,
    }
    output_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    logger.info("Dataindeksi tallennettu: %s", output_path)


def copy_static_assets() -> None:
    """Kopioi staattiset tiedostot docs/static/-kansioon."""
    src = PROJECT_ROOT / "app" / "static"
    dst = DOCS_DIR / "static"
    if dst.exists():
        shutil.rmtree(dst)
    if src.exists():
        shutil.copytree(src, dst)
        logger.info("Staattiset tiedostot kopioitu: %s → %s", src, dst)
    else:
        logger.warning("Staattisia tiedostoja ei löytynyt: %s", src)


async def main() -> None:
    """Pääfunktio: hae data ja generoi sivusto."""
    logger.info("Aloitetaan staattisen sivuston generointi...")

    today = date.today()
    yesterday = today - timedelta(days=1)
    tomorrow = today + timedelta(days=1)
    dates = [yesterday, today, tomorrow]

    generated_at = today.strftime("%d.%m.%Y") + " (automaattinen päivitys)"
    generated_at_iso = (
        datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )
    data_dir = DOCS_DIR / "data"
    predictions_data_dir = data_dir / "predictions"
    results_data_dir = data_dir / "results"

    # Alusta palvelut
    settings = Settings()
    cache = Cache(settings.nhl_cache_db)
    await cache.init()
    nhl_client = NHLClient(settings)
    service = GameService(nhl_client, cache, settings)

    env = get_jinja_env()

    # Valmistele docs/-kansio
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    predictions_data_dir.mkdir(parents=True, exist_ok=True)
    results_data_dir.mkdir(parents=True, exist_ok=True)

    error_messages: dict[str, str] = {}

    # Hae ennusteet kaikille päiville
    all_predictions: dict[str, list] = {}
    for d in dates:
        try:
            preds = await fetch_predictions(service, d)
            all_predictions[d.isoformat()] = preds
        except Exception as e:
            logger.error("Virhe päivän %s ennusteissa: %s", d, e)
            all_predictions[d.isoformat()] = []
            error_messages[d.isoformat()] = f"Tietojen haku epäonnistui: {e}"

    predictions_available: list[str] = []
    results_available: list[str] = []
    for d in dates:
        date_key = d.isoformat()
        preds = all_predictions.get(date_key, [])
        if save_prediction_snapshot(preds, d, predictions_data_dir, generated_at_iso):
            predictions_available.append(date_key)
        if save_results_snapshot(preds, d, results_data_dir):
            results_available.append(date_key)
    available_dates = sorted(set(predictions_available) | set(results_available))
    save_data_index(
        available_dates=available_dates,
        predictions_available=predictions_available,
        results_available=results_available,
        output_path=data_dir / "index.json",
    )

    # Hae sarjataulukko
    standings = await fetch_standings(service)

    # Kerää päivän joukkueet pelaajatilastoja varten
    today_teams: set[str] = set()
    for pred in all_predictions.get(today.isoformat(), []):
        today_teams.add(pred.game.home_team_abbrev)
        today_teams.add(pred.game.away_team_abbrev)

    # Hae pelaajatilastot
    team_players = await fetch_player_stats(service, today_teams)

    # Generoi ottelusivut
    for d in dates:
        preds = all_predictions.get(d.isoformat(), [])
        err = error_messages.get(d.isoformat(), "")
        html = render_index_page(env, preds, d, today, generated_at, err)
        write_file(DOCS_DIR / f"index_{d.isoformat()}.html", html)

    # Kopioi tämän päivän sivu myös index.html:ksi
    today_html = render_index_page(
        env,
        all_predictions.get(today.isoformat(), []),
        today,
        today,
        generated_at,
        error_messages.get(today.isoformat(), ""),
    )
    write_file(DOCS_DIR / "index.html", today_html)

    # Sarjataulukko
    standings_html = render_standings_page(env, standings, generated_at)
    write_file(DOCS_DIR / "standings.html", standings_html)

    # Pelaajat
    players_html = render_players_page(env, team_players, generated_at)
    write_file(DOCS_DIR / "players.html", players_html)

    # Tietoa
    about_html = render_about_page(env, generated_at)
    write_file(DOCS_DIR / "about.html", about_html)

    # Vedot
    today_preds = all_predictions.get(today.isoformat(), [])
    vedot_html = render_vedot_page(env, today_preds, generated_at)
    write_file(DOCS_DIR / "vedot.html", vedot_html)

    # Vetohistoria
    historia_html = render_historia_page(env, today_preds, generated_at)
    write_file(DOCS_DIR / "historia.html", historia_html)

    # Ylikerroin (arvovetokohteet)
    value_bets: list = []
    odds_api_key = os.environ.get("ODDS_API_KEY", "")
    if odds_api_key:
        try:
            from scripts.services.odds_client import OddsClient
            from scripts.services.value_detector import detect_value_bets as detect_values

            odds_client = OddsClient(api_key=odds_api_key)
            all_odds_objects = await odds_client.get_nhl_odds()
            await odds_client.close()

            # Muunna dataclass-oliot sanakirjoiksi
            from dataclasses import asdict
            all_odds = [asdict(o) for o in all_odds_objects]

            # Tallenna kertoimet
            odds_data_dir = data_dir / "odds"
            odds_data_dir.mkdir(parents=True, exist_ok=True)
            odds_snapshot_path = odds_data_dir / f"{today.isoformat()}.json"
            odds_snapshot_path.write_text(
                json.dumps(all_odds, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            logger.info("Kertoimet tallennettu: %s", odds_snapshot_path)

            # Tunnista arvovetokohteet
            predictions_json_path = predictions_data_dir / f"{today.isoformat()}.json"
            if predictions_json_path.exists():
                today_preds_raw = json.loads(
                    predictions_json_path.read_text(encoding="utf-8")
                )
                today_preds_games = today_preds_raw.get("games", []) if isinstance(today_preds_raw, dict) else today_preds_raw
                value_bet_objects = detect_values(today_preds_games, all_odds)

                # Muunna dataclass-oliot sanakirjoiksi templateja ja JSON-tallennusta varten
                from dataclasses import asdict
                value_bets = [asdict(vb) for vb in value_bet_objects]

                # Tallenna arvovetokohteet
                vb_data_dir = data_dir / "value_bets"
                vb_data_dir.mkdir(parents=True, exist_ok=True)
                vb_path = vb_data_dir / f"{today.isoformat()}.json"
                vb_path.write_text(
                    json.dumps(value_bets, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
                logger.info("Arvovetokohteet tallennettu: %s", vb_path)
        except Exception:
            logger.exception("Kertoimien haku tai arvovetojen tunnistus epäonnistui")

    ylikerroin_html = render_ylikerroin_page(env, value_bets, generated_at)
    write_file(DOCS_DIR / "ylikerroin.html", ylikerroin_html)

    # Analytiikka ja tarkkuussivu
    try:
        analytics = build_analytics(data_dir)
        analytics_dir = data_dir / "analytics"
        analytics_dir.mkdir(parents=True, exist_ok=True)
        analytics_path = analytics_dir / "accuracy_summary.json"
        analytics_path.write_text(
            json.dumps(analytics, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        logger.info("Analytiikka tallennettu: %s", analytics_path)

        accuracy_html = render_accuracy_page(env, analytics, generated_at)
        write_file(DOCS_DIR / "tarkkuus.html", accuracy_html)
    except Exception:
        logger.exception("Analytiikan koostaminen epäonnistui")

    # Kopioi staattiset tiedostot
    copy_static_assets()

    # Aikaleima
    timestamp_path = DOCS_DIR / "last_updated.txt"
    timestamp_path.write_text(
        f"Päivitetty: {generated_at}\n", encoding="utf-8"
    )
    logger.info("Aikaleima kirjoitettu: %s", timestamp_path)

    # Sulje yhteydet
    await nhl_client.close()
    await cache.close()

    logger.info("Sivusto generoitu onnistuneesti kansioon: %s", DOCS_DIR)


if __name__ == "__main__":
    asyncio.run(main())
