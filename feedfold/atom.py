"""Fold a stream of entries into one Atom entry per day."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone, tzinfo
from html import escape, unescape
import re
import xml.etree.ElementTree as ET

from .source import Entry

ATOM_NS = "http://www.w3.org/2005/Atom"
CATEGORY_PREFIX = re.compile(r"\[([^\[\]]+)\]\s*(.*)")


@dataclass(frozen=True)
class DayDigest:
    day: str
    entries: tuple[Entry, ...]
    updated: datetime


def group_by_day(
    entries: list[Entry],
    *,
    tz: tzinfo,
    bucket: str = "published",
) -> list[DayDigest]:
    """Bucket entries by the local calendar day of their ``bucket`` timestamp."""
    buckets: defaultdict[str, list[Entry]] = defaultdict(list)
    for entry in entries:
        moment = _moment(entry, bucket)
        if moment is not None:
            buckets[moment.astimezone(tz).strftime("%Y-%m-%d")].append(entry)

    digests = []
    for day in sorted(buckets, reverse=True):
        day_entries = sorted(
            buckets[day],
            key=lambda entry: _moment(entry, bucket),
            reverse=True,
        )
        updated = max(
            moment or datetime.min.replace(tzinfo=timezone.utc)
            for entry in day_entries
            for moment in (entry.updated, entry.published)
        )
        digests.append(DayDigest(day, tuple(day_entries), updated))
    return digests


def finished_days(digests: list[DayDigest], *, today: str) -> list[DayDigest]:
    """Drop the current day: only days that have ended get published."""
    return [digest for digest in digests if digest.day < today]


def render_atom(
    digests: list[DayDigest],
    *,
    name: str,
    title: str,
    link: str,
    tz: tzinfo,
    self_link: str = "",
    now: datetime | None = None,
) -> bytes:
    ET.register_namespace("", ATOM_NS)
    feed = ET.Element(f"{{{ATOM_NS}}}feed")

    _text(feed, "title", title)
    _text(feed, "id", f"urn:feedfold:{name}")
    if self_link:
        _link(feed, "self", self_link)
    _link(feed, "alternate", link)
    _text(feed, "updated", _rfc3339(now or datetime.now(timezone.utc)))
    _text(feed, "generator", "feedfold")

    for digest in digests:
        groups = _group_by_category(digest.entries)
        entry = ET.SubElement(feed, f"{{{ATOM_NS}}}entry")
        _text(entry, "id", f"urn:feedfold:{name}:{digest.day}")
        _text(entry, "title", f"{digest.day} · {_items(len(digest.entries))}")
        _text(entry, "published", _rfc3339(_day_start(digest.day, tz)))
        _text(entry, "updated", _rfc3339(digest.updated))
        _link(entry, "alternate", link)
        for category in groups:
            if category:
                ET.SubElement(entry, f"{{{ATOM_NS}}}category").set("term", category)
        content = _text(entry, "content", _content_html(groups))
        content.set("type", "html")

    ET.indent(feed, space="  ")
    return ET.tostring(feed, encoding="utf-8", xml_declaration=True)


def _items(count: int) -> str:
    return f"{count} item" if count == 1 else f"{count} items"


def _group_by_category(entries: tuple[Entry, ...]) -> dict[str, list[tuple[str, Entry]]]:
    groups: dict[str, list[tuple[str, Entry]]] = {}
    for entry in entries:
        category, title = _split_category(entry.title)
        groups.setdefault(category, []).append((title, entry))
    if "推广" in groups:
        groups["推广"] = groups.pop("推广")
    return groups


def _split_category(title: str) -> tuple[str, str]:
    """Split a leading ``[node]`` prefix off a V2EX-style title."""
    match = CATEGORY_PREFIX.match(title)
    return (match.group(1), match.group(2).strip()) if match else ("", title)


def _moment(entry: Entry, bucket: str) -> datetime | None:
    return getattr(entry, bucket) or entry.published or entry.updated


def _day_start(day: str, tz: tzinfo) -> datetime:
    return datetime.fromisoformat(day).replace(tzinfo=tz).astimezone(timezone.utc)


def _content_html(groups: dict[str, list[tuple[str, Entry]]]) -> str:
    parts = []
    for category, items in groups.items():
        if category:
            parts.append(f"<h4>{escape(category)}</h4>")
        parts.append("<ol>")
        for title, entry in items:
            parts.append(
                f'<li><a href="{escape(entry.link, quote=True)}">'
                f"{escape(title)}</a>"
            )
            excerpt = _plain_text(entry.content)
            if excerpt:
                parts.append(f"<br><small>{escape(excerpt)}</small>")
            parts.append("</li>")
        parts.append("</ol>")
    return "".join(parts)


def _plain_text(content: str, limit: int = 400) -> str:
    text = " ".join(unescape(re.sub(r"<[^>]+>", " ", content)).split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _rfc3339(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _text(parent: ET.Element, tag: str, value: str) -> ET.Element:
    node = ET.SubElement(parent, f"{{{ATOM_NS}}}{tag}")
    node.text = value
    return node


def _link(parent: ET.Element, rel: str, href: str) -> ET.Element:
    node = ET.SubElement(parent, f"{{{ATOM_NS}}}link")
    node.set("rel", rel)
    node.set("href", href)
    return node
