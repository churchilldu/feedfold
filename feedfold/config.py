"""Load the feedfold config file."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

DEFAULT_CONFIG = ".feedfold.toml"


@dataclass(frozen=True)
class Config:
    name: str
    sources: tuple[str, ...]
    title: str
    site_link: str
    timezone: str
    bucket: str
    state: Path
    interval: float
    keep_days: int
    host: str
    port: int


def load(path: str | Path) -> Config:
    path = Path(path)
    data = tomllib.loads(path.read_text())
    name = data["name"]
    sources = tuple(data["sources"])
    return Config(
        name=name,
        sources=sources,
        title=data.get("title", name),
        site_link=data.get("site_link", _origin(sources[0])),
        timezone=data.get("timezone", ""),
        bucket=data.get("bucket", "published"),
        state=path.resolve().parent / data.get("state", f"state/{name}"),
        interval=float(data.get("interval", 3600)),
        keep_days=int(data.get("keep_days", 7)),
        host=data.get("host", "127.0.0.1"),
        port=int(data.get("port", 8787)),
    )


def _origin(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}/"
