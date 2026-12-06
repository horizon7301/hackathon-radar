from __future__ import annotations

import logging
import time
from typing import Any

import httpx

from hackathon_radar.config import DiscordConfig
from hackathon_radar.models import Hackathon
from hackathon_radar.notifiers.base import SOURCE_DISPLAY_NAMES, Notifier

logger = logging.getLogger(__name__)

_SOURCE_COLORS = {
    "devpost": 0x003E54,
    "dorahacks": 0xFF6B00,
    "mlh": 0xE73427,
}


def build_hackathon_embed(h: Hackathon) -> dict[str, Any]:
    src = SOURCE_DISPLAY_NAMES.get(h.source, h.source)
    mode_str = h.mode_label_zh()
    loc = h.location if h.location and h.location.lower() != "online" else ""
    mode_val = f"{mode_str} · {loc}" if loc else mode_str

    fields: list[dict[str, Any]] = [
        {"name": "平台", "value": src, "inline": True},
        {"name": "形式 / 地点", "value": mode_val, "inline": True},
    ]
    if h.prize:
        fields.append({"name": "奖金池", "value": h.prize, "inline": True})
    if h.date_display:
        fields.append({"name": "时间", "value": h.date_display, "inline": False})
    if h.organizer:
        fields.append({"name": "主办方", "value": h.organizer, "inline": True})
    if h.tags:
        fields.append({"name": "标签", "value": ", ".join(h.tags[:6]), "inline": False})

    return {
        "title": h.title[:256],
        "url": h.url,
        "color": _SOURCE_COLORS.get(h.source, 0x5865F2),
        "fields": fields,
        "footer": {"text": f"Hackathon Radar · {src}"},
    }


class DiscordWebhookNotifier(Notifier):
    """Send rich Embed alerts via a Discord Webhook."""

    name = "discord"
    MAX_EMBEDS_PER_REQUEST = 10

    def __init__(self, config: DiscordConfig) -> None:
        self.config = config

    def _post_with_retry(self, client: httpx.Client, payload: dict[str, Any]) -> None:
        for attempt in range(3):
            resp = client.post(self.config.webhook_url, json=payload)
            if resp.status_code == 429 and attempt < 2:
                retry_after = float(resp.json().get("retry_after", 1.5))
                logger.warning("[%s] rate limited, retrying after %.2fs", self.name, retry_after)
                time.sleep(min(retry_after + 0.2, 10.0))
                continue
            resp.raise_for_status()
            return

    def send_hackathons(self, client: httpx.Client, hackathons: list[Hackathon]) -> None:
        if not hackathons:
            return
        embeds = [build_hackathon_embed(h) for h in hackathons]
        for i in range(0, len(embeds), self.MAX_EMBEDS_PER_REQUEST):
            chunk = embeds[i : i + self.MAX_EMBEDS_PER_REQUEST]
            payload: dict[str, Any] = {
                "username": self.config.username,
                "embeds": chunk,
            }
            if i == 0:
                payload["content"] = f"🚀 **发现 {len(hackathons)} 场符合条件的新黑客松！**"
            self._post_with_retry(client, payload)
            if i + self.MAX_EMBEDS_PER_REQUEST < len(embeds):
                time.sleep(0.6)
        logger.info("[%s] sent %d hackathon embeds", self.name, len(hackathons))

    def send_alert(self, client: httpx.Client, title: str, message: str) -> None:
        payload = {
            "username": self.config.username,
            "embeds": [
                {
                    "title": title[:256],
                    "description": message[:4000],
                    "color": 0xED4245,
                }
            ],
        }
        resp = client.post(self.config.webhook_url, json=payload)
        resp.raise_for_status()
