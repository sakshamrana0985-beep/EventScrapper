"""
SQLite-backed cache for fetches, LLM responses, and per-company run state.

Three tables:
  fetch_cache  URL -> HTML, so re-runs never re-fetch a page.
  llm_cache    hash(name+website+icp+text) -> classification JSON, so re-runs
               never re-spend LLM quota on a company already classified.
  run_state    (event_url, company_key) -> status/result, so --resume can
               skip companies a previous run already finished.
"""

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional


class Cache:
    def __init__(self, path: str):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path)
        self.conn.execute("PRAGMA journal_mode=WAL")
        self._init_schema()

    def _init_schema(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS fetch_cache (
                url TEXT PRIMARY KEY,
                html TEXT,
                fetched_at TEXT
            );
            CREATE TABLE IF NOT EXISTS llm_cache (
                cache_key TEXT PRIMARY KEY,
                response TEXT,
                created_at TEXT
            );
            CREATE TABLE IF NOT EXISTS run_state (
                event_url TEXT,
                company_key TEXT,
                status TEXT,
                result TEXT,
                updated_at TEXT,
                PRIMARY KEY (event_url, company_key)
            );
            """
        )
        self.conn.commit()

    # -- fetch cache ---------------------------------------------------

    def get_fetch(self, url: str) -> Optional[str]:
        row = self.conn.execute(
            "SELECT html FROM fetch_cache WHERE url = ?", (url,)
        ).fetchone()
        return row[0] if row else None

    def set_fetch(self, url: str, html: str) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO fetch_cache (url, html, fetched_at) VALUES (?, ?, ?)",
            (url, html, _now()),
        )
        self.conn.commit()

    # -- LLM cache -------------------------------------------------------

    @staticmethod
    def llm_key(name: str, website: str, icp: str, text: str) -> str:
        raw = "|".join([name or "", website or "", icp or "", text or ""])
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def get_llm(self, cache_key: str) -> Optional[dict]:
        row = self.conn.execute(
            "SELECT response FROM llm_cache WHERE cache_key = ?", (cache_key,)
        ).fetchone()
        return json.loads(row[0]) if row else None

    def set_llm(self, cache_key: str, response: dict) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO llm_cache (cache_key, response, created_at) VALUES (?, ?, ?)",
            (cache_key, json.dumps(response), _now()),
        )
        self.conn.commit()

    # -- run state (resumability) ----------------------------------------

    def get_run_state(self, event_url: str, company_key: str) -> Optional[dict]:
        row = self.conn.execute(
            "SELECT status, result FROM run_state WHERE event_url = ? AND company_key = ?",
            (event_url, company_key),
        ).fetchone()
        if not row:
            return None
        status, result = row
        return {"status": status, "result": json.loads(result) if result else None}

    def set_run_state(self, event_url: str, company_key: str, status: str,
                       result: Optional[dict] = None) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO run_state "
            "(event_url, company_key, status, result, updated_at) VALUES (?, ?, ?, ?, ?)",
            (event_url, company_key, status, json.dumps(result) if result else None, _now()),
        )
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()
