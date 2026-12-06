from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv


@dataclass
class DevpostSourceConfig:
    enabled: bool = True
    statuses: list[str] = field(default_factory=lambda: ["open", "upcoming"])
    max_pages: int = 5


@dataclass
class DoraHacksSourceConfig:
    enabled: bool = True
    statuses: list[str] = field(default_factory=lambda: ["ongoing", "upcoming"])
    page_size: int = 20
    max_pages: int = 5


@dataclass
class MLHSourceConfig:
    enabled: bool = True
    seasons: list[int] = field(default_factory=list)


@dataclass
class SourcesConfig:
    devpost: DevpostSourceConfig = field(default_factory=DevpostSourceConfig)
    dorahacks: DoraHacksSourceConfig = field(default_factory=DoraHacksSourceConfig)
    mlh: MLHSourceConfig = field(default_factory=MLHSourceConfig)


@dataclass
class FiltersConfig:
    include_online: bool = True
    include_hybrid: bool = True
    in_person_regions: list[str] = field(default_factory=lambda: ["CN_MAINLAND"])
    extra_location_keywords: list[str] = field(default_factory=list)
    exclude_invite_only: bool = True


@dataclass
class PushPlusConfig:
    enabled: bool = False
    token: str = ""
    topic: str = ""
    channel: str = "wechat"
    template: str = "markdown"


@dataclass
class WxPusherConfig:
    enabled: bool = False
    app_token: str = ""
    uids: list[str] = field(default_factory=list)


@dataclass
class ServerChanConfig:
    enabled: bool = False
    sendkey: str = ""


@dataclass
class WeComConfig:
    enabled: bool = False
    webhook_url: str = ""


@dataclass
class WeChatConfig:
    pushplus: PushPlusConfig = field(default_factory=PushPlusConfig)
    wxpusher: WxPusherConfig = field(default_factory=WxPusherConfig)
    serverchan: ServerChanConfig = field(default_factory=ServerChanConfig)
    wecom: WeComConfig = field(default_factory=WeComConfig)


@dataclass
class DiscordConfig:
    enabled: bool = False
    webhook_url: str = ""
    username: str = "Hackathon Radar"


@dataclass
class NotificationsConfig:
    seed_on_first_run: bool = True
    alert_on_source_error: bool = True
    wechat: WeChatConfig = field(default_factory=WeChatConfig)
    discord: DiscordConfig = field(default_factory=DiscordConfig)


@dataclass
class StorageConfig:
    db_path: str = "data/hackathons.db"


@dataclass
class LLMConfig:
    enabled: bool = False
    base_url: str = "https://api.deepseek.com/v1"
    api_key: str = ""
    model: str = "deepseek-chat"
    min_score: int = 6
    batch_size: int = 10
    timeout: float = 60.0
    fail_open: bool = True
    profile_path: str = "profile.md"
    profile_text: str = ""


@dataclass
class AppConfig:
    storage: StorageConfig = field(default_factory=StorageConfig)
    sources: SourcesConfig = field(default_factory=SourcesConfig)
    filters: FiltersConfig = field(default_factory=FiltersConfig)
    llm: LLMConfig = field(default_factory=LLMConfig)
    notifications: NotificationsConfig = field(default_factory=NotificationsConfig)


def _get(d: dict[str, Any], key: str, default: Any) -> Any:
    val = d.get(key, default)
    return default if val is None else val


