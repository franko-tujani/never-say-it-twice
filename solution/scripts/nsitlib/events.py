from __future__ import annotations

from pathlib import Path
from typing import Callable, Dict, Optional

Handler = Callable[[dict, Path], Optional[dict]]


def _noop(payload: dict, root: Path) -> Optional[dict]:
    return None


# Later tasks replace these entries with real handlers.
HANDLERS: Dict[str, Handler] = {
    "SessionStart": _noop,
    "UserPromptSubmit": _noop,
    "PreToolUse": _noop,
    "PostToolUse": _noop,
    "PostToolUseFailure": _noop,
}
