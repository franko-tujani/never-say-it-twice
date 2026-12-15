"""Prints a Report: as JSON, or as the hooks table, the skills table and the unread line."""
from __future__ import annotations

import json

from usagelib.collect import Report

HOOK_COLUMNS = ["hook", "runs", "blocks", "block %", "errors", "cancelled", "overrides", "median ms",
                "slowest ms", "sessions"]
SKILL_COLUMNS = ["skill", "by Claude", "by user", "sessions"]


def to_json(report: Report) -> str:
    return json.dumps({"since": report.since.isoformat(), "hooks": report.hooks, "skills": report.skills,
                       "events": report.events, "unread": report.unread}, indent=2, ensure_ascii=False) + "\n"


def to_text(report: Report, all_sessions: bool) -> str:
    lines = ["Usage since %s" % report.since.strftime("%Y-%m-%d"), "", "  ".join(HOOK_COLUMNS), "",
             "  ".join(SKILL_COLUMNS), "",
             "unread: %s in %s" % (plural(report.unread["records"], "record"), plural(report.unread["files"], "file"))]
    return "\n".join(lines) + "\n"


def plural(n: int, word: str) -> str:
    return "1 %s" % word if n == 1 else "%d %ss" % (n, word)
