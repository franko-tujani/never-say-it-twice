from __future__ import annotations

import math
import os
import re
import time
from pathlib import Path
from typing import Optional, Tuple

from .approve import Call
from .checkfiles import CHECKS_DIR
from .gate import covers, is_yes, read_proposal
from .hookio import cli_root_from, data_dir, log_error, unattended
from .rules import load_rules
from .secrets import find_secret, secret_reason
from .state import _read_json, _write_json_atomic, safe_session_id

# The yes gate's session state, in its own folder: only Stop and UserPromptSubmit write the gate file.
# PreToolUse reads it, and appends one byte per tool call to the count file, so no read-modify-write
# by a tool call can bring an old approval back.

APPROVAL_SECONDS = 600  # a yes approves for this long at most, even when no Stop or prompt follows
SETTLE_SECONDS = 2  # a yes sent sooner after the proposal was typed before the person saw it
READ_ONLY_VERBS = ("broke", "list", "until-check")
_SLUG = re.compile(r"^[A-Za-z0-9._-]{1,80}$")


def _path(session_id: object, suffix: str) -> Path:
    return data_dir() / "gate" / (safe_session_id(session_id) + suffix)


def _proposal(raw: object) -> Optional[dict]:
    """The last reply's proposal: a new rule, housekeeping (drop), and the slugs it named. Any other shape is None."""
    if not isinstance(raw, dict) or not isinstance(raw.get("slugs"), list):
        return None
    if not isinstance(raw.get("new"), bool) or not isinstance(raw.get("drop"), bool):
        return None
    if not all(isinstance(s, str) and _SLUG.fullmatch(s) for s in raw["slugs"]):
        return None
    return {"new": raw["new"], "drop": raw["drop"], "slugs": list(raw["slugs"])}


def _when(raw: object) -> Optional[float]:
    ok = isinstance(raw, (int, float)) and not isinstance(raw, bool) and math.isfinite(raw)
    return float(raw) if ok else None


class GateState:
    """What the last reply proposed and when, whether a yes to it approved this turn and when, and whether
    the person's message hit the decision words. No text: slugs, booleans and times."""

    def __init__(self, path: Path, proposal: Optional[dict] = None, approved: bool = False,
                 approved_at: Optional[float] = None, nudged: bool = False, proposed_at: Optional[float] = None):
        self.path = path
        self.proposal = proposal
        self.proposed_at = proposed_at
        self.approved = approved
        self.approved_at = approved_at
        self.nudged = nudged

    @classmethod
    def load(cls, session_id: object) -> "GateState":
        path = _path(session_id, ".json")
        raw = _read_json(path)
        return cls(path, _proposal(raw.get("proposal")), raw.get("approved") is True,
                   _when(raw.get("approved_at")), raw.get("nudged") is True, _when(raw.get("proposed_at")))

    def approved_now(self) -> bool:
        """Approved, and the yes is at most APPROVAL_SECONDS old; a time in the future is no approval."""
        if not self.approved or self.approved_at is None:
            return False
        return 0 <= time.time() - self.approved_at <= APPROVAL_SECONDS

    def settled(self) -> bool:
        """The proposal was noted at least SETTLE_SECONDS ago; a time in the future is not."""
        # in `claude -p` no message is typed ahead, and a chained --resume sends its yes within the settle
        wait = 0 if unattended() else SETTLE_SECONDS
        return self.proposed_at is not None and time.time() - self.proposed_at >= wait

    def save_or_forget(self, what: str) -> None:
        """Save; when that fails, delete the gate file, so an old approval can't outlive it."""
        try:
            _write_json_atomic(self.path, {"proposal": _proposal(self.proposal), "proposed_at": self.proposed_at,
                                           "approved": self.approved, "approved_at": self.approved_at,
                                           "nudged": self.nudged})
        except Exception as exc:
            log_error(exc, what)
            try:
                self.path.unlink()
            except OSError:
                pass


def note_reply(payload: dict, root: Path) -> Tuple[bool, bool]:
    """Stop: note what the reply just finished proposed. The turn's approval ends here, and so does the
    nudge: it is asked about once. Returns (the nudge was still set, the reply holds a proposal);
    on any error (False, True), so the caller does not ask."""
    try:
        state = GateState.load(payload.get("session_id"))
    except Exception as exc:
        log_error(exc, "Stop gate")
        return False, True
    was_nudged = state.nudged
    state.approved, state.approved_at, state.nudged = False, None, False
    proposed = True
    message = payload.get("last_assistant_message")
    try:
        state.proposal = read_proposal(message, load_rules(root)[0]) if isinstance(message, str) else None
        proposed = state.proposal is not None
    except Exception as exc:
        log_error(exc, "Stop proposal")
        state.proposal = None
    state.proposed_at = time.time() if state.proposal is not None else None
    state.save_or_forget("Stop")
    return was_nudged, proposed


