from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import time
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set

from .match import command_segments


def _read_json(path: Path) -> dict:
    """Return the JSON object in `path`, or {} when it is missing or corrupt."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_json_atomic(path: Path, data: dict) -> None:
    """Write via a temp file in the same folder, then replace, so readers never see half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle)
        os.replace(tmp, str(path))
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def safe_session_id(session_id) -> str:
    if not isinstance(session_id, str):
        return "unknown"
    return re.sub(r"[^A-Za-z0-9_-]", "", session_id) or "unknown"


def _checks(raw: object) -> Dict[str, List[list]]:
    """Check hits kept between Pre and Post; anything that isn't [slug, line] pairs is dropped."""
    result: Dict[str, List[list]] = {}
    if not isinstance(raw, dict):
        return result
    for use_id, hits in raw.items():
        if isinstance(use_id, str) and isinstance(hits, list):
            pairs = [[h[0], h[1]] for h in hits if isinstance(h, list) and len(h) == 2 and isinstance(h[0], str)
                     and isinstance(h[1], int) and not isinstance(h[1], bool)]
            if pairs:
                result[use_id] = pairs
    return result


def text_key(text: str) -> str:
    """A short hash of a command fingerprint or task word. State keeps this, never the words,
    so a secret typed into a command cannot end up in what nsit keeps."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16] if text else ""


_KEY = re.compile(r"^[0-9a-f]{16}$")


def _failures(raw: object) -> List[dict]:
    """Failed commands as hashes and counts. Entries from older files, which held command text, are dropped."""
    found: List[dict] = []
    for entry in raw if isinstance(raw, list) else []:
        if not isinstance(entry, dict) or not isinstance(entry.get("key"), str) or not _KEY.match(entry["key"]):
            continue
        task, count = entry.get("task"), entry.get("count")
        found.append({"key": entry["key"],
                      "task": task if isinstance(task, str) and _KEY.match(task) else "",
                      "count": count if isinstance(count, int) and not isinstance(count, bool) else 1,
                      "resolved": bool(entry.get("resolved"))})
    return found


def _hashed(name: object) -> bool:
    """False for a `fail:` name that carries a fingerprint's words (older files) and not its hash."""
    return isinstance(name, str) and (not name.startswith("fail:") or bool(_KEY.match(name[len("fail:"):])))


class SessionState:
    """Per-session memory: reminders already shown, failed commands (as hashes) and approval counts."""

    def __init__(self, path: Path, shown: Set[str], failures: List[dict], approvals: Dict[str, int],
                 checks: Optional[Dict[str, List[list]]] = None):
        self.path = path
        self.shown = shown
        self.failures = failures
        self.approvals = approvals  # short-reply hash -> how often the person sent it
        self.checks = checks if checks is not None else {}  # tool_use_id -> [[slug, line], ...] found by Pre

    @classmethod
    def load(cls, data: Path, session_id: str) -> "SessionState":
        path = data / "sessions" / (safe_session_id(session_id) + ".json")
        raw = _read_json(path)
        shown = raw.get("shown")
        failures = raw.get("failures")
        approvals = raw.get("approvals")  # missing in session files from before this field existed
        return cls(
            path,
            {s for s in shown if _hashed(s)} if isinstance(shown, list) else set(),
            _failures(failures),
            {k: v for k, v in approvals.items() if isinstance(v, int) and not isinstance(v, bool)}
            if isinstance(approvals, dict) else {},
            _checks(raw.get("checks")),
        )

    def save(self) -> None:
        _write_json_atomic(self.path, {"shown": sorted(self.shown), "failures": self.failures,
                                         "approvals": self.approvals, "checks": self.checks})


def prune_sessions(data: Path, max_age_days: int = 7) -> None:
    """Delete session files, and the yes gate's (gatestate.py), not modified for `max_age_days`."""
    cutoff = time.time() - max_age_days * 24 * 60 * 60
    try:
        files = list((data / "sessions").glob("*.json")) + list((data / "gate").glob("*"))
    except OSError:
        return
    for path in files:
        try:
            if path.stat().st_mtime < cutoff:
                path.unlink()
        except OSError:
            continue


# A second word that only says "run what follows": the third word names the command.
RUNNER_WORDS = {"run", "exec", "x", "dlx", "-m", "flake"}


def fingerprint(command: str) -> str:
    """First two words of the first segment that is not a `cd`, three after a runner word
    (`bun run test`, `python3 -m pytest`), so each script of a runner is its own command.

    A command that is only `cd` falls back to its first segment.
    """
    segments = command_segments(command)
    if not segments:
        return ""
    chosen = next((s for s in segments if s.split()[:1] != ["cd"]), segments[0])
    words = chosen.split()
    if len(words) > 2 and words[1] in RUNNER_WORDS and not words[2].startswith("-"):
        return " ".join(words[:3])
    return " ".join(words[:2])


# a script or subcommand name, with an optional `:variant` (`test`, `build:signed`); not a flag, path or URL
_TASK = re.compile(r"^([A-Za-z][\w.-]*)(?::[\w.:-]+)?$")


def task_word(fp: str) -> str:
    """What a fingerprint does: its last word without a `:variant` (`npm run test:unit` -> `test`).
    Empty for a one-word fingerprint, or when the last word is a flag, a path, a URL or a runner word."""
    words = fp.split()
    match = _TASK.match(words[-1]) if len(words) > 1 else None
    return match.group(1) if match and match.group(1) not in RUNNER_WORDS else ""


class ProjectState:
    """Per-project counters, used only by the extensions."""

    def __init__(self, path: Path, counts: Dict[str, dict]):
        self.path = path
        self.counts = counts

    @classmethod
    def load(cls, data: Path, root: Path) -> "ProjectState":
        key = hashlib.sha256(str(root).encode("utf-8")).hexdigest()[:16]
        path = data / "projects" / (key + ".json")
        counts = _read_json(path).get("counts")
        return cls(path, {k: v for k, v in counts.items() if _hashed(k)} if isinstance(counts, dict) else {})

    def save(self) -> None:
        _write_json_atomic(self.path, {"counts": self.counts})


def _int_field(entry: object, key: str) -> Optional[int]:
    value = entry.get(key) if isinstance(entry, dict) else None
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def session_number(project: ProjectState) -> int:
    return _int_field(project.counts.get("sessions"), "n") or 0


def count_session(project: ProjectState) -> None:
    """One more session started. `since` keeps the count before tracking began."""
    entry = project.counts.get("sessions")
    n = session_number(project)
    since = _int_field(entry, "since")
    project.counts["sessions"] = {"n": n + 1, "since": n if since is None else since}
    project.save()


def record_hit(project: ProjectState, slugs: Iterable[str]) -> None:
    """Note that these rules were used in the current session; saves only when something changed."""
    n = session_number(project)
    changed = False
    for slug in slugs:
        if _int_field(project.counts.get("hit:" + slug), "session") != n:
            project.counts["hit:" + slug] = {"session": n}
            changed = True
    if changed:
        project.save()
