"""Load the feedfold config file."""

from __future__ import annotations

import tomllib
from dataclasses import asdict, dataclass
from pathlib import Path

from .feeds import PRESETS

DEFAULT_CONFIG = ".feedfold.toml"


@dataclass(frozen=True)
class Feed:
    name: str
    sources: tuple[str, ...]
    title: str
    site_link: str
    timezone: str
    bucket: str
    state: Path


@dataclass(frozen=True)
class Config:
    feeds: tuple[Feed, ...]
    interval: float
    keep_days: int
    host: str
    port: int


def load(path: str | Path) -> Config:
    path = Path(path)
    data = tomllib.loads(path.read_text())
    state_root = path.resolve().parent / data.get("state", "state")
    return Config(
        feeds=tuple(_feed(name, state_root / name) for name in PRESETS),
        interval=float(data.get("interval", 3600)),
        keep_days=int(data.get("keep_days", 7)),
        host=data.get("host", "127.0.0.1"),
        port=int(data.get("port", 8787)),
    )


def _feed(name: str, state: Path) -> Feed:
    return Feed(name=name, state=state, **asdict(PRESETS[name]))
