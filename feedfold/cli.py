"""Command line entry point."""

from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, tzinfo
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from .atom import group_by_day, render_atom
from .server import serve
from .source import Entry, fetch, parse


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
    parser.add_argument(
        "--serve",
        nargs="?",
        const=8787,
        type=int,
        metavar="PORT",
        help="serve the feed over HTTP instead of printing it (default port: 8787)",
    )
    parser.add_argument("--host", default="127.0.0.1", help="address to serve on")
    parser.add_argument(
        "--ttl",
        type=float,
        default=300,
        metavar="SECONDS",
        help="how long a served document is reused before refetching (default: 300)",
    )
    args = parser.parse_args(argv)

    tz = ZoneInfo(args.tz) if args.tz else _local_timezone()
    name = args.name or _default_name(args.source[0])

    def render(self_link: str) -> bytes:
        feeds = [parse(fetch(url)) for url in args.source]
        entries = _unique(entry for feed in feeds for entry in feed.entries)
        digests = group_by_day(entries, tz=tz, bucket=args.bucket)
        return render_atom(
            digests,
            name=name,
            title=args.title or f"{feeds[0].title} daily",
            link=args.site_link or feeds[0].link,
            tz=tz,
            self_link=self_link,
        )

    if args.serve is not None:
        serve(
            path=f"/{name}.xml",
            render=lambda: render(_served_url(args, name)),
            host=args.host,
            port=args.serve,
            ttl=args.ttl,
        )
        return 0

    payload = render(args.self_link)
    if args.out:
        with open(args.out, "wb") as handle:
            handle.write(payload)
    else:
        sys.stdout.buffer.write(payload)
    return 0


def _served_url(args: argparse.Namespace, name: str) -> str:
    host = "localhost" if args.host in ("127.0.0.1", "0.0.0.0") else args.host
    return f"http://{host}:{args.serve}/{name}.xml"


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
