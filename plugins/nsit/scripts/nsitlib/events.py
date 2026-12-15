from __future__ import annotations

import hashlib
import os
import re
import time
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from . import gatestate
from .approve import Call, own_call
from .checkfiles import CHECKS_DIR, added_lines, candidate_lines, run_check, text_after
from .checks import ended, housekeeping, today
from .hookio import allow, block_stop, cli_root_from, context, data_dir, deny, log_error, unattended
from .match import bash_written_paths, command_matches, command_segments, edited_path, path_matches, rel_to_root
from .rules import Rule, bump_broken, load_rules
from .secrets import find_secret, is_instruction_file, names_env_file, scrub, secret_reason
from .state import (ProjectState, SessionState, count_session, fingerprint, prune_sessions, record_hit,
                    safe_session_id, task_word, text_key)

Handler = Callable[[dict, Path], Optional[dict]]


ON_LINE = ("nsit is on: when the person states a decision, correction or reason worth keeping, "
           "says a kept rule was broken, or a command turns out to be the wrong one for this project and you find the one that works, "
           "follow the remember skill. /nsit:rules lists what is kept.")


def _session_start(payload: dict, root: Path) -> Optional[dict]:
    prune_sessions(data_dir())
    try:
        # a resume or compaction continues a session; a missing source counts, as older payloads lack it
        if payload.get("source") in (None, "startup", "clear"):
            count_session(ProjectState.load(data_dir(), root))
        note = housekeeping(root, today())
    except Exception as exc:  # a broken check must not hide the "nsit is on" line
        log_error(exc, "SessionStart")
        note = None
    return context("SessionStart", (note + "\n\n" if note else "") + ON_LINE)


def rule_broken_by(rule: Rule, tool_name: str, tool_input: dict, root: Path, cwd: Optional[Path] = None) -> bool:
    """True when this Bash command or file edit is the action the rule forbids.

    A Bash command also counts as an edit when it writes to a path the rule freezes."""
    if tool_name == "Bash":
        command = tool_input.get("command")
        if not isinstance(command, str):
            return False
        if command_matches(rule.breaks_run, command):
            return True
        # "rel/" lets a directory argument (rm -rf src/checkout) hit a `src/checkout/**` glob
        return not rule.has_check and any(
            not rel.startswith(".claude/")
            and (path_matches(rule.breaks_edit, rel) or path_matches(rule.breaks_edit, rel + "/"))
                   for rel in bash_written_paths(command, root, cwd))
    rel = edited_path(tool_name, tool_input, root)
    if rel is None or rel.startswith(".claude/") or rule.has_check:  # a check rule judges lines, not paths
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
    cwd = payload.get("cwd")
    cwd_path = Path(cwd) if isinstance(cwd, str) and cwd else None
    return [r for r in load_rules(root)[0]
            if (r.breaks_run or r.breaks_edit) and rule_broken_by(r, tool_name, tool_input, root, cwd_path)
            and not _over(r, root)]


def _over(rule: Rule, root: Path) -> bool:
    """True when the rule's `until` is met: it no longer blocks, counts or reminds; session start lists it."""
    return bool(rule.until) and ended(rule, root, today(), for_sure=True) is not None


def _bookkeep(action: Callable[[], None], what: str) -> None:
    """Run a state update; when state can't be written, the deny or reminder it belongs to still goes out."""
    try:
        action()
    except Exception as exc:
        log_error(exc, what)


def _blocked_reason(rule: Rule) -> str:
    return ("nsit: this breaks a project rule.\n%s\nWhy: %s\nTo lift it, the person edits or deletes %s."
            % (rule.text, rule.why, rule.rel))


def _break_note(rule: Rule) -> str:
    count = bump_broken(rule)
    note = "nsit: this broke rule %s (%s). Undo it if it wasn't asked for." % (rule.slug, rule.text)
    if count >= 2:
        note += "\nPropose to the person turning this rule into a block (one-word yes)."
    return note


def _with_line(note: str, line: int) -> str:
    first, sep, rest = note.partition("\n")
    return "%s (line %d)%s%s" % (first, line, sep, rest)


CHECK_BUDGET_SECONDS = 6


