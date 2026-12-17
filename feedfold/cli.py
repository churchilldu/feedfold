"""Command line entry point."""

from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, tzinfo
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from .atom import group_by_day, render_atom
from .source import Entry, SourceFeed, fetch, parse


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="feedfold",
        description="Fold a busy feed into one Atom entry per day.",
    )
    parser.add_argument("source", nargs="+", metavar="URL", help="Atom or RSS source feed")
    parser.add_argument("--name", help="feed name, used in the entry ids")
    parser.add_argument("--title", help="feed title")
    parser.add_argument("--site-link", help="alternate link for the folded feed")
    parser.add_argument("--self-link", default="", help="self link for the folded feed")
    parser.add_argument(
        "--bucket",
        choices=("published", "updated"),
        default="published",
        help="which source timestamp decides the day (default: published)",
    )
    parser.add_argument("--tz", help="IANA timezone for day boundaries (default: local)")
    parser.add_argument("-o", "--out", help="write to this file instead of stdout")
    args = parser.parse_args(argv)

    tz = ZoneInfo(args.tz) if args.tz else _local_timezone()

    feeds = [parse(fetch(url)) for url in args.source]
    entries = _unique(entry for feed in feeds for entry in feed.entries)

    digests = group_by_day(entries, tz=tz, bucket=args.bucket)
    payload = render_atom(
        digests,
        name=args.name or _default_name(args.source[0]),
        title=args.title or f"{feeds[0].title} daily",
        link=args.site_link or feeds[0].link,
        tz=tz,
        self_link=args.self_link,
    )

    if args.out:
        with open(args.out, "wb") as handle:
            handle.write(payload)
    else:
        sys.stdout.buffer.write(payload)
    return 0


def _unique(entries) -> list[Entry]:
    seen: dict[str, Entry] = {}
    for entry in entries:
        seen.setdefault(entry.id or entry.link, entry)
    return list(seen.values())


def _default_name(url: str) -> str:
    host = urlsplit(url).hostname or url
    return host.removeprefix("www.")


def _local_timezone() -> tzinfo:
    name = os.environ.get("TZ")
    if name:
        return ZoneInfo(name)
    return datetime.now().astimezone().tzinfo  # type: ignore[return-value]
