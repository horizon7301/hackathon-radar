from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

import httpx

from hackathon_radar.config import DoraHacksSourceConfig
from hackathon_radar.models import EventMode, Hackathon
from hackathon_radar.sources.base import HackathonSource

logger = logging.getLogger(__name__)

# Verified against https://cdn.dorahacks.io/script/region.const.mjs
DORAHACKS_COUNTRY_MAP: dict[int, tuple[str, str]] = {
    42: ("China Mainland", "CN"),
    92: ("Hong Kong", "HK"),
    210: ("Taiwan", "TW"),
}

_PLACEHOLDER_VENUES = {
    "to be announced",
    "to be announced.",
    "tba",
    "tbd",
    "only approved attendees receive the address.",
    "only approved attendees receive the address",
}


def _unix_to_utc(ts: Any) -> datetime | None:
    if not ts:
        return None
    try:
        return datetime.fromtimestamp(int(ts), tz=UTC)
    except (TypeError, ValueError, OSError):
        return None


def _parse_mode(venue_form: str | None) -> EventMode:
    v = (venue_form or "").strip().lower()
    if v in {"virtual", "online", "remote"}:
        return EventMode.ONLINE
    if v == "hybrid":
        return EventMode.HYBRID
    if v in {"irl", "in-person", "in_person", "offline", "physical"}:
        return EventMode.IN_PERSON
    return EventMode.UNKNOWN


def _clean_venue_part(value: str | None) -> str:
    if not value:
        return ""
    text = str(value).strip()
    if text.lower() in _PLACEHOLDER_VENUES:
        return ""
    return text


def _split_csv(value: str | None) -> list[str]:
    if not value:
        return []
    return [part.strip() for part in str(value).split(",") if part.strip()]


class DoraHacksSource(HackathonSource):
    """Scraper for DoraHacks' Hub JSON API."""

    name = "dorahacks"
    API_URL = "https://dorahacks.io/api/v1/hub/hackathons"

    def __init__(self, config: DoraHacksSourceConfig) -> None:
        self.config = config

    def fetch(self, client: httpx.Client) -> list[Hackathon]:
        results: list[Hackathon] = []
        seen_ids: set[str] = set()

        statuses = self.config.statuses or ["ongoing", "upcoming"]
        for status in statuses:
            for page in range(1, self.config.max_pages + 1):
                params = {
                    "page": page,
                    "page_size": self.config.page_size,
                    "status": status,
                }
                resp = client.get(
                    self.API_URL,
                    params=params,
                    headers={
                        "Accept": "application/json",
                        "Referer": "https://dorahacks.io/hackathon",
                    },
                )
                resp.raise_for_status()
                payload = resp.json()
                items = payload.get("results") or []
                if not items:
                    break

                for item in items:
                    hackathon = self.parse_item(item, default_status=status)
                    if hackathon and hackathon.external_id not in seen_ids:
                        seen_ids.add(hackathon.external_id)
                        results.append(hackathon)

                if not payload.get("next"):
                    break

        logger.info("[dorahacks] fetched %d hackathons", len(results))
        return results

    @staticmethod
    def parse_item(item: dict[str, Any], default_status: str = "open") -> Hackathon | None:
        ext_id = str(item.get("id") or "").strip()
        title = str(item.get("title") or "").strip()
        if not ext_id or not title:
            return None

        uname = str(item.get("uname") or "").strip()
        url = (
            f"https://dorahacks.io/hackathon/{uname}/detail"
            if uname
            else f"https://dorahacks.io/hackathon/{ext_id}/detail"
        )

        mode = _parse_mode(item.get("venue_form"))
        country_id = item.get("venue_country_id")
        country_name = ""
        country_code = ""
        if isinstance(country_id, int) and country_id in DORAHACKS_COUNTRY_MAP:
            country_name, country_code = DORAHACKS_COUNTRY_MAP[country_id]

        venue_name = _clean_venue_part(item.get("venue_name"))
        venue_addr = _clean_venue_part(item.get("venue_address"))
        loc_parts = [p for p in [venue_name, venue_addr, country_name] if p]
        if mode == EventMode.ONLINE and not loc_parts:
            location = "Online"
        else:
            location = ", ".join(dict.fromkeys(loc_parts))

        starts_at = _unix_to_utc(item.get("timeline_start"))
        ends_at = _unix_to_utc(item.get("timeline_end"))
        if starts_at and ends_at:
            date_display = f"{starts_at.strftime('%Y-%m-%d')} ~ {ends_at.strftime('%Y-%m-%d')}"
        elif ends_at:
            date_display = f"Ends {ends_at.strftime('%Y-%m-%d')}"
        else:
            date_display = ""

        bonus_price = item.get("bonus_price")
        bonus_token = str(item.get("bonus_token") or "USD").strip()
        prize = ""
        if isinstance(bonus_price, (int, float)) and bonus_price > 0:
            if bonus_token.upper() == "USD":
                prize = f"${bonus_price:,.0f} USD"
            else:
                prize = f"{bonus_price:,.0f} {bonus_token}"

        tags = list(dict.fromkeys(_split_csv(item.get("tags")) + _split_csv(item.get("ecosystem"))))
        owner = item.get("owner") or {}
        organizer = str(owner.get("name") or "").strip() if isinstance(owner, dict) else ""

        return Hackathon(
            source="dorahacks",
            external_id=ext_id,
            title=title,
            url=url,
            mode=mode,
            status=default_status,
            location=location,
            country=country_name,
            country_code=country_code,
            prize=prize,
            date_display=date_display,
            starts_at=starts_at,
            ends_at=ends_at,
            organizer=organizer,
            tags=tags,
            invite_only=bool(item.get("visibility", 0) not in (0, None)),
            raw_meta={
                "venue_form": item.get("venue_form"),
                "venue_country_id": country_id,
                "venue_city_id": item.get("venue_city_id"),
                "hackers_count": item.get("hackers_count"),
                "buidls_count": item.get("buidls_count"),
            },
        )
