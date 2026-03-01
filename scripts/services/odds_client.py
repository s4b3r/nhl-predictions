"""Vedonlyöntikertoimien hakuasiakas — The Odds API."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field

import httpx

logger = logging.getLogger(__name__)

ODDS_API_BASE = "https://api.the-odds-api.com/v4"
SPORT_KEY = "icehockey_nhl"


@dataclass
class BookmakerOdds:
    """Yhden vedonlyöjän kertoimet ottelulle."""

    bookmaker: str
    ml_home: float = 0.0
    ml_away: float = 0.0
    ou_line: float = 5.5
    over_odds: float = 0.0
    under_odds: float = 0.0


@dataclass
class GameOdds:
    """Ottelun kertoimet kaikilta vedonlyöjiltä."""

    game_id: int | None = None
    home: str = ""
    away: str = ""
    commence_time: str = ""
    bookmakers: list[BookmakerOdds] = field(default_factory=list)

    @property
    def best_ml_home(self) -> float:
        """Paras kotijoukkueen kerroin."""
        odds = [b.ml_home for b in self.bookmakers if b.ml_home > 0]
        return max(odds) if odds else 0.0

    @property
    def best_ml_away(self) -> float:
        """Paras vierasjoukkueen kerroin."""
        odds = [b.ml_away for b in self.bookmakers if b.ml_away > 0]
        return max(odds) if odds else 0.0


class OddsClient:
    """Hakee NHL-kertoimet The Odds API:sta."""

    def __init__(self, api_key: str | None = None) -> None:
        self.api_key = api_key
        self._client = httpx.AsyncClient(timeout=15.0)

    async def close(self) -> None:
        await self._client.aclose()

    async def get_nhl_odds(self) -> list[GameOdds]:
        """Hae kaikki NHL-otteluiden kertoimet."""
        if not self.api_key:
            logger.warning("ODDS_API_KEY puuttuu — kertoimia ei haeta")
            return []

        try:
            resp = await self._client.get(
                f"{ODDS_API_BASE}/sports/{SPORT_KEY}/odds/",
                params={
                    "apiKey": self.api_key,
                    "regions": "eu",
                    "markets": "h2h,totals",
                    "oddsFormat": "decimal",
                },
            )
            resp.raise_for_status()
            return self._parse_odds(resp.json())
        except Exception:
            logger.exception("Kertoimien haku epäonnistui")
            return []

    def _parse_odds(self, data: list[dict]) -> list[GameOdds]:
        """Jäsennä API-vastaus GameOdds-olioiksi."""
        results = []
        for event in data:
            game_odds = GameOdds(
                home=event.get("home_team", ""),
                away=event.get("away_team", ""),
                commence_time=event.get("commence_time", ""),
            )

            for bm in event.get("bookmakers", []):
                bookmaker_odds = BookmakerOdds(bookmaker=bm.get("key", ""))

                for market in bm.get("markets", []):
                    if market.get("key") == "h2h":
                        for outcome in market.get("outcomes", []):
                            if outcome.get("name") == event.get("home_team"):
                                bookmaker_odds.ml_home = outcome.get("price", 0)
                            elif outcome.get("name") == event.get("away_team"):
                                bookmaker_odds.ml_away = outcome.get("price", 0)
                    elif market.get("key") == "totals":
                        for outcome in market.get("outcomes", []):
                            if outcome.get("name") == "Over":
                                bookmaker_odds.over_odds = outcome.get("price", 0)
                                bookmaker_odds.ou_line = outcome.get("point", 5.5)
                            elif outcome.get("name") == "Under":
                                bookmaker_odds.under_odds = outcome.get("price", 0)

                game_odds.bookmakers.append(bookmaker_odds)

            results.append(game_odds)
        return results
