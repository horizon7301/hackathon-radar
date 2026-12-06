from __future__ import annotations

import logging
from abc import ABC, abstractmethod

import httpx

from hackathon_radar.models import Hackathon

logger = logging.getLogger(__name__)

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9,zh-CN;q=0.8",
}


def build_http_client(timeout: float = 20.0) -> httpx.Client:
    """Create a configured httpx client with polite headers and redirect support."""
    return httpx.Client(
        headers=DEFAULT_HEADERS,
        timeout=httpx.Timeout(timeout),
        follow_redirects=True,
    )


class HackathonSource(ABC):
    """Base interface for all hackathon platform scrapers."""

    name: str

    @abstractmethod
    def fetch(self, client: httpx.Client) -> list[Hackathon]:
        """Fetch active/upcoming hackathons from the source platform."""
