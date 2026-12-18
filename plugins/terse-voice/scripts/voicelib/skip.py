"""The skip file: the one way past a refusal. Only the person creates it; it lets one post through within ten
minutes and is recorded for usage-review. Ports Go's voice/skip.go and repo.IsSkipFile.

The guard runs on every call, so this module loads little: datetime only when a record is written."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import List, Mapping, Optional

FRESH_SECONDS = 600
NAME = ".terse-skip"


def claude_dir(env: Mapping[str, str]) -> Path:
    """The Claude folder, which holds the skip file and terse-voice.json: $CLAUDE_CONFIG_DIR, else
    ~/.claude."""
    custom = env.get("CLAUDE_CONFIG_DIR")
    if custom:
        return Path(custom)
    return Path(os.path.expanduser("~")) / ".claude"


def skip_path(claude: Path) -> Path:
    return claude / NAME


def use_skip(claude: Path, now: float) -> bool:
    """Delete the skip file when it is there, fresh or old. True only when it was fresh and is gone. A path
    that cannot be deleted (a directory, a folder that is not writable) counts as no skip file."""
    path = skip_path(claude)
    try:
        modified = os.lstat(path).st_mtime
        os.remove(path)
    except OSError:
        return False
    return not os.path.lexists(path) and now - modified < FRESH_SECONDS


def names_skip(command: str) -> bool:
    return NAME in command.lower()


def _same(a: str, b: str) -> bool:
    return a.rstrip("/").lower() == b.rstrip("/").lower()


def is_skip_file(claude: Path, path: str, cwd: Optional[str]) -> bool:
    """Whether path (relative ones from cwd) is the skip file: as given or with symlinks resolved, against
    the skip file as it is, with its folder resolved, and what it points to when it is a symlink."""
    skip = str(skip_path(claude))
    protected = {skip, os.path.join(os.path.realpath(str(claude)), NAME), os.path.realpath(skip)}
    given = path if os.path.isabs(path) or not cwd else os.path.join(cwd, path)
    given = os.path.normpath(given)
    asked = {given, os.path.realpath(given)}
    return any(_same(a, p) for a in asked for p in protected)


def record(claude: Path, session: str, problems: List[str], now: float) -> None:
    """One line in usage/terse-voice.jsonl, in usage-review's log shape. It never raises and never stops the
    post: a record that cannot be written is the one swallowed error that is the requirement."""
    from datetime import datetime, timezone

    when = datetime.fromtimestamp(now, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    line = json.dumps({"time": when, "hook": "pre-bash", "checks": {"terse-voice": "off"}, "session": session,
                       "reason": "; ".join(problems)}) + "\n"
    try:
        folder = claude / "usage"
        os.makedirs(folder, mode=0o700, exist_ok=True)
        fd = os.open(folder / "terse-voice.jsonl", os.O_APPEND | os.O_CREAT | os.O_WRONLY, 0o600)
        try:
            os.write(fd, line.encode("utf-8"))
        finally:
            os.close(fd)
    except OSError:
        pass
