from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any
from urllib.parse import urlparse


class EventMode(StrEnum):
    ONLINE = "online"
    HYBRID = "hybrid"
    IN_PERSON = "in_person"
    UNKNOWN = "unknown"


@dataclass(slots=True)
class LLMReview:
    """Personalized evaluation produced by the optional LLM filter."""

    score: int  # 1..10
    recommend: bool
    summary_zh: str = ""
    reason_zh: str = ""
    model: str = ""


@dataclass(slots=True)
class Hackathon:
    """Normalized hackathon record shared across all scrapers, filters, and notifiers."""

    source: str  # "devpost" | "dorahacks" | "mlh"
    external_id: str
    title: str
    url: str
    mode: EventMode
    status: str = "open"  # "open" | "upcoming" | "in_progress"
    location: str = ""
    country: str = ""
    country_code: str = ""
    prize: str = ""
    date_display: str = ""
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    organizer: str = ""
    tags: list[str] = field(default_factory=list)
    invite_only: bool = False
    external_website: str = ""
    raw_meta: dict[str, Any] = field(default_factory=dict)
    llm_review: LLMReview | None = None

    @property
    def unique_key(self) -> str:
        return f"{self.source}:{self.external_id}"

    @property
    def normalized_title(self) -> str:
        """Lowercased alphanumeric/CJK title used for cross-platform deduplication."""
        cleaned = re.sub(r"[\W_]+", "", self.title.lower(), flags=re.UNICODE)
        return cleaned

    @property
    def canonical_website_host(self) -> str:
        """Host of the hackathon's official external website (excluding aggregator domains)."""
        target = self.external_website or self.url
        if not target:
            return ""
        host = urlparse(target).netloc.lower().removeprefix("www.")
        aggregator_suffixes = ("devpost.com", "dorahacks.io", "mlh.com", "mlh.io")
        if any(host == s or host.endswith(f".{s}") for s in aggregator_suffixes):
            return ""
        return host

    @property
    def cross_platform_fingerprint(self) -> str:
        """Fingerprint to suppress duplicate alerts when an event appears on 2+ sites."""
        year = ""
        if self.starts_at:
            year = str(self.starts_at.year)
        elif self.ends_at:
            year = str(self.ends_at.year)
        else:
            m = re.search(r"20\d{2}", self.date_display)
            if m:
                year = m.group(0)
        return f"{self.normalized_title}|{year}"

    def mode_label_zh(self) -> str:
        mapping = {
            EventMode.ONLINE: "线上",
            EventMode.HYBRID: "线上+线下",
            EventMode.IN_PERSON: "线下",
            EventMode.UNKNOWN: "未知形式",
        }
        return mapping[self.mode]
