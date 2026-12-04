from __future__ import annotations

from pathlib import Path
from typing import Callable, Dict, List, Optional

from .hookio import context, data_dir, deny
from .match import command_matches, edited_path, path_matches
from .rules import Rule, bump_broken, load_rules
from .secrets import find_secret, is_instruction_file
from .state import SessionState, prune_sessions

Handler = Callable[[dict, Path], Optional[dict]]


def _noop(payload: dict, root: Path) -> Optional[dict]:
    return None


def _session_start(payload: dict, root: Path) -> Optional[dict]:
    prune_sessions(data_dir())
    return None


def rule_broken_by(rule: Rule, tool_name: str, tool_input: dict, root: Path) -> bool:
    """True when this Bash command or file edit is the action the rule forbids."""
    if tool_name == "Bash":
        command = tool_input.get("command")
        return isinstance(command, str) and command_matches(rule.breaks_run, command)
    rel = edited_path(tool_name, tool_input, root)
    if rel is None or rel.startswith(".claude/"):
        return False
    return path_matches(rule.breaks_edit, rel)


def _output(event: str, contexts: List[str], deny_reason: Optional[str]) -> Optional[dict]:
    """One hook result: a deny wins; otherwise the contexts joined by a blank line; else nothing."""
    if deny_reason:
        return deny(deny_reason)
    return context(event, "\n\n".join(contexts)) if contexts else None


def _broken_rules(payload: dict, root: Path) -> List[Rule]:
    tool_name = payload.get("tool_name") or ""
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        return []
    return [r for r in load_rules(root)[0]
            if (r.breaks_run or r.breaks_edit) and rule_broken_by(r, tool_name, tool_input, root)]


def _blocked_reason(rule: Rule) -> str:
    return ("nsit: this breaks a project rule.\n%s\nWhy: %s\nTo lift it, the person edits or deletes %s."
            % (rule.text, rule.why, rule.rel))


def _break_note(rule: Rule) -> str:
    count = bump_broken(rule)
    note = "nsit: this broke rule %s (%s). Undo it if it wasn't asked for." % (rule.slug, rule.text)
    if count >= 2:
        note += "\nPropose to the person turning this rule into a block (one-word yes)."
    return note


def _reminder(rule: Rule) -> str:
    text = "nsit rule (%s): %s" % (rule.rel, rule.text)
    if rule.why:
        text += "\nWhy: %s" % rule.why
    until = rule.until
    if until and until.get("when"):
        text += "\nThis rule holds until: %s. If that may have happened, ask the person." % until["when"]
    return text


def _command_reminders(payload: dict, root: Path) -> List[Rule]:
    """Rules scoped to this Bash command that this session has not been reminded of yet."""
    tool_input = payload.get("tool_input")
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    if payload.get("tool_name") != "Bash" or not isinstance(command, str) or not command.strip():
        return []
    state = SessionState.load(data_dir(), payload.get("session_id"))
    return [r for r in load_rules(root)[0]
            if r.commands and r.slug not in state.shown and command_matches(r.commands, command)]


def _mark_shown(payload: dict, rules: List[Rule]) -> None:
    state = SessionState.load(data_dir(), payload.get("session_id"))
    state.shown.update(r.slug for r in rules)
    state.save()


def _written_texts(tool_name: str, tool_input: dict) -> List[str]:
    """The new text a Write, Edit or MultiEdit puts into a file."""
    if tool_name == "Write":
        texts = [tool_input.get("content")]
    elif tool_name == "Edit":
        texts = [tool_input.get("new_string")]
    elif tool_name == "MultiEdit":
        edits = tool_input.get("edits")
        texts = [e.get("new_string") for e in edits if isinstance(e, dict)] if isinstance(edits, list) else []
    else:
        texts = []
    return [t for t in texts if isinstance(t, str)]


def _secret_in_instruction_file(payload: dict, root: Path) -> Optional[str]:
    """A deny reason when this edit would put a secret into CLAUDE.md or a rule file."""
    tool_name = payload.get("tool_name") or ""
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        return None
    rel = edited_path(tool_name, tool_input, root)
    if rel is None or not is_instruction_file(rel):
        return None
    for text in _written_texts(tool_name, tool_input):
        label = find_secret(text, root)
        if label:
            return "nsit: remove the secret value (%s); describe where it lives instead." % label
    return None


def _pre_tool_use(payload: dict, root: Path) -> Optional[dict]:
    contexts: List[str] = []
    deny_reason = _secret_in_instruction_file(payload, root)
    if not deny_reason:
        blocking = [r for r in _broken_rules(payload, root) if r.block]
        if blocking:
            deny_reason = _blocked_reason(blocking[0])
    if not deny_reason:
        reminders = _command_reminders(payload, root)
        if reminders:
            contexts += [_reminder(r) for r in reminders]
            _mark_shown(payload, reminders)
    return _output("PreToolUse", contexts, deny_reason)


def _post_tool_use(payload: dict, root: Path) -> Optional[dict]:
    contexts: List[str] = []
    contexts += [_break_note(r) for r in _broken_rules(payload, root) if not r.block]
    return _output("PostToolUse", contexts, None)


# Later tasks add their parts to the two handlers above or replace the other entries.
HANDLERS: Dict[str, Handler] = {
    "SessionStart": _session_start,
    "UserPromptSubmit": _noop,
    "PreToolUse": _pre_tool_use,
    "PostToolUse": _post_tool_use,
    "PostToolUseFailure": _noop,
}