def _check_hits(payload: dict, root: Path) -> List[Tuple[Rule, int]]:
    """Rules whose check file flags a line this Edit, MultiEdit or Write adds; the line is 1-based."""
    tool_name = payload.get("tool_name") or ""
    tool_input = payload.get("tool_input")
    if tool_name not in ("Edit", "Write", "MultiEdit") or not isinstance(tool_input, dict):
        return []
    rel = edited_path(tool_name, tool_input, root)
    if rel is None or rel.startswith(".claude/"):
        return []
    rules = [r for r in load_rules(root)[0]
             if r.breaks_check and path_matches(r.breaks_edit, rel) and not _over(r, root)]
    if not rules:
        return []
    current: Optional[str]
    try:
        current = (root / rel).read_text(encoding="utf-8")
    except FileNotFoundError:
        current = None
    except (OSError, UnicodeDecodeError):
        return []
    if current is None and tool_name == "Write":
        current = ""  # a new file: every line is added
    after = text_after(tool_name, tool_input, current)
    if after is None:
        return []
    lines = after.splitlines()
    added = added_lines(current or "", after)
    hits: List[Tuple[Rule, int]] = []
    started = time.monotonic()
    for rule in rules:
        if time.monotonic() - started > CHECK_BUDGET_SECONDS or any(r.block for r, _ in hits):
            break  # the hook has 10 s; unchecked rules fail open
        indexes = candidate_lines(lines, added, rule.slug)
        found = run_check(root / CHECKS_DIR / (rule.breaks_check or ""), lines, indexes) if indexes else None
        if found:
            hits.append((rule, min(found) + 1))
    return hits


def _reminder(rule: Rule) -> str:
    text = "nsit rule (%s): %s" % (rule.rel, rule.text)
    if rule.why:
        text += "\nWhy: %s" % rule.why
    until = rule.until
    if until and until.get("when"):
        text += "\nThis rule holds until: %s. If that may have happened, ask the person." % until["when"]
    return text


def _held_reason(texts: List[str]) -> str:
    """The deny that holds a command once, for a rule in .claude/learned/. Claude Code never loads that
    folder, and context added to a tool call arrives with the command already running, too late for
    "run the linter before committing". The rule is marked shown, so the same command then runs."""
    return ("nsit: before this command, a project rule applies (shown once per session).\n%s\n"
            "Do what it asks first. If that is done, or the person asked for it this way, "
            "run the command again." % "\n\n".join(texts))


def _command_reminders(payload: dict, root: Path) -> List[Rule]:
    """Rules scoped to this Bash command that this session has not been reminded of yet."""
    tool_input = payload.get("tool_input")
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    if payload.get("tool_name") != "Bash" or not isinstance(command, str) or not command.strip():
        return []
    try:
        shown = SessionState.load(data_dir(), payload.get("session_id")).shown
    except Exception as exc:  # no state: remind anyway
        log_error(exc, "reminder state")
        shown = set()
    return [r for r in load_rules(root)[0]
            if r.commands and r.slug not in shown and command_matches(r.commands, command)
            and not _over(r, root)]


def _marked_shown(payload: dict, rules: List[Rule]) -> bool:
    """Mark the rules shown for this session; False when session state can't be written."""
    try:
        _mark_shown(payload, rules)
        return True
    except Exception as exc:
        log_error(exc, "reminder shown")
        return False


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
    """A deny reason when this edit or shell write would put a secret into CLAUDE.md or a rule file."""
    tool_name = payload.get("tool_name") or ""
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        return None
    if tool_name == "Bash":
        command = tool_input.get("command")
        if not isinstance(command, str):
            return None
        cwd = payload.get("cwd")
        cwd_path = Path(cwd) if isinstance(cwd, str) and cwd else None
        if not any(is_instruction_file(rel) for rel in bash_written_paths(command, root, cwd_path)):
            return None
        label = find_secret(command, root)
        if label is None and any(names_env_file(segment) for segment in command_segments(command)):
            label = "the contents of an .env file"
        return secret_reason(label) if label else None
    rel = edited_path(tool_name, tool_input, root)
    if rel is None or not is_instruction_file(rel):
        return None
    for text in _written_texts(tool_name, tool_input):
        label = find_secret(text, root)
        if label:
            return secret_reason(label)
    return None


