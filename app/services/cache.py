"""SQLite-välimuisti NHL API -datalle TTL-tuella."""

from __future__ import annotations

import json
import time
from pathlib import Path

import aiosqlite


class Cache:
    """Yksinkertainen avain-arvo -välimuisti SQLite:llä."""

    def __init__(self, db_path: str = "data/nhl_cache.db") -> None:
        self.db_path = db_path
        self._db: aiosqlite.Connection | None = None

    async def init(self) -> None:
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._db = await aiosqlite.connect(self.db_path)
        await self._db.execute(
            """
            CREATE TABLE IF NOT EXISTS cache (
                key TEXT PRIMARY KEY,
                data TEXT NOT NULL,
                fetched_at REAL NOT NULL
            )
            """
        )
        await self._db.commit()

    async def close(self) -> None:
        if self._db:
            await self._db.close()

    async def get(self, key: str, max_age_seconds: int) -> dict | list | None:
        """Hae arvo välimuistista jos se on tuore."""
        if not self._db:
            return None
        cursor = await self._db.execute(
            "SELECT data, fetched_at FROM cache WHERE key = ?", (key,)
        )
        row = await cursor.fetchone()
        if row is None:
            return None
        data_str, fetched_at = row
        if time.time() - fetched_at > max_age_seconds:
            return None
        return json.loads(data_str)

    async def set(self, key: str, data: dict | list) -> None:
        """Tallenna arvo välimuistiin."""
        if not self._db:
            return
        await self._db.execute(
            "INSERT OR REPLACE INTO cache (key, data, fetched_at) VALUES (?, ?, ?)",
            (key, json.dumps(data, ensure_ascii=False), time.time()),
        )
        await self._db.commit()

    async def get_stale(self, key: str) -> dict | list | None:
        """Hae arvo välimuistista riippumatta iästä (fallback)."""
        if not self._db:
            return None
        cursor = await self._db.execute("SELECT data FROM cache WHERE key = ?", (key,))
        row = await cursor.fetchone()
        if row is None:
            return None
        return json.loads(row[0])
