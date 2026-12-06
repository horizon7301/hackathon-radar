from __future__ import annotations

import html
import logging
import re
from typing import Any

import httpx

from hackathon_radar.config import DevpostSourceConfig
from hackathon_radar.models import EventMode, Hackathon
from hackathon_radar.sources.base import HackathonSource

logger = logging.getLogger(__name__)

_TAG_RE = re.compile(r"<[^>]+>")
_ZERO_PRIZE_RE = re.compile(r"^[^\d]*0+(?:\.0+)?[^\d]*$")


def _strip_html(value: str | None) -> str:
    if not value:
        return ""
    text = _TAG_RE.sub("", value)
    return html.unescape(text).strip()


def _parse_mode(displayed_location: dict[str, Any] | None) -> tuple[EventMode, str]:
    if not isinstance(displayed_location, dict):
        return EventMode.UNKNOWN, ""
    icon = str(displayed_location.get("icon") or "").lower()
    loc = str(displayed_location.get("location") or "").strip()
    loc_lower = loc.lower()

    if "hybrid" in loc_lower:
        return EventMode.HYBRID, loc
    if icon == "globe" or loc_lower in {"online", "virtual", "remote"} or "online" in loc_lower:
        return EventMode.ONLINE, loc or "Online"
    if loc:
        return EventMode.IN_PERSON, loc
    return EventMode.UNKNOWN, ""


class DevpostSource(HackathonSource):
    """Scraper for Devpost's internal JSON hackathon directory API."""

    name = "devpost"
    API_URL = "https://devpost.com/api/hackathons"

    def __init__(self, config: DevpostSourceConfig) -> None:
        self.config = config

    def fetch(self, client: httpx.Client) -> list[Hackathon]:
        results: list[Hackathon] = []
        seen_ids: set[str] = set()

        for page in range(1, self.config.max_pages + 1):
            params: list[tuple[str, str | int]] = [
                ("order_by", "recently-added"),
                ("page", page),
            ]
            for status in self.config.statuses:
                params.append(("status[]", status))

            resp = client.get(
                self.API_URL,
                params=params,
                headers={"Accept": "application/json"},
            )
            resp.raise_for_status()
            payload = resp.json()
            items = payload.get("hackathons") or []
            if not items:
                break

            for item in items:
                hackathon = self.parse_item(item)
                if hackathon and hackathon.external_id not in seen_ids:
                    seen_ids.add(hackathon.external_id)
                    results.append(hackathon)

            meta = payload.get("meta") or {}
            total_count = int(meta.get("total_count") or 0)
            per_page = int(meta.get("per_page") or len(items) or 1)
            if total_count and page * per_page >= total_count:
                break

        logger.info("[devpost] fetched %d hackathons", len(results))
        return results

    @staticmethod
    def parse_item(item: dict[str, Any]) -> Hackathon | None:
        ext_id = str(item.get("id") or "").strip()
        title = str(item.get("title") or "").strip()
        url = str(item.get("url") or "").strip()
        if not ext_id or not title or not url:
            return None

        mode, location = _parse_mode(item.get("displayed_location"))
        prize = _strip_html(item.get("prize_amount"))
        if prize and _ZERO_PRIZE_RE.match(prize):
            prize = ""

        dates = str(item.get("submission_period_dates") or "").strip()
        time_left = str(item.get("time_left_to_submission") or "").strip()
        date_display = f"{dates} ({time_left})" if dates and time_left else dates or time_left

        themes = [
            str(t.get("name")).strip()
            for t in (item.get("themes") or [])
            if isinstance(t, dict) and t.get("name")
        ]

        return Hackathon(
            source="devpost",
            external_id=ext_id,
            title=title,
            url=url,
            mode=mode,
            status=str(item.get("open_state") or "open").lower(),
            location=location,
            prize=prize,
            date_display=date_display,
            organizer=str(item.get("organization_name") or "").strip(),
            tags=themes,
            invite_only=bool(item.get("invite_only", False)),
            raw_meta={
                "registrations_count": item.get("registrations_count"),
                "featured": item.get("featured"),
                "time_left": time_left,
            },
        )