def note_prompt(payload: dict, prompt: object, nudged: bool) -> None:
    """UserPromptSubmit: a yes to the noted proposal approves this turn. `approved` still set means no
    Stop ran since the last yes (an interrupted turn); a yes within SETTLE_SECONDS of the proposal may have
    been typed ahead. Then, as for any other message, the note is cleared."""
    _reset_calls(payload.get("session_id"))
    try:
        state = GateState.load(payload.get("session_id"))
    except Exception as exc:
        log_error(exc, "UserPromptSubmit gate")
        return
    if (state.proposal is not None and not state.approved and state.settled()
            and isinstance(prompt, str) and is_yes(prompt)):
        state.approved, state.approved_at = True, time.time()
    else:
        state.approved, state.approved_at, state.proposal, state.proposed_at = False, None, None, None
    state.nudged = nudged
    state.save_or_forget("UserPromptSubmit")


def count_call(payload: dict) -> None:
    """PreToolUse: one more tool call since the person's message. Best effort."""
    try:
        path = _path(payload.get("session_id"), ".calls")
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(path), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        try:
            os.write(fd, b".")
        finally:
            os.close(fd)
    except Exception as exc:
        log_error(exc, "tool call count")


def _reset_calls(session_id: object) -> None:
    try:
        os.truncate(str(_path(session_id, ".calls")), 0)
    except FileNotFoundError:
        pass
    except Exception as exc:
        log_error(exc, "tool call count")


def tool_calls(session_id: object) -> int:
    """Tool calls since the person's last message; 0 when unknown."""
    try:
        return _path(session_id, ".calls").stat().st_size
    except FileNotFoundError:
        return 0
    except Exception as exc:
        log_error(exc, "tool call count")
        return 0


def keep_secret(call: Optional[Call], root: Path) -> Optional[str]:
    """The guard's deny reason when a keep call's values hold a secret; it names the kind, never the value."""
    if call is None or call.verb != "keep":
        return None
    for value in call.values():
        label = find_secret(value, root)
        if label:
            return secret_reason(label)
    return None


def approves(payload: dict, root: Path, call: Call) -> bool:
    """True when this own call may run with no permission prompt. Any doubt or error is False."""
    try:
        return _approves(payload, root, call)
    except Exception as exc:
        log_error(exc, "yes gate")
        return False


def _under(path: str, folder: str) -> bool:
    return path != folder and path.startswith(os.path.join(folder, ""))


def inside_claude(root: Path, call: Call) -> bool:
    """Everything this call could write or delete resolves inside <root>/.claude/: the three folders, the
    named rule's file and its check. The CLI follows a linked rule file on purpose; the hook approves none."""
    base = os.path.realpath(str(root / ".claude"))
    if not _under(base, str(root)):
        return False
    paths = [root / ".claude" / folder for folder in ("rules", "learned", "checks")]
    if call.slug is not None:
        paths.append(root / CHECKS_DIR / (call.slug + ".py"))
        for rule in load_rules(root)[0]:
            if rule.slug == call.slug:
                paths.append(rule.path)
                if rule.breaks_check:
                    paths.append(root / CHECKS_DIR / rule.breaks_check)
    return all(_under(os.path.realpath(str(path)), base) for path in paths)


def _approves(payload: dict, root: Path, call: Call) -> bool:
    cwd = payload.get("cwd")
    # the root the CLI would write to, from the command's cwd, must be the one this hook reads
    if not isinstance(cwd, str) or not os.path.isabs(cwd) or cli_root_from(Path(cwd), None) != root:
        return False
    if call.verb in ("keep", "drop", "broke") and not inside_claude(root, call):
        return False
    if call.verb in READ_ONLY_VERBS:
        return True
    session = payload.get("session_id")
    if not isinstance(session, str) or safe_session_id(session) != session:
        return False  # an id the file name would change could share another session's state
    if payload.get("agent_id") is not None:
        return False  # a subagent's call: the yes was said to the main conversation
    state = GateState.load(session)
    slugs = [r.slug for r in load_rules(root)[0]]
    if call.slug is not None and slugs.count(call.slug) > 1:
        return False  # two rules share the name
    return covers(state.proposal, state.approved_now(), call, set(slugs))
