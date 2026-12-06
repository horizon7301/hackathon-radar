from __future__ import annotations

import logging

import httpx

from hackathon_radar.config import (
    PushPlusConfig,
    ServerChanConfig,
    WeComConfig,
    WxPusherConfig,
)
from hackathon_radar.models import Hackathon
from hackathon_radar.notifiers.base import (
    Notifier,
    format_digest_markdown,
    format_digest_title,
)

logger = logging.getLogger(__name__)


class PushPlusNotifier(Notifier):
    """Push notifications to personal WeChat via PushPlus (https://www.pushplus.plus/)."""

    name = "wechat:pushplus"
    API_URL = "https://www.pushplus.plus/send"

    def __init__(self, config: PushPlusConfig) -> None:
        self.config = config

    def _send(self, client: httpx.Client, title: str, content: str) -> None:
        payload: dict[str, str] = {
            "token": self.config.token,
            "title": title,
            "content": content,
            "template": self.config.template,
            "channel": self.config.channel,
        }
        if self.config.topic:
            payload["topic"] = self.config.topic

        resp = client.post(self.API_URL, json=payload)
        resp.raise_for_status()
        data = resp.json()
        if data.get("code") != 200:
            raise RuntimeError(f"PushPlus error: {data}")
        logger.info("[%s] sent notification: %s", self.name, title)

    def send_hackathons(self, client: httpx.Client, hackathons: list[Hackathon]) -> None:
        if not hackathons:
            return
        self._send(client, format_digest_title(hackathons), format_digest_markdown(hackathons))

    def send_alert(self, client: httpx.Client, title: str, message: str) -> None:
        self._send(client, title, message)


class WxPusherNotifier(Notifier):
    """Push notifications to personal WeChat via WxPusher (https://wxpusher.zjiecode.com/)."""

    name = "wechat:wxpusher"
    API_URL = "https://wxpusher.zjiecode.com/api/send/message"

    def __init__(self, config: WxPusherConfig) -> None:
        self.config = config

    def _send(self, client: httpx.Client, summary: str, content: str) -> None:
        payload = {
            "appToken": self.config.app_token,
            "content": content,
            "summary": summary[:99],
            "contentType": 3,  # Markdown
            "uids": self.config.uids,
        }
        resp = client.post(self.API_URL, json=payload)
        resp.raise_for_status()
        data = resp.json()
        if data.get("code") != 1000:
            raise RuntimeError(f"WxPusher error: {data}")
        logger.info("[%s] sent notification: %s", self.name, summary)

    def send_hackathons(self, client: httpx.Client, hackathons: list[Hackathon]) -> None:
        if not hackathons:
            return
        self._send(client, format_digest_title(hackathons), format_digest_markdown(hackathons))

    def send_alert(self, client: httpx.Client, title: str, message: str) -> None:
        self._send(client, title, message)


class ServerChanNotifier(Notifier):
    """Push notifications to personal WeChat via ServerChan Turbo (https://sct.ftqq.com/)."""

    name = "wechat:serverchan"

    def __init__(self, config: ServerChanConfig) -> None:
        self.config = config

    def _send(self, client: httpx.Client, title: str, desp: str) -> None:
        url = f"https://sctapi.ftqq.com/{self.config.sendkey}.send"
        resp = client.post(url, data={"title": title[:32], "desp": desp})
        resp.raise_for_status()
        data = resp.json()
        if data.get("code") != 0:
            raise RuntimeError(f"ServerChan error: {data}")
        logger.info("[%s] sent notification: %s", self.name, title)

    def send_hackathons(self, client: httpx.Client, hackathons: list[Hackathon]) -> None:
        if not hackathons:
            return
        self._send(client, format_digest_title(hackathons), format_digest_markdown(hackathons))

    def send_alert(self, client: httpx.Client, title: str, message: str) -> None:
        self._send(client, title, message)


class WeComWebhookNotifier(Notifier):
    """Push notifications to a WeCom (Enterprise WeChat) group bot webhook."""

    name = "wechat:wecom"
    MAX_BYTES = 3800  # WeCom markdown limit is 4096 bytes

    def __init__(self, config: WeComConfig) -> None:
        self.config = config

    def _send_markdown(self, client: httpx.Client, content: str) -> None:
        payload = {
            "msgtype": "markdown",
            "markdown": {"content": content},
        }
        resp = client.post(self.config.webhook_url, json=payload)
        resp.raise_for_status()
        data = resp.json()
        if data.get("errcode") != 0:
            raise RuntimeError(f"WeCom webhook error: {data}")

    def send_hackathons(self, client: httpx.Client, hackathons: list[Hackathon]) -> None:
        if not hackathons:
            return
        # Chunk hackathons to stay safely under WeCom's 4096-byte markdown limit
        batch: list[Hackathon] = []
        for h in hackathons:
            candidate = batch + [h]
            md = format_digest_markdown(candidate)
            if batch and len(md.encode("utf-8")) > self.MAX_BYTES:
                self._send_markdown(client, format_digest_markdown(batch))
                batch = [h]
            else:
                batch = candidate
        if batch:
            self._send_markdown(client, format_digest_markdown(batch))
        logger.info("[%s] sent %d hackathons", self.name, len(hackathons))

    def send_alert(self, client: httpx.Client, title: str, message: str) -> None:
        self._send_markdown(client, f"### {title}\n{message}")
