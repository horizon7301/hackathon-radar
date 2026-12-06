from __future__ import annotations

import argparse
import contextlib
import logging
import signal
import sys
import time
from dataclasses import dataclass, field

from hackathon_radar.config import AppConfig, load_config
from hackathon_radar.filters import FilterPipeline, RuleFilter
from hackathon_radar.models import Hackathon
from hackathon_radar.notifiers import (
    build_notifiers,
    format_digest_markdown,
    format_digest_title,
)
from hackathon_radar.sources import build_http_client, build_sources
from hackathon_radar.storage import HackathonStorage

logger = logging.getLogger(__name__)


@dataclass
class RunResult:
    fetched_total: int = 0
    filtered_total: int = 0
    new_total: int = 0
    seeded: bool = False
    notified_channels: list[str] = field(default_factory=list)
    source_errors: dict[str, str] = field(default_factory=dict)
    new_items: list[Hackathon] = field(default_factory=list)


def run_once(
    config: AppConfig,
    *,
    dry_run: bool = False,
    seed: bool = False,
    force_notify: bool = False,
) -> RunResult:
    """Execute one full fetch -> filter -> deduplicate -> notify cycle."""
    result = RunResult()
    sources = build_sources(config.sources)
    notifiers = build_notifiers(config.notifications)
    storage = HackathonStorage(config.storage.db_path)
    pipeline = FilterPipeline([RuleFilter(config.filters)])

    all_fetched: list[Hackathon] = []

    with build_http_client() as client:
        for src in sources:
            try:
                items = src.fetch(client)
                all_fetched.extend(items)
            except Exception as exc:
                logger.exception("Source '%s' failed", src.name)
                result.source_errors[src.name] = str(exc)

        result.fetched_total = len(all_fetched)
        filtered = pipeline.run(all_fetched)
        result.filtered_total = len(filtered)

        is_first_run = storage.is_empty()
        should_seed = seed or (
            is_first_run and config.notifications.seed_on_first_run and not force_notify
        )

        new_items = storage.filter_new(filtered)
        result.new_items = new_items
        result.new_total = len(new_items)

        if dry_run:
            logger.info(
                "[dry-run] fetched=%d, matched_filter=%d, new=%d",
                result.fetched_total,
                result.filtered_total,
                result.new_total,
            )
            if new_items:
                print("\n" + "=" * 60)
                print(format_digest_title(new_items))
                print("=" * 60)
                print(format_digest_markdown(new_items))
                print("=" * 60 + "\n")
            else:
                print("No new matching hackathons found.")
            return result

        if should_seed:
            storage.mark_seen(new_items, notified=False)
            result.seeded = True
            logger.info(
                "Initial seed completed: recorded %d matching hackathons without sending alerts.",
                len(new_items),
            )
        elif new_items:
            if not notifiers:
                logger.warning(
                    "Found %d new hackathons, but no notification channels are configured. "
                    "Recording them as seen.",
                    len(new_items),
                )
                storage.mark_seen(new_items, notified=False)
            else:
                for notifier in notifiers:
                    try:
                        notifier.send_hackathons(client, new_items)
                        result.notified_channels.append(notifier.name)
                    except Exception:
                        logger.exception("Notifier '%s' failed", notifier.name)

                if result.notified_channels:
                    storage.mark_seen(new_items, notified=True)
                else:
                    logger.error(
                        "All configured notifiers failed; leaving %d items unmarked for retry.",
                        len(new_items),
                    )
        else:
            logger.info("No new matching hackathons this cycle.")

        if result.source_errors and config.notifications.alert_on_source_error and notifiers:
            lines = [f"- **{k}**: `{v}`" for k, v in result.source_errors.items()]
            msg = "以下数据源在本次轮询中抓取失败，请检查接口或网络状态：\n\n" + "\n".join(lines)
            for notifier in notifiers:
                try:
                    notifier.send_alert(client, "【Hackathon Radar 告警】数据源抓取异常", msg)
                except Exception as exc:
                    logger.warning("Failed to send health alert via %s: %s", notifier.name, exc)

    return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="hackathon-radar",
        description=(
            "Track hackathons from Devpost, DoraHacks, and MLH with WeChat & Discord alerts."
        ),
    )
    parser.add_argument(
        "--config",
        default=None,
        help="Path to YAML config file (default: config.yaml or config.example.yaml).",
    )
    parser.add_argument(
        "--env",
        default=None,
        help="Optional path to .env file.",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Run a single check cycle and exit (default behavior when --interval is not set).",
    )
    parser.add_argument(
        "--interval",
        type=int,
        default=0,
        help="Run continuously in daemon mode, polling every N seconds (e.g. 3600).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Fetch, filter, and print the digest without writing DB or sending alerts.",
    )
    parser.add_argument(
        "--seed",
        action="store_true",
        help="Record all currently matching hackathons into SQLite without sending alerts.",
    )
    parser.add_argument(
        "--force-notify",
        action="store_true",
        help="Send notifications even on an empty database (overrides seed_on_first_run).",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Logging verbosity (default: INFO).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    # Ensure UTF-8 console output on Windows terminals
    if hasattr(sys.stdout, "reconfigure"):
        with contextlib.suppress(Exception):
            sys.stdout.reconfigure(encoding="utf-8")

    config = load_config(config_path=args.config, env_path=args.env)

    if args.interval and args.interval > 0 and not args.once:
        stop_requested = False

        def _handle_signal(signum: int, _frame: object) -> None:
            nonlocal stop_requested
            logger.info("Received signal %s, shutting down gracefully...", signum)
            stop_requested = True

        signal.signal(signal.SIGINT, _handle_signal)
        signal.signal(signal.SIGTERM, _handle_signal)

        logger.info("Starting Hackathon Radar daemon (interval=%ds)", args.interval)
        while not stop_requested:
            try:
                run_once(
                    config,
                    dry_run=args.dry_run,
                    seed=args.seed,
                    force_notify=args.force_notify,
                )
            except Exception:
                logger.exception("Unhandled error in polling cycle")

            # Sleep in 1-second increments for responsive shutdown
            for _ in range(args.interval):
                if stop_requested:
                    break
                time.sleep(1)
        return 0

    result = run_once(
        config,
        dry_run=args.dry_run,
        seed=args.seed,
        force_notify=args.force_notify,
    )
    logger.info(
        "Done: fetched=%d, filtered=%d, new=%d, notified=%s, errors=%d",
        result.fetched_total,
        result.filtered_total,
        result.new_total,
        result.notified_channels or "none",
        len(result.source_errors),
    )
    return 0
