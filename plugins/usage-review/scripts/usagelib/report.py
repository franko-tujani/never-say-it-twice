"""Prints a Report: as JSON, or as the hooks table, the skills table and the unread line."""
from __future__ import annotations

import json
from typing import List, Optional

from usagelib.collect import Report

HOOK_COLUMNS = ["hook", "runs", "blocks", "block %", "errors", "cancelled", "overrides", "median ms",
                "slowest ms", "sessions"]
SKILL_COLUMNS = ["skill", "by Claude", "by user", "sessions"]

# The widest hook key the table prints; a longer one ends in "…".
KEY_WIDTH = 60


def to_json(report: Report) -> str:
    return json.dumps({"since": report.since.isoformat(), "hooks": report.hooks, "skills": report.skills,
                       "events": report.events, "unread": report.unread}, indent=2, ensure_ascii=False) + "\n"


def to_text(report: Report, all_sessions: bool) -> str:
    """The hooks table, the skills table and the unread count. Without all_sessions a row shows the
    first 8 characters of up to five sessions; with it, every session follows its row on its own line,
    with its transcript. A key longer than KEY_WIDTH is cut to fit; the JSON keeps it whole."""
    hooks = [HOOK_COLUMNS]
    for h in report.hooks:
        rate = "%.1f" % (h["blocks"] * 100 / h["runs"]) if h["runs"] > 0 else ""
        hooks.append([cut(h["key"]), str(h["runs"]), str(h["blocks"]), rate, str(h["errors"]),
                      str(h["cancelled"]), str(h["overrides"]), ms_cell(h.get("medianMs")),
                      ms_cell(h.get("slowestMs")), sessions_cell(h["sessions"], all_sessions)])
        for rule, count in sorted(h.get("rules", {}).items()):
            hooks.append(["  %s:" % rule, "", str(count)])
        hooks += session_lines(report, len(HOOK_COLUMNS), h["sessions"], all_sessions)
    skills = [SKILL_COLUMNS]
    for sk in report.skills:
        skills.append([sk["name"], str(sk["byClaude"]), str(sk["byUser"]),
                       sessions_cell(sk["sessions"], all_sessions)])
        skills += session_lines(report, len(SKILL_COLUMNS), sk["sessions"], all_sessions)
    since = report.since
    lines = ["Usage since %04d-%02d-%02d" % (since.year, since.month, since.day), ""]
    lines += table(hooks) + [""] + table(skills) + [""]
    lines.append("unread: %s in %s" % (plural(report.unread["records"], "record"),
                                       plural(report.unread["files"], "file")))
    return "\n".join(lines) + "\n"


def table(rows: List[List[str]]) -> List[str]:
    """Each column as wide as its widest cell plus two spaces; the last column is not padded, and no
    line ends in spaces."""
    columns = max(len(r) for r in rows)
    widths = [max(len(r[c]) for r in rows if c < len(r)) + 2 for c in range(columns - 1)]
    return ["".join(cell.ljust(widths[c]) if c < columns - 1 else cell for c, cell in enumerate(r)).rstrip(" ")
            for r in rows]


def cut(key: str) -> str:
    return key[:KEY_WIDTH - 1] + "…" if len(key) > KEY_WIDTH else key


def ms_cell(ms: Optional[int]) -> str:
    return "" if ms is None else str(ms)


def sessions_cell(ids: List[str], all_sessions: bool) -> str:
    if all_sessions:
        return ""
    cells = [i[:8] for i in ids[:5]]
    if len(ids) > 5:
        cells.append("+%d" % (len(ids) - 5))
    return " ".join(cells)


def session_lines(report: Report, columns: int, ids: List[str], all_sessions: bool) -> List[List[str]]:
    """Each session under the sessions column, with its transcript when one was read."""
    if not all_sessions:
        return []
    out = []
    for i in ids:
        path = report.paths.get(i, "")
        out.append([""] * (columns - 1) + [i + "  " + path if path else i])
    return out


def plural(n: int, word: str) -> str:
    return "1 %s" % word if n == 1 else "%d %ss" % (n, word)
