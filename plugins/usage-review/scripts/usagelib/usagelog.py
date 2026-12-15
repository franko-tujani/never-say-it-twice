"""Reads one usage log, usage/*.jsonl: what hooks wrote about checks a transcript does not show."""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from usagelib.transcript import parse_time

OUTCOMES = ("pass", "refused", "off")


@dataclass
class LogRecord:
    time: datetime
    hook: str
    checks: Dict[str, str]   # check name -> "pass", "refused" or "off"
    reason: str              # why a check was off
    session: str             # the Claude session it ran in, or ""
    duration_ms: Optional[int]
    line: int                # from 1


def read_log(path: Path, since: datetime) -> Tuple[List[LogRecord], int]:
    """The file's records at or after since, and the count of lines that are not records: not JSON, no
    readable time, no hook, no checks or an unknown outcome. An optional field of the wrong type is
    left out and the record still counts. OSError when the file can't be opened."""
    recs: List[LogRecord] = []
    bad = 0
    with open(path, "rb") as f:
        try:
            for n, raw in enumerate(f, 1):
                if not raw.strip():
                    continue
                rec = _record(raw, n)
                if rec is None:
                    bad += 1
                elif rec.time >= since:
                    recs.append(rec)
        except OSError:
            bad += 1  # the file stopped being readable: what was read stays
    return recs, bad


def _record(raw: bytes, line: int) -> Optional[LogRecord]:
    try:
        data: Any = json.loads(raw.decode("utf-8", "replace"))
    except (ValueError, RecursionError):
        return None
    if not isinstance(data, dict):
        return None
    hook, checks = data.get("hook"), data.get("checks")
    reason, session, duration = data.get("reason"), data.get("session"), data.get("durationMs")
    time = parse_time(data["time"]) if isinstance(data.get("time"), str) else None
    if time is None or not isinstance(hook, str) or not hook or not isinstance(checks, dict) or not checks:
        return None
    if any(not isinstance(v, str) or v not in OUTCOMES for v in checks.values()):
        return None
    # A hook that quotes its duration still has its refusal counted.
    if not isinstance(reason, str):
        reason = ""
    if not isinstance(session, str):
        session = ""
    if isinstance(duration, bool) or not isinstance(duration, int):
        duration = None
    return LogRecord(time, hook, dict(checks), reason, session, duration, line)
