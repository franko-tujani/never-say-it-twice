from __future__ import annotations

import datetime
import json
import os
import traceback
from pathlib import Path
from typing import Optional


def read_payload(stream) -> dict:
    """Parse the hook JSON from stream; anything unusable becomes {}."""
    try:
        data = json.loads(stream.read())
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def project_root(payload: dict) -> Path:
    raw = os.environ.get("CLAUDE_PROJECT_DIR") or payload.get("cwd") or os.getcwd()
    return Path(raw).resolve()


def data_dir() -> Path:
    raw = os.environ.get("CLAUDE_PLUGIN_DATA")
    path = Path(raw) if raw else Path.home() / ".claude" / "plugins" / "data" / "nsit"
    path.mkdir(parents=True, exist_ok=True)
    return path


def context(event: str, text: str) -> dict:
    return {"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}


def deny(reason: str) -> dict:
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                   "permissionDecision": "deny",
                                   "permissionDecisionReason": reason}}


def log_error(exc: BaseException, event: Optional[str] = None) -> None:
    """Append a timestamped traceback to errors.log. Never raises."""
    try:
        stamp = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
        trace = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        with open(str(data_dir() / "errors.log"), "a", encoding="utf-8") as fh:
            fh.write("%s %s\n%s\n" % (stamp, event or "-", trace))
    except BaseException:
        pass
