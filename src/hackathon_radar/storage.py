from __future__ import annotations

import logging
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from hackathon_radar.models import Hackathon

logger = logging.getLogger(__name__)


class HackathonStorage:
    """SQLite state store for incremental tracking and cross-platform deduplication."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS seen_hackathons (
                    unique_key TEXT PRIMARY KEY,
                    source TEXT NOT NULL,
                    external_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    url TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    location TEXT NOT NULL DEFAULT '',
                    prize TEXT NOT NULL DEFAULT '',
                    date_display TEXT NOT NULL DEFAULT '',
                    fingerprint TEXT NOT NULL,
                    website_host TEXT NOT NULL DEFAULT '',
                    first_seen_at TEXT NOT NULL,
                    notified INTEGER NOT NULL DEFAULT 0
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_seen_fingerprint ON seen_hackathons (fingerprint)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_seen_website_host ON seen_hackathons (website_host)"
            )

    def is_empty(self) -> bool:
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS cnt FROM seen_hackathons").fetchone()
            return int(row["cnt"]) == 0

    def filter_new(self, hackathons: list[Hackathon]) -> list[Hackathon]:
        """Return only hackathons not yet seen by unique key or cross-platform fingerprint."""
        with self._connect() as conn:
            seen_keys = {
                row["unique_key"] for row in conn.execute("SELECT unique_key FROM seen_hackathons")
            }
            seen_fingerprints = {
                row["fingerprint"]
                for row in conn.execute(
                    "SELECT fingerprint FROM seen_hackathons WHERE fingerprint != ''"
                )
            }
            seen_hosts = {
                row["website_host"]
                for row in conn.execute(
                    "SELECT website_host FROM seen_hackathons WHERE website_host != ''"
                )
            }

        new_items: list[Hackathon] = []
        batch_keys: set[str] = set()
        batch_fingerprints: set[str] = set()
        batch_hosts: set[str] = set()

        for h in hackathons:
            if h.unique_key in seen_keys or h.unique_key in batch_keys:
                continue

            fp = h.cross_platform_fingerprint
            if fp and (fp in seen_fingerprints or fp in batch_fingerprints):
                logger.debug("Cross-platform duplicate skipped by title fingerprint: %s", h.title)
                continue

            host = h.canonical_website_host
            if host and (host in seen_hosts or host in batch_hosts):
                logger.debug(
                    "Cross-platform duplicate skipped by website host (%s): %s", host, h.title
                )
                continue

            batch_keys.add(h.unique_key)
            if fp:
                batch_fingerprints.add(fp)
            if host:
                batch_hosts.add(host)
            new_items.append(h)

        return new_items

    def mark_seen(self, hackathons: list[Hackathon], notified: bool = True) -> None:
        if not hackathons:
            return
        now = datetime.now(UTC).isoformat()
        rows = [
            (
                h.unique_key,
                h.source,
                h.external_id,
                h.title,
                h.url,
                h.mode.value,
                h.location,
                h.prize,
                h.date_display,
                h.cross_platform_fingerprint,
                h.canonical_website_host,
                now,
                1 if notified else 0,
            )
            for h in hackathons
        ]
        with self._connect() as conn:
            conn.executemany(
                """
                INSERT OR IGNORE INTO seen_hackathons (
                    unique_key, source, external_id, title, url, mode, location,
                    prize, date_display, fingerprint, website_host, first_seen_at, notified
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )

    def stats(self) -> dict[str, int]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT source, COUNT(*) AS cnt FROM seen_hackathons GROUP BY source"
            ).fetchall()
            counts = {row["source"]: int(row["cnt"]) for row in rows}
            counts["total"] = sum(counts.values())
            return counts
