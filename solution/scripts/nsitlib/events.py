from __future__ import annotations

from pathlib import Path
from typing import Callable, Dict, Optional

from .hookio import data_dir
from .state import prune_sessions

Handler = Callable[[dict, Path], Optional[dict]]


def _noop(payload: dict, root: Path) -> Optional[dict]:
    return None


def _session_start(payload: dict, root: Path) -> Optional[dict]:
    prune_sessions(data_dir())
    return None


# Later tasks replace these entries with real handlers.
HANDLERS: Dict[str, Handler] = {
    "SessionStart": _session_start,
    "UserPromptSubmit": _noop,
    "PreToolUse": _noop,
    "PostToolUse": _noop,
    "PostToolUseFailure": _noop,
}
