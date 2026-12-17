"""The feeds feedfold knows how to fold."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Preset:
    sources: tuple[str, ...]
    title: str
    site_link: str
    bucket: str
    timezone: str


PRESETS: dict[str, Preset] = {
    "v2ex": Preset(
        sources=("https://www.v2ex.com/index.xml",),
        title="V2EX daily",
        site_link="https://www.v2ex.com/",
        bucket="published",
        timezone="Asia/Shanghai",
    ),
}
