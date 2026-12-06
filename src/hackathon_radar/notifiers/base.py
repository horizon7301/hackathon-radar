from __future__ import annotations

from abc import ABC, abstractmethod

import httpx

from hackathon_radar.models import Hackathon

SOURCE_DISPLAY_NAMES = {
    "devpost": "Devpost",
    "dorahacks": "DoraHacks",
    "mlh": "MLH",
}


def format_digest_title(hackathons: list[Hackathon]) -> str:
    count = len(hackathons)
    if count == 1:
        h = hackathons[0]
        src = SOURCE_DISPLAY_NAMES.get(h.source, h.source)
        return f"【新黑客松】[{src}] {h.title}"
    sources = sorted({SOURCE_DISPLAY_NAMES.get(h.source, h.source) for h in hackathons})
    return f"【黑客松上新】发现 {count} 场新比赛（{'/'.join(sources)}）"


def format_digest_markdown(hackathons: list[Hackathon]) -> str:
    """Format a batch of hackathons into a readable Markdown digest for WeChat push."""
    lines: list[str] = [f"本次共发现 **{len(hackathons)}** 场符合条件的新黑客松：\n"]
    for idx, h in enumerate(hackathons, start=1):
        src = SOURCE_DISPLAY_NAMES.get(h.source, h.source)
        mode_str = h.mode_label_zh()
        loc_str = h.location if h.location and h.location.lower() != "online" else ""
        mode_and_loc = f"{mode_str} · {loc_str}" if loc_str else mode_str

        score_prefix = ""
        if h.llm_review is not None:
            icon = "🔥" if h.llm_review.score >= 9 else "⭐" if h.llm_review.score >= 7 else "•"
            score_prefix = f"{icon} [{h.llm_review.score}/10] "

        lines.append(f"### {idx}. {score_prefix}[{h.title}]({h.url})")
        lines.append(f"- **平台**：{src} | **形式**：{mode_and_loc}")
        if h.llm_review is not None:
            if h.llm_review.summary_zh:
                lines.append(f"- **中文速览**：{h.llm_review.summary_zh}")
            if h.llm_review.reason_zh:
                lines.append(f"- **推荐理由**：{h.llm_review.reason_zh}")
        if h.prize:
            lines.append(f"- **奖金池**：{h.prize}")
        if h.date_display:
            lines.append(f"- **时间**：{h.date_display}")
        if h.organizer:
            lines.append(f"- **主办方**：{h.organizer}")
        if h.tags:
            lines.append(f"- **标签**：{', '.join(h.tags[:6])}")
        lines.append("")

    return "\n".join(lines).strip()


class Notifier(ABC):
    """Base interface for notification channels."""

    name: str

    @abstractmethod
    def send_hackathons(self, client: httpx.Client, hackathons: list[Hackathon]) -> None:
        """Send newly discovered hackathons to this channel."""

    @abstractmethod
    def send_alert(self, client: httpx.Client, title: str, message: str) -> None:
        """Send an operational or scraper health alert."""
