"""Keep every entry ever seen, one JSON file per day, so a finished day is complete.

The source feed only returns its latest 50 entries, which for V2EX is about two
and a half hours of traffic — not enough to reconstruct a day at midnight. So
each fetch is merged into the day file it belongs to, and the day file is what
gets rendered once the day has ended.
"""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

from .source import Entry


def read(directory: Path) -> dict[str, list[Entry]]:
    if not directory.exists():
        return {}
    days: dict[str, list[Entry]] = {}
    for path in sorted(directory.glob("*.json")):
        days[path.stem] = [_entry(record) for record in _load(path)]
    return days


def merge(directory: Path, days: dict[str, list[Entry]]) -> int:
    """Add entries to their day files, keyed by entry id. Returns how many were new."""
    directory.mkdir(parents=True, exist_ok=True)
    added = 0
    for day, entries in days.items():
        path = directory / f"{day}.json"
        known = {entry.id or entry.link: entry for entry in _read_day(path)}
        before = len(known)
        for entry in entries:
            known.setdefault(entry.id or entry.link, entry)
        added += len(known) - before
        if len(known) != before:
            _write_day(path, list(known.values()))
    return added


def prune(directory: Path, before_day: str) -> None:
    """Delete day files older than ``before_day`` (both ``YYYY-MM-DD``)."""
    if not directory.exists():
        return
    for path in directory.glob("*.json"):
        if path.stem < before_day:
            path.unlink()


def _load(path: Path) -> list[dict]:
    return json.loads(path.read_text())


def _read_day(path: Path) -> list[Entry]:
    return [_entry(record) for record in _load(path)] if path.exists() else []


def _write_day(path: Path, entries: list[Entry]) -> None:
    payload = [_record(entry) for entry in entries]
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False))
    os.replace(temporary, path)


def _record(entry: Entry) -> dict:
    return {
        "id": entry.id,
        "title": entry.title,
        "link": entry.link,
        "author": entry.author,
        "published": entry.published.isoformat() if entry.published else None,
        "updated": entry.updated.isoformat() if entry.updated else None,
        "content": entry.content,
    }


def _entry(record: dict) -> Entry:
    return Entry(
        id=record["id"],
        title=record["title"],
        link=record["link"],
        author=record["author"],
        published=_moment(record["published"]),
        updated=_moment(record["updated"]),
        content=record["content"],
    )


def _moment(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None
