from __future__ import annotations

import html
import json
import logging
import re
from datetime import UTC, datetime
from typing import Any

import httpx

from hackathon_radar.config import MLHSourceConfig
from hackathon_radar.models import EventMode, Hackathon
from hackathon_radar.sources.base import HackathonSource

logger = logging.getLogger(__name__)

_INERTIA_SCRIPT_RE = re.compile(
    r"<script[^>]*\bdata-page\b[^>]*>(.*?)</script>",
    re.DOTALL | re.IGNORECASE,
)
_INERTIA_ATTR_RE = re.compile(r'data-page="([^"]+)"')


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _parse_mode(format_type: str | None, format_label: str | None) -> EventMode:
    ft = (format_type or "").strip().lower()
    fl = (format_label or "").strip().lower()
    if ft in {"digital", "online", "virtual"} or "online" in fl or "digital" in fl:
        return EventMode.ONLINE
    if ft == "hybrid" or "hybrid" in fl:
        return EventMode.HYBRID
    if ft in {"physical", "in_person", "in-person"} or "in person" in fl or "in-person" in fl:
        return EventMode.IN_PERSON
    return EventMode.UNKNOWN


def extract_inertia_page(html_text: str) -> dict[str, Any]:
    """Extract the embedded Inertia.js JSON page payload from MLH's HTML response."""
    m_script = _INERTIA_SCRIPT_RE.search(html_text)
    if m_script:
        return json.loads(m_script.group(1))

    m_attr = _INERTIA_ATTR_RE.search(html_text)
    if m_attr:
        return json.loads(html.unescape(m_attr.group(1)))

    raise ValueError("Could not find Inertia data-page JSON in MLH page HTML")


class MLHSource(HackathonSource):
    """Scraper for Major League Hacking (MLH) season schedules via embedded Inertia JSON."""

    name = "mlh"
    BASE_URL = "https://www.mlh.com"

    def __init__(self, config: MLHSourceConfig) -> None:
        self.config = config

    def _target_seasons(self) -> list[int]:
        if self.config.seasons:
            return self.config.seasons
        year = datetime.now(UTC).year
        return [year, year + 1]

    def fetch(self, client: httpx.Client) -> list[Hackathon]:
        results: list[Hackathon] = []
        seen_ids: set[str] = set()

        for season in self._target_seasons():
            url = f"{self.BASE_URL}/seasons/{season}/events"
            resp = client.get(url, headers={"Accept": "text/html"})
            if resp.status_code == 404:
                logger.info("[mlh] season %d not published yet (404), skipping", season)
                continue
            resp.raise_for_status()

            page = extract_inertia_page(resp.text)
            props = page.get("props") or {}
            upcoming = props.get("upcomingEvents") or []

            for item in upcoming:
                hackathon = self.parse_item(item, season=season)
                if hackathon and hackathon.external_id not in seen_ids:
                    seen_ids.add(hackathon.external_id)
                    results.append(hackathon)

        logger.info("[mlh] fetched %d upcoming/in-progress hackathons", len(results))
        return results

    @classmethod
    def parse_item(cls, item: dict[str, Any], season: int | None = None) -> Hackathon | None:
        ext_id = str(item.get("id") or item.get("slug") or "").strip()
        title = str(item.get("name") or "").strip()
        if not ext_id or not title:
            return None

        mlh_rel = str(item.get("url") or "").strip()
        mlh_url = f"{cls.BASE_URL}{mlh_rel}" if mlh_rel.startswith("/") else mlh_rel
        website_url = str(item.get("websiteUrl") or "").strip()
        primary_url = website_url or mlh_url
        if not primary_url:
            return None

        mode = _parse_mode(item.get("formatType"), item.get("formatLabel"))
        venue = item.get("venueAddress") or {}
        country = str(venue.get("country") or "").strip() if isinstance(venue, dict) else ""
        location = str(item.get("location") or "").strip()
        if not location and isinstance(venue, dict):
            parts = [venue.get("city"), venue.get("state"), country]
            location = ", ".join(str(p).strip() for p in parts if p)
        if mode == EventMode.ONLINE and not location:
            location = "Online"

        starts_at = _parse_iso(item.get("startsAt"))
        ends_at = _parse_iso(item.get("endsAt"))
        if starts_at and ends_at:
            date_display = f"{starts_at.strftime('%Y-%m-%d')} ~ {ends_at.strftime('%Y-%m-%d')}"
        else:
            date_display = str(item.get("dateRange") or "").strip()

        custom_fields = item.get("customFields") or {}
        tags: list[str] = []
        if isinstance(custom_fields, dict):
            focus = custom_fields.get("hackathon_focus") or []
            if isinstance(focus, list):
                tags.extend(str(x).strip() for x in focus if x)

        return Hackathon(
            source="mlh",
            external_id=ext_id,
            title=title,
            url=primary_url,
            mode=mode,
            status=str(item.get("status") or "upcoming").lower(),
            location=location,
            country=country,
            date_display=date_display,
            starts_at=starts_at,
            ends_at=ends_at,
            organizer="MLH",
            tags=tags,
            external_website=website_url,
            raw_meta={
                "mlh_url": mlh_url,
                "slug": item.get("slug"),
                "region": item.get("region"),
                "season": season,
                "venue_address": venue,
            },
        )
