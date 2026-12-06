from __future__ import annotations

from hackathon_radar.config import SourcesConfig
from hackathon_radar.sources.base import HackathonSource, build_http_client
from hackathon_radar.sources.devpost import DevpostSource
from hackathon_radar.sources.dorahacks import DoraHacksSource
from hackathon_radar.sources.mlh import MLHSource


def build_sources(config: SourcesConfig) -> list[HackathonSource]:
    sources: list[HackathonSource] = []
    if config.devpost.enabled:
        sources.append(DevpostSource(config.devpost))
    if config.dorahacks.enabled:
        sources.append(DoraHacksSource(config.dorahacks))
    if config.mlh.enabled:
        sources.append(MLHSource(config.mlh))
    return sources


__all__ = [
    "DevpostSource",
    "DoraHacksSource",
    "HackathonSource",
    "MLHSource",
    "build_http_client",
    "build_sources",
]