def _rule_checks(payload: dict, root: Path) -> Optional[dict]:
    """What the project's rules say about this tool call: a deny, reminders, or nothing."""
    contexts: List[str] = []
    deny_reason = _secret_in_instruction_file(payload, root)
    if not deny_reason:
        blocking = [r for r in _broken_rules(payload, root) if r.block]
        if blocking:
            deny_reason = _blocked_reason(blocking[0])
            # a working block is a use
            _bookkeep(lambda: record_hit(ProjectState.load(data_dir(), root), [blocking[0].slug]), "block hit")
    if not deny_reason:
        try:
            hits = _check_hits(payload, root)
            blocked = [(r, n) for r, n in hits if r.block]
            if blocked:
                deny_reason = _with_line(_blocked_reason(blocked[0][0]), blocked[0][1])
                _bookkeep(lambda: record_hit(ProjectState.load(data_dir(), root), [blocked[0][0].slug]),
                          "check block hit")
            elif hits and isinstance(payload.get("tool_use_id"), str):
                state = SessionState.load(data_dir(), payload.get("session_id"))
                state.checks[payload["tool_use_id"]] = [[r.slug, n] for r, n in hits]
                state.save()
        except Exception as exc:  # a broken check must not lose the other results
            log_error(exc, "PreToolUse check")
    if not deny_reason:
        reminders = _command_reminders(payload, root)
        if reminders:
            texts = [_reminder(r) for r in reminders]
            # hold only when the hold can be remembered: one that can't be marked shown would repeat forever
            if _marked_shown(payload, reminders) and any(r.rel.startswith(".claude/learned/") for r in reminders):
                deny_reason = _held_reason(texts)
            else:
                contexts += texts
            _bookkeep(lambda: record_hit(ProjectState.load(data_dir(), root), [r.slug for r in reminders]),
                      "reminder hit")
    return _output("PreToolUse", contexts, deny_reason)


OWN_SCRIPT = Path(__file__).resolve().parent.parent / "nsit.py"


def _pre_tool_use(payload: dict, root: Path) -> Optional[dict]:
    gatestate.count_call(payload)
    call = _own_call(payload)
    try:
        secret = gatestate.keep_secret(call, root)
    except Exception as exc:  # no block, and no approval either
        log_error(exc, "keep secret")
        return _rule_checks(payload, root)
    if secret:
        return deny(secret)
    result = _rule_checks(payload, root)
    if call is None or (result and "permissionDecision" in result["hookSpecificOutput"]):
        return result  # a deny from the rules stands
    if not gatestate.approves(payload, root, call):
        note = _other_root_note(payload, root, call)
        if not note:
            return result
        reminders = result["hookSpecificOutput"]["additionalContext"] if result else None
        return context("PreToolUse", reminders + "\n\n" + note if reminders else note)
    reminders = result["hookSpecificOutput"].get("additionalContext") if result else None
    if call.verb in gatestate.READ_ONLY_VERBS:
        return allow("nsit: its own read-only command", reminders)
    return allow("nsit: the person said yes to this", reminders)


def _other_root_note(payload: dict, root: Path, call: Call) -> Optional[str]:
    """A keep or drop that would write under another root than this session's: the rule would go unseen."""
    if call.verb not in ("keep", "drop"):
        return None
    try:
        cwd = payload.get("cwd")
        other = cli_root_from(Path(cwd), None) if isinstance(cwd, str) and os.path.isabs(cwd) else None
    except Exception as exc:
        log_error(exc, "other root")
        return None
    if other is None or other == root:
        return None
    return ("nsit: this command would write under %s, not the folder this session started in (%s), so the hooks "
            "here will not act on the rule. Tell the person. A .claude/ folder in the session's folder makes "
            "the two agree." % (other, root))


def _bash_command(payload: dict) -> Optional[str]:
    tool_input = payload.get("tool_input")
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    if payload.get("tool_name") != "Bash" or not isinstance(command, str) or not command.strip():
        return None
    return command


def _own_call(payload: dict) -> Optional[Call]:
    """The nsit.py call this Bash command is, or None; an error counts as None."""
    command = _bash_command(payload)
    if command is None:
        return None
    try:
        return own_call(command, OWN_SCRIPT)
    except Exception as exc:
        log_error(exc, "own call")
        return None


STOP_AFTER_TOOL_CALLS = 3
STOP_REASON = ("nsit: the person's message at the start of this turn may have stated a decision, correction or reason. "
               "If it is worth keeping, propose it now in one line (remember skill). If not, end without mentioning this.")


