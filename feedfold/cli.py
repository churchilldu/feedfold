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
from .config import DEFAULT_CONFIG, Config, Feed, load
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
        help="serve the feeds over HTTP (default), or print one of them once",
    )
    parser.add_argument("feed", nargs="?", help="feed to render (default: the only one)")
    parser.add_argument("--config", default=DEFAULT_CONFIG, help="config file")
    args = parser.parse_args(argv)

    config = load(args.config)

    if args.command == "render":
        feed = _select(config, args.feed)
        tz = _zone(feed)
        collect(config, feed, tz)
        sys.stdout.buffer.write(render(config, feed, tz))
        return 0

    for feed in config.feeds:
        collect(config, feed, _zone(feed))
    threading.Thread(target=_tick, args=(config,), daemon=True).start()
    serve(
        routes={
            f"/{feed.name}": (lambda feed=feed: render(config, feed, _zone(feed)))
            for feed in config.feeds
        },
        host=config.host,
        port=config.port,
    )
    return 0


def collect(config: Config, feed: Feed, tz: tzinfo) -> int:
    """Fetch the feed's sources and fold what they return into its per-day state."""
    entries = _unique(entry for url in feed.sources for entry in parse(fetch(url)).entries)
    days = group_by_day(entries, tz=tz, bucket=feed.bucket)
    added = merge(feed.state, {digest.day: list(digest.entries) for digest in days})
    cutoff = datetime.now(tz) - timedelta(days=config.keep_days)
    prune(feed.state, cutoff.strftime("%Y-%m-%d"))
    return added


def render(config: Config, feed: Feed, tz: tzinfo) -> bytes:
    """Render the days that have ended, from what the state has accumulated."""
    entries = [entry for day in read(feed.state).values() for entry in day]
    today = datetime.now(tz).strftime("%Y-%m-%d")
    return render_atom(
        finished_days(group_by_day(entries, tz=tz, bucket=feed.bucket), today=today),
        name=feed.name,
        title=feed.title,
        link=feed.site_link,
        tz=tz,
        self_link=f"http://{_public_host(config)}:{config.port}/{feed.name}",
    )


def _tick(config: Config) -> None:
    while True:
        time.sleep(config.interval)
        for feed in config.feeds:
            try:
                added = collect(config, feed, _zone(feed))
                print(f"feedfold: {feed.name}: {added} new entries", flush=True)
            except Exception as error:  # a failed fetch must not kill the ticker
                print(
                    f"feedfold: {feed.name}: refresh failed: {error}",
                    file=sys.stderr,
                    flush=True,
                )


def _select(config: Config, name: str | None) -> Feed:
    if name:
        matches = [feed for feed in config.feeds if feed.name == name]
        if matches:
            return matches[0]
        raise SystemExit(f"feedfold: no feed named {name!r}")
    if len(config.feeds) == 1:
        return config.feeds[0]
    names = ", ".join(feed.name for feed in config.feeds)
    raise SystemExit(f"feedfold: pick a feed to render: {names}")


def _zone(feed: Feed) -> tzinfo:
    return ZoneInfo(feed.timezone) if feed.timezone else _local_timezone()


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
