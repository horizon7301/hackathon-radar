from __future__ import annotations

import logging

from hackathon_radar.config import NotificationsConfig
from hackathon_radar.notifiers.base import Notifier, format_digest_markdown, format_digest_title
from hackathon_radar.notifiers.discord import DiscordWebhookNotifier
from hackathon_radar.notifiers.wechat import (
    PushPlusNotifier,
    ServerChanNotifier,
    WeComWebhookNotifier,
    WxPusherNotifier,
)

logger = logging.getLogger(__name__)


def build_notifiers(config: NotificationsConfig) -> list[Notifier]:
    notifiers: list[Notifier] = []

    pp = config.wechat.pushplus
    if pp.enabled:
        if pp.token:
            notifiers.append(PushPlusNotifier(pp))
        else:
            logger.warning("PushPlus is enabled but PUSHPLUS_TOKEN is missing; skipping.")

    wx = config.wechat.wxpusher
    if wx.enabled:
        if wx.app_token and wx.uids:
            notifiers.append(WxPusherNotifier(wx))
        else:
            logger.warning(
                "WxPusher is enabled but WXPUSHER_APP_TOKEN/WXPUSHER_UIDS missing; skipping."
            )

    sc = config.wechat.serverchan
    if sc.enabled:
        if sc.sendkey:
            notifiers.append(ServerChanNotifier(sc))
        else:
            logger.warning("ServerChan is enabled but SERVERCHAN_SENDKEY is missing; skipping.")

    wc = config.wechat.wecom
    if wc.enabled:
        if wc.webhook_url:
            notifiers.append(WeComWebhookNotifier(wc))
        else:
            logger.warning("WeCom is enabled but WECOM_WEBHOOK_URL is missing; skipping.")

    dc = config.discord
    if dc.enabled:
        if dc.webhook_url:
            notifiers.append(DiscordWebhookNotifier(dc))
        else:
            logger.warning("Discord is enabled but DISCORD_WEBHOOK_URL is missing; skipping.")

    return notifiers


__all__ = [
    "DiscordWebhookNotifier",
    "Notifier",
    "PushPlusNotifier",
    "ServerChanNotifier",
    "WeComWebhookNotifier",
    "WxPusherNotifier",
    "build_notifiers",
    "format_digest_markdown",
    "format_digest_title",
]
