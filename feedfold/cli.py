"""Command line entry point."""

from __future__ import annotations

import argparse
import os
import sys
import threading
import time
from datetime import datetime, timedelta, tzinfo
from zoneinfo import ZoneInfo

from .atom import finished_days, group_by_day, render_atom
from .config import DEFAULT_CONFIG, Config, load
from .server import serve
from .source import Entry, fetch, parse
from .state import merge, prune, read


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="feedfold",
        description="Fold a busy feed into one Atom entry per day.",
    )
    parser.add_argument(
        "command",
        nargs="?",
        default="serve",
        choices=("serve", "render"),
        help="serve the feed over HTTP (default), or print it once",
    )
    parser.add_argument("--config", default=DEFAULT_CONFIG, help="config file")
    args = parser.parse_args(argv)

    config = load(args.config)
    tz = ZoneInfo(config.timezone) if config.timezone else _local_timezone()

    if args.command == "render":
        collect(config, tz)
        sys.stdout.buffer.write(render(config, tz))
        return 0

    collect(config, tz)
    threading.Thread(target=_tick, args=(config, tz), daemon=True).start()
    serve(
        path=f"/{config.name}.xml",
        render=lambda: render(config, tz),
        host=config.host,
        port=config.port,
    )
    return 0


def collect(config: Config, tz: tzinfo) -> int:
    """Fetch the sources and fold what they return into the per-day state."""
    entries = _unique(entry for url in config.sources for entry in parse(fetch(url)).entries)
    days = group_by_day(entries, tz=tz, bucket=config.bucket)
    added = merge(config.state, {digest.day: list(digest.entries) for digest in days})
    cutoff = datetime.now(tz) - timedelta(days=config.keep_days)
    prune(config.state, cutoff.strftime("%Y-%m-%d"))
    return added


def render(config: Config, tz: tzinfo) -> bytes:
    """Render the days that have ended, from what the state has accumulated."""
    entries = [entry for day in read(config.state).values() for entry in day]
    today = datetime.now(tz).strftime("%Y-%m-%d")
    return render_atom(
        finished_days(group_by_day(entries, tz=tz, bucket=config.bucket), today=today),
        name=config.name,
        title=config.title,
        link=config.site_link,
        tz=tz,
        self_link=f"http://{_public_host(config)}:{config.port}/{config.name}.xml",
    )


def _tick(config: Config, tz: tzinfo) -> None:
    while True:
        time.sleep(config.interval)
        try:
            added = collect(config, tz)
            print(f"feedfold: {added} new entries", flush=True)
        except Exception as error:  # a failed fetch must not kill the ticker
            print(f"feedfold: refresh failed: {error}", file=sys.stderr, flush=True)


def _public_host(config: Config) -> str:
    return "localhost" if config.host in ("127.0.0.1", "0.0.0.0") else config.host


def _unique(entries) -> list[Entry]:
    seen: dict[str, Entry] = {}
    for entry in entries:
        seen.setdefault(entry.id or entry.link, entry)
    return list(seen.values())


def _local_timezone() -> tzinfo:
    name = os.environ.get("TZ")
    if name:
        return ZoneInfo(name)
    return datetime.now().astimezone().tzinfo  # type: ignore[return-value]
