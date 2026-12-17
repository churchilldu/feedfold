"""Fetch and parse source feeds (Atom 1.0 and RSS 2.0)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import urllib.request
import xml.etree.ElementTree as ET

ATOM = "{http://www.w3.org/2005/Atom}"
CONTENT = "{http://purl.org/rss/1.0/modules/content/}"

USER_AGENT = "feedfold/0.1"


@dataclass(frozen=True)
class Entry:
    id: str
    title: str
    link: str
    author: str
    published: datetime | None
    updated: datetime | None
    content: str


@dataclass(frozen=True)
class SourceFeed:
    title: str
    link: str
    entries: tuple[Entry, ...]


def fetch(url: str, timeout: float = 30.0) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def parse(document: bytes) -> SourceFeed:
    root = ET.fromstring(document)
    if root.tag == f"{ATOM}feed":
        return _parse_atom(root)
    if root.tag == "rss":
        return _parse_rss(root)
    raise ValueError(f"unsupported feed root element: {root.tag}")


def _parse_atom(root: ET.Element) -> SourceFeed:
    entries = tuple(
        Entry(
            id=_clean(node.findtext(f"{ATOM}id")),
            title=_clean(node.findtext(f"{ATOM}title")),
            link=_atom_link(node),
            author=_clean(node.findtext(f"{ATOM}author/{ATOM}name")),
            published=_parse_rfc3339(node.findtext(f"{ATOM}published")),
            updated=_parse_rfc3339(node.findtext(f"{ATOM}updated")),
            content=node.findtext(f"{ATOM}content")
            or node.findtext(f"{ATOM}summary")
            or "",
        )
        for node in root.findall(f"{ATOM}entry")
    )
    return SourceFeed(
        title=_clean(root.findtext(f"{ATOM}title")),
        link=_atom_link(root),
        entries=entries,
    )


def _parse_rss(root: ET.Element) -> SourceFeed:
    channel = root.find("channel")
    if channel is None:
        raise ValueError("rss document without <channel>")
    entries = []
    for node in channel.findall("item"):
        link = _clean(node.findtext("link"))
        entries.append(
            Entry(
                id=_clean(node.findtext("guid")) or link,
                title=_clean(node.findtext("title")),
                link=link,
                author=_clean(node.findtext("author")),
                published=_parse_rfc822(node.findtext("pubDate")),
                updated=None,
                content=node.findtext(f"{CONTENT}encoded")
                or node.findtext("description")
                or "",
            )
        )
    return SourceFeed(
        title=_clean(channel.findtext("title")),
        link=_clean(channel.findtext("link")),
        entries=tuple(entries),
    )


def _atom_link(node: ET.Element) -> str:
    fallback = ""
    for link in node.findall(f"{ATOM}link"):
        href = link.get("href", "")
        if link.get("rel", "alternate") == "alternate":
            return href
        fallback = fallback or href
    return fallback


def _parse_rfc3339(value: str | None) -> datetime | None:
    if not value or not value.strip():
        return None
    try:
        moment = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def _parse_rfc822(value: str | None) -> datetime | None:
    if not value or not value.strip():
        return None
    try:
        moment = parsedate_to_datetime(value.strip())
    except (TypeError, ValueError):
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def _clean(value: str | None) -> str:
    return " ".join((value or "").split())
