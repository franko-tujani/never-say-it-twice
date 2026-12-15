"""Reads one Claude folder and counts its hooks and skills into a Report."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, List


class ReadError(Exception):
    """A file that is there but can't be used; the message names it."""


@dataclass
class Report:
    since: datetime                                  # aware, local
    hooks: List[dict] = field(default_factory=list)   # most blocks first, then most runs, then key
    skills: List[dict] = field(default_factory=list)  # most uses first, then name
    events: List[dict] = field(default_factory=list)  # by time
    unread: dict = field(default_factory=lambda: {"records": 0, "files": 0})
    paths: Dict[str, str] = field(default_factory=dict)  # session -> its transcript; not in the JSON


def collect(claude_dir: Path, since: datetime) -> Report:
    return Report(since=since)