def _stop(payload: dict, root: Path) -> Optional[dict]:
    """Backstop: a long turn whose message hit the decision words, and no proposal in the reply, is asked
    about once. The nudge ends with every Stop, so the Stop after this block (active or not) is silent."""
    was_nudged, proposed = gatestate.note_reply(payload, root)
    if (was_nudged and not proposed and payload.get("stop_hook_active") is not True
            and gatestate.tool_calls(payload.get("session_id")) >= STOP_AFTER_TOOL_CALLS
            and not unattended()):  # in `claude -p` the last message is the run's output
        return block_stop(STOP_REASON)
    return None


def _post_tool_use_failure(payload: dict, root: Path) -> Optional[dict]:
    command = _bash_command(payload)
    if command is None or _own_call(payload) is not None:  # a refused keep is not a command to learn
        return None
    safe = scrub(command, root)
    fp = fingerprint(safe)
    key = text_key(fp)
    state = SessionState.load(data_dir(), payload.get("session_id"))
    entry = next((f for f in state.failures if f.get("key") == key and not f.get("resolved")), None)
    if entry is None:
        # hashes only: no word of the command and none of its error output is kept
        state.failures.append({"key": key, "task": text_key(task_word(fp)), "count": 1, "resolved": False})
    else:
        entry["count"] = entry.get("count", 1) + 1
    cross = _cross_session_note(payload, root, fp, state)
    state.save()
    if cross:
        return _output("PostToolUseFailure", [cross], None)
    if entry is not None and entry["count"] == 2 and "fail:" + key not in state.shown:
        return _output("PostToolUseFailure", [
            "nsit: `%s` keeps failing. Find out how this project does it, "
            "then propose a rule (remember skill)." % safe[:200]], None)
    return None


CROSS_SESSION_FAILURES = 3


def _cross_session_note(payload: dict, root: Path, fp: str, state: SessionState) -> Optional[str]:
    """Count this failure once per session in the project state; a note once a command has failed
    in 3 sessions and no rule covers it. Marks the note shown in `state` (the caller saves it)."""
    if not fp:
        return None
    session = safe_session_id(payload.get("session_id"))
    project = ProjectState.load(data_dir(), root)
    counter = "fail:" + text_key(fp)  # the fingerprint's hash: the counter outlives the session
    entry = project.counts.get(counter)
    changed = False
    if not isinstance(entry, dict) or not isinstance(entry.get("n"), int) or isinstance(entry.get("n"), bool):
        entry = {"n": 0, "last": ""}
        project.counts[counter] = entry
        changed = True
    if entry.get("last") != session:
        entry["n"] += 1
        entry["last"] = session
        changed = True
    if changed:
        project.save()
    if entry["n"] < CROSS_SESSION_FAILURES or counter in state.shown:
        return None
    if any(command_matches(rule.commands, fp) for rule in load_rules(root)[0] if rule.commands):
        return None
    state.shown.add(counter)
    return ("nsit: `%s` has failed in %d sessions. Find out how the project does it, "
            "then propose a rule (remember skill)." % (fp, entry["n"]))


def _forget_failures(root: Path, fp: str) -> None:
    """The command works again: its sessions with failures stop counting towards the note."""
    project = ProjectState.load(data_dir(), root)
    if project.counts.pop("fail:" + text_key(fp), None) is not None:
        project.save()


def _fix_note(payload: dict, root: Path) -> Optional[str]:
    """When this command works after a related one failed, mark that failure resolved and say so."""
    command = _bash_command(payload)
    if command is None or _own_call(payload) is not None:
        return None
    safe = scrub(command, root)
    fp = fingerprint(safe)
    task = task_word(fp)
    key = text_key(fp)
    state = SessionState.load(data_dir(), payload.get("session_id"))
    changed = False
    for failure in state.failures:
        if failure.get("resolved"):
            continue
        if failure.get("key") == key:
            failure["resolved"] = True  # the same command passed on retry: nothing to learn
            changed = True
            _forget_failures(root, fp)
            continue
        # the same job done another way (`npm test` -> `bun run test`), not just the same program
        if not task or failure.get("task") != text_key(task):
            continue
        failure["resolved"] = True
        state.save()
        # the failed command's words were never kept; Claude has them in this session's context
        return ("nsit: an earlier `%s` command failed and `%s` worked. If that's how this project works, "
                "propose a rule (remember skill)." % (task, safe[:200]))
    if changed:
        state.save()
    return None