def load_config(
    config_path: str | Path | None = None, env_path: str | Path | None = None
) -> AppConfig:
    """Load YAML configuration and overlay secrets from .env / environment variables."""
    if env_path:
        load_dotenv(env_path)
    else:
        load_dotenv()

    raw: dict[str, Any] = {}
    candidate_paths: list[Path] = []
    if config_path:
        candidate_paths.append(Path(config_path))
    else:
        candidate_paths.extend([Path("config.yaml"), Path("config.example.yaml")])

    for path in candidate_paths:
        if path.exists():
            with path.open("r", encoding="utf-8") as fh:
                raw = yaml.safe_load(fh) or {}
            break

    storage_raw = _get(raw, "storage", {})
    sources_raw = _get(raw, "sources", {})
    filters_raw = _get(raw, "filters", {})
    llm_raw = _get(raw, "llm", {})
    notif_raw = _get(raw, "notifications", {})
    wechat_raw = _get(notif_raw, "wechat", {})
    discord_raw = _get(notif_raw, "discord", {})

    devpost_raw = _get(sources_raw, "devpost", {})
    dorahacks_raw = _get(sources_raw, "dorahacks", {})
    mlh_raw = _get(sources_raw, "mlh", {})

    pp_raw = _get(wechat_raw, "pushplus", {})
    wx_raw = _get(wechat_raw, "wxpusher", {})
    sc_raw = _get(wechat_raw, "serverchan", {})
    wc_raw = _get(wechat_raw, "wecom", {})

    # Overlay secrets from environment variables.
    # Auto-enable a channel when its token/webhook is set in env so GitHub Actions
    # and Docker setups work out of the box.
    pp_token = os.getenv("PUSHPLUS_TOKEN", _get(pp_raw, "token", "")).strip()
    pp_topic = os.getenv("PUSHPLUS_TOPIC", _get(pp_raw, "topic", "")).strip()

    wx_token = os.getenv("WXPUSHER_APP_TOKEN", _get(wx_raw, "app_token", "")).strip()
    wx_uids_env = os.getenv("WXPUSHER_UIDS", "").strip()
    wx_uids = (
        [u.strip() for u in wx_uids_env.split(",") if u.strip()]
        if wx_uids_env
        else list(_get(wx_raw, "uids", []))
    )

    sc_key = os.getenv("SERVERCHAN_SENDKEY", _get(sc_raw, "sendkey", "")).strip()
    wecom_url = os.getenv("WECOM_WEBHOOK_URL", _get(wc_raw, "webhook_url", "")).strip()
    discord_url = os.getenv("DISCORD_WEBHOOK_URL", _get(discord_raw, "webhook_url", "")).strip()

    llm_api_key = os.getenv("LLM_API_KEY", _get(llm_raw, "api_key", "")).strip()
    llm_base_url = (
        os.getenv("LLM_BASE_URL", "").strip()
        or str(_get(llm_raw, "base_url", "https://api.deepseek.com/v1")).strip()
    )
    llm_model = (
        os.getenv("LLM_MODEL", "").strip()
        or str(_get(llm_raw, "model", "deepseek-chat")).strip()
    )
    llm_min_score_env = os.getenv("LLM_MIN_SCORE", "").strip()
    llm_min_score = (
        int(llm_min_score_env)
        if llm_min_score_env.isdigit()
        else int(_get(llm_raw, "min_score", 6))
    )
    llm_profile_path = str(_get(llm_raw, "profile_path", "profile.md")).strip()
    llm_profile_text = os.getenv("LLM_PROFILE", "").strip()
    if not llm_profile_text:
        for p in (Path(llm_profile_path), Path("profile.example.md")):
            if p.exists():
                llm_profile_text = p.read_text(encoding="utf-8").strip()
                break

    return AppConfig(
        storage=StorageConfig(
            db_path=os.getenv(
                "HACKATHON_DB_PATH", _get(storage_raw, "db_path", "data/hackathons.db")
            ),
        ),
        sources=SourcesConfig(
            devpost=DevpostSourceConfig(
                enabled=bool(_get(devpost_raw, "enabled", True)),
                statuses=list(_get(devpost_raw, "statuses", ["open", "upcoming"])),
                max_pages=int(_get(devpost_raw, "max_pages", 5)),
            ),
            dorahacks=DoraHacksSourceConfig(
                enabled=bool(_get(dorahacks_raw, "enabled", True)),
                statuses=list(_get(dorahacks_raw, "statuses", ["ongoing", "upcoming"])),
                page_size=int(_get(dorahacks_raw, "page_size", 20)),
                max_pages=int(_get(dorahacks_raw, "max_pages", 5)),
            ),
            mlh=MLHSourceConfig(
                enabled=bool(_get(mlh_raw, "enabled", True)),
                seasons=[int(y) for y in _get(mlh_raw, "seasons", [])],
            ),
        ),
        filters=FiltersConfig(
            include_online=bool(_get(filters_raw, "include_online", True)),
            include_hybrid=bool(_get(filters_raw, "include_hybrid", True)),
            in_person_regions=list(_get(filters_raw, "in_person_regions", ["CN_MAINLAND"])),
            extra_location_keywords=list(_get(filters_raw, "extra_location_keywords", [])),
            exclude_invite_only=bool(_get(filters_raw, "exclude_invite_only", True)),
        ),
        llm=LLMConfig(
            enabled=bool(_get(llm_raw, "enabled", False)) or bool(llm_api_key),
            base_url=llm_base_url,
            api_key=llm_api_key,
            model=llm_model,
            min_score=llm_min_score,
            batch_size=max(1, int(_get(llm_raw, "batch_size", 10))),
            timeout=float(_get(llm_raw, "timeout", 60.0)),
            fail_open=bool(_get(llm_raw, "fail_open", True)),
            profile_path=llm_profile_path,
            profile_text=llm_profile_text,
        ),
        notifications=NotificationsConfig(
            seed_on_first_run=bool(_get(notif_raw, "seed_on_first_run", True)),
            alert_on_source_error=bool(_get(notif_raw, "alert_on_source_error", True)),
            wechat=WeChatConfig(
                pushplus=PushPlusConfig(
                    enabled=bool(_get(pp_raw, "enabled", False)) or bool(pp_token),
                    token=pp_token,
                    topic=pp_topic,
                    channel=str(_get(pp_raw, "channel", "wechat")),
                    template=str(_get(pp_raw, "template", "markdown")),
                ),
                wxpusher=WxPusherConfig(
                    enabled=bool(_get(wx_raw, "enabled", False))
                    or (bool(wx_token) and bool(wx_uids)),
                    app_token=wx_token,
                    uids=wx_uids,
                ),
                serverchan=ServerChanConfig(
                    enabled=bool(_get(sc_raw, "enabled", False)) or bool(sc_key),
                    sendkey=sc_key,
                ),
                wecom=WeComConfig(
                    enabled=bool(_get(wc_raw, "enabled", False)) or bool(wecom_url),
                    webhook_url=wecom_url,
                ),
            ),
            discord=DiscordConfig(
                enabled=bool(_get(discord_raw, "enabled", False)) or bool(discord_url),
                webhook_url=discord_url,
                username=str(_get(discord_raw, "username", "Hackathon Radar")),
            ),
        ),
    )
