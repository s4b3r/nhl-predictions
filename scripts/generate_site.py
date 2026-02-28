#!/usr/bin/env python3
"""Generoi staattinen sivusto docs/-kansioon GitHub Pages -julkaisua varten."""

from __future__ import annotations

import asyncio
import logging
import shutil
import sys
from collections import defaultdict
from datetime import date, timedelta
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


def write_file(path: Path, content: str) -> None:
    """Kirjoita tiedosto ja luo kansiot tarvittaessa."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    logger.info("Kirjoitettu: %s", path)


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

    # Alusta palvelut
    settings = Settings()
    cache = Cache(settings.nhl_cache_db)
    await cache.init()
    nhl_client = NHLClient(settings)
    service = GameService(nhl_client, cache, settings)

    env = get_jinja_env()

    # Valmistele docs/-kansio
    DOCS_DIR.mkdir(parents=True, exist_ok=True)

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