DECISION_WORDS = re.compile(
    r"\b(?:don['\u2019]t|dont|do not|never|always|instead|stop|wrong|we use|from now on|until"
    r"|because|remember|not anymore)\b|\bleave\b.{0,40}\balone\b",
    re.IGNORECASE)

NUDGE = ("nsit: this message may state a decision, correction or reason. "
         "If it does, follow the remember skill.")


MIN_REPLY_WORDS = 2
MAX_REPLY_WORDS = 6
APPROVALS_FOR_NUDGE = 2


def short_reply_key(prompt: str) -> Optional[str]:
    """A hash of a short reply, ignoring case and punctuation; None when it is not short or is a question.

    Claude, not code, judges whether the repeated replies were approvals."""
    if prompt.rstrip().endswith("?"):
        return None
    words = re.sub(r"[^\w\s]", "", prompt.lower()).split()
    if not MIN_REPLY_WORDS <= len(words) <= MAX_REPLY_WORDS:
        return None
    return hashlib.sha256(" ".join(words).encode("utf-8")).hexdigest()[:16]


def _repeated_approval(prompt: str, session_id: object) -> Optional[str]:
    """Count identical short replies in the session; a nudge the second time, once per reply."""
    key = short_reply_key(prompt)
    if key is None:
        return None
    state = SessionState.load(data_dir(), session_id)
    state.approvals[key] = state.approvals.get(key, 0) + 1
    note = None
    if state.approvals[key] >= APPROVALS_FOR_NUDGE and "reply:" + key not in state.shown:
        state.shown.add("reply:" + key)
        note = ('nsit: the person sent the same short reply twice this session ("%s"). If both times it '
                'approved the same kind of action, propose keeping that as a rule (remember skill).'
                % prompt.strip())
    state.save()
    return note


def _user_prompt_submit(payload: dict, root: Path) -> Optional[dict]:
    prompt = payload.get("prompt")
    nudged = isinstance(prompt, str) and DECISION_WORDS.search(prompt) is not None
    gatestate.note_prompt(payload, prompt, nudged)  # any message, a missing one too, ends an approval
    if not isinstance(prompt, str):
        return None
    contexts: List[str] = []
    if nudged:
        contexts.append(NUDGE)
    approval = _repeated_approval(prompt, payload.get("session_id"))
    if approval:
        contexts.append(approval)
    return _output("UserPromptSubmit", contexts, None)


def _post_tool_use(payload: dict, root: Path) -> Optional[dict]:
    contexts: List[str] = []
    fix = _fix_note(payload, root)
    if fix:
        contexts.append(fix)
    broken = [r for r in _broken_rules(payload, root) if not r.block]
    contexts += [_break_note(r) for r in broken]
    slugs = [r.slug for r in broken]
    use_id = payload.get("tool_use_id")
    try:
        state = SessionState.load(data_dir(), payload.get("session_id"))
        if isinstance(use_id, str) and use_id in state.checks:
            pending = state.checks.pop(use_id)
            state.save()
            rules = {r.slug: r for r in load_rules(root)[0]}
            for slug, line in pending:
                rule = rules.get(slug)
                if rule is not None and not rule.block:
                    contexts.append(_with_line(_break_note(rule), line))
                    slugs.append(slug)
    except Exception as exc:  # a state failure must not lose the other results
        log_error(exc, "PostToolUse check")
    if slugs:
        record_hit(ProjectState.load(data_dir(), root), slugs)
    return _output("PostToolUse", contexts, None)


def _instructions_loaded(payload: dict, root: Path) -> Optional[dict]:
    """Record that a rule file was loaded; says nothing."""
    file_path = payload.get("file_path")
    rel = rel_to_root(file_path, root) if isinstance(file_path, str) and file_path else None
    if rel and rel.startswith(".claude/rules/") and rel.endswith(".md"):
        record_hit(ProjectState.load(data_dir(), root), [Path(rel).stem])
    return None


# Later tasks add their parts to the two handlers above or replace the other entries.
HANDLERS: Dict[str, Handler] = {
    "SessionStart": _session_start,
    "UserPromptSubmit": _user_prompt_submit,
    "PreToolUse": _pre_tool_use,
    "PostToolUse": _post_tool_use,
    "PostToolUseFailure": _post_tool_use_failure,
    "InstructionsLoaded": _instructions_loaded,
    "Stop": _stop,
}
