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


def cli_root_from(cwd: Path, env_root: Optional[str]) -> Path:
    """Project root for a CLI verb: env_root ($CLAUDE_PROJECT_DIR), else the nearest folder up from cwd
    that holds .git or .claude/ (not the home folder's user-level .claude/), else cwd."""
    if env_root:
        return Path(env_root).resolve()
    here = cwd.resolve()
    home = Path.home().resolve()
    for folder in [here, *here.parents]:
        if (folder / ".git").exists() or (folder != home and (folder / ".claude").is_dir()):
            return folder
    return here


def cli_project_root() -> Path:
    return cli_root_from(Path.cwd(), os.environ.get("CLAUDE_PROJECT_DIR"))


def unattended() -> bool:
    """A `claude -p` run: nobody types a message (variable seen on 2.1.336, not documented)."""
    return os.environ.get("CLAUDE_CODE_SESSION_ATTENDED") == "0"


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


def allow(reason: str, context: Optional[str] = None) -> dict:
    out = {"hookEventName": "PreToolUse", "permissionDecision": "allow", "permissionDecisionReason": reason}
    if context:
        out["additionalContext"] = context
    return {"hookSpecificOutput": out}


def block_stop(reason: str) -> dict:
    return {"decision": "block", "reason": reason}


def log_error(exc: BaseException, event: Optional[str] = None) -> None:
    """Append a timestamped traceback to errors.log. Never raises."""
    try:
        stamp = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
        trace = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        with open(str(data_dir() / "errors.log"), "a", encoding="utf-8") as fh:
            fh.write("%s %s\n%s\n" % (stamp, event or "-", trace))
    except BaseException:
        pass
