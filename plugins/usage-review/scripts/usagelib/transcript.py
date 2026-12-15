"""Reads one Claude Code transcript into the records the report counts: hook runs, refusals, skill uses.

No text of a prompt, a reply or a command's output is kept: a record holds names, a hook's command and
where it was read.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, List, Optional, Tuple

# What a Record was read from.
TOOL_CALL = "tool_call"              # assistant tool_use: tool
HOOK_RAN = "hook_ran"                # attachment hook_success: event, tool, command, duration_ms
HOOK_ERROR = "hook_error"            # attachment hook_non_blocking_error: same
HOOK_CANCELLED = "hook_cancelled"    # attachment hook_cancelled: same
REFUSAL = "refusal"                  # user tool_result, is_error, "<Event>:<Tool> hook error: [<cmd>]: <rule>: ..."
STOP_BLOCK = "stop_block"            # attachment hook_blocking_error: event, tool, command, rule
STOP_SUMMARY = "stop_summary"        # system stop_hook_summary, one per hookInfos entry: command, duration_ms
SKILL_BY_CLAUDE = "skill_by_claude"  # tool_use named Skill: name
COMMAND_BY_USER = "command_by_user"  # user string content "<command-name>/x</command-name>": name "x"
SKILL_LISTING = "skill_listing"      # attachment skill_listing: names
PROMPT = "prompt"                    # any other string the user typed
# A "<bash-input>" line, a shell command the user typed, gives no record.


@dataclass
class Record:
    """One counted thing in a transcript."""
    kind: str
    session: str = ""
    path: str = ""
    line: int = 0                      # from 1
    time: Optional[datetime] = None    # aware, UTC; None when the line has no readable timestamp
    event: str = ""
    tool: str = ""
    command: str = ""
    rule: str = ""                     # a refusal's first word before ":", "" when none
    name: str = ""
    names: List[str] = field(default_factory=list)
    duration_ms: Optional[int] = None


class _Unread(Exception):
    """A field that is there but not of the type this reader knows."""


# Start user string content that Claude Code writes, not the user: UserPromptSubmit does not run for them.
NOT_PROMPTS = ("<task-notification>", "<bash-stdout>", "<bash-stderr>", "<local-command-")
BASH_INPUT = "<bash-input>"

# In every refusal's line: lines without it skip the refusal parse.
HOOK_ERROR_TEXT = b"hook error: "

REFUSAL_RE = re.compile(r"^(\w+):(\S*) hook error: (?:\[(.*?)\]: )?(?:([\w-]+): )?", re.ASCII)
COMMAND_RE = re.compile(r"<command-name>/?([^<]*)</command-name>")
RULE_RE = re.compile(r"^([\w-]+):", re.ASCII)
TIME_RE = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})(?:\.([0-9]+))?"
                     r"(?:(Z)|([+-])([0-9]{2}):([0-9]{2}))")

_MISSING = object()


def parse_time(text: str) -> Optional[datetime]:
    """RFC 3339 with `Z` or an offset and any number of fraction digits, in UTC; None for anything else."""
    m = TIME_RE.fullmatch(text)
    if m is None:
        return None
    year, month, day, hour, minute, second = (int(g) for g in m.groups()[:6])
    micro = int((m.group(7) or "")[:6].ljust(6, "0"))
    offset = timedelta(0)
    if m.group(8) is None:
        offset = timedelta(hours=int(m.group(10)), minutes=int(m.group(11)))
        if m.group(9) == "-":
            offset = -offset
    try:
        return datetime(year, month, day, hour, minute, second, micro, tzinfo=timezone.utc) - offset
    except (ValueError, OverflowError):
        return None


def read_transcript(path: Path, since: datetime) -> Tuple[List[Record], int]:
    """The file's records at or after since, and the count of lines it could not read.

    Unread are lines that are not JSON, attachments whose type starts with "hook_" but is none of the
    known ones, Skill calls without input.skill, and marked hook refusals whose text does not parse.
    A record without a readable timestamp is kept. OSError when the file can't be opened.
    """
    recs: List[Record] = []
    bad = 0
    with open(path, "rb") as f:
        try:
            for n, raw in enumerate(f, 1):
                if not raw.strip():
                    continue
                try:
                    data = json.loads(raw.decode("utf-8", "replace"), parse_constant=_no_constant)
                    line = _Line(data)
                except (ValueError, RecursionError, _Unread):
                    bad += 1
                    continue
                got, b = line.records(raw)
                bad += b
                ts = parse_time(line.timestamp)
                if ts is not None and ts < since:
                    continue
                for rec in got:
                    rec.session, rec.path, rec.line, rec.time = line.session, str(path), n, ts
                    recs.append(rec)
        except OSError:
            bad += 1  # the file stopped being readable: what was read stays
    return recs, bad


def _no_constant(name: str) -> Any:
    raise ValueError("%s is not JSON" % name)


def _str(d: dict, key: str) -> str:
    v = d.get(key)
    if v is None:
        return ""
    if not isinstance(v, str):
        raise _Unread(key)
    return v


def _bool(d: dict, key: str) -> bool:
    v = d.get(key)
    if v is None:
        return False
    if not isinstance(v, bool):
        raise _Unread(key)
    return v


def _obj(d: dict, key: str) -> dict:
    v = d.get(key)
    if v is None:
        return {}
    if not isinstance(v, dict):
        raise _Unread(key)
    return v


def _int(d: dict, key: str) -> Optional[int]:
    v = d.get(key)
    if v is None:
        return None
    if isinstance(v, bool) or not isinstance(v, int):
        raise _Unread(key)
    return v


def _list(d: dict, key: str) -> list:
    v = d.get(key)
    if v is None:
        return []
    if not isinstance(v, list):
        raise _Unread(key)
    return v


class _Line:
    """One transcript line's fields, each of the type this reader knows or the line is unread."""

    def __init__(self, data: Any) -> None:
        if data is None:
            data = {}
        if not isinstance(data, dict):
            raise _Unread("line")
        self.type = _str(data, "type")
        self.subtype = _str(data, "subtype")
        self.session = _str(data, "sessionId")
        self.timestamp = _str(data, "timestamp")
        self.is_meta = _bool(data, "isMeta")
        self.sidechain = _bool(data, "isSidechain")
        self.content = _obj(data, "message").get("content", _MISSING)
        self.source = _str(_obj(data, "permissionDecision"), "source")
        a = _obj(data, "attachment")
        self.a_type = _str(a, "type")
        self.hook_name = _str(a, "hookName")
        self.hook_event = _str(a, "hookEvent")
        self.a_command = _str(a, "command")
        self.a_duration = _int(a, "durationMs")
        self.names = []
        for name in _list(a, "names"):
            if name is not None and not isinstance(name, str):
                raise _Unread("names")
            self.names.append(name or "")
        blocking = _obj(a, "blockingError")
        self.blocking_text = _str(blocking, "blockingError")
        self.blocking_command = _str(blocking, "command")
        self.hook_infos: List[Tuple[str, Optional[int]]] = []
        for info in _list(data, "hookInfos"):
            if info is None:
                info = {}
            if not isinstance(info, dict):
                raise _Unread("hookInfos")
            self.hook_infos.append((_str(info, "command"), _int(info, "durationMs")))

    def records(self, raw: bytes) -> Tuple[List[Record], int]:
        if self.type == "assistant":
            return self._assistant()
        if self.type == "user":
            return self._user(raw)
        if self.type == "attachment":
            return self._attachment()
        if self.type == "system" and self.subtype == "stop_hook_summary":
            return [Record(STOP_SUMMARY, event="Stop", command=c, duration_ms=d) for c, d in self.hook_infos], 0
        return [], 0

    def _assistant(self) -> Tuple[List[Record], int]:
        out: List[Record] = []
        bad = 0
        blocks, ok = _blocks(self.content)
        if not ok:
            return out, 0 if isinstance(self.content, str) else 1
        for b in blocks:
            if b.type != "tool_use":
                continue
            out.append(Record(TOOL_CALL, tool=b.name))
            if b.name == "Skill":
                skill = b.input.get("skill") if isinstance(b.input, dict) else None
                # A Skill call without input.skill is a format change: unread, not dropped.
                if not isinstance(skill, str) or skill == "":
                    bad += 1
                    continue
                out.append(Record(SKILL_BY_CLAUDE, name=skill))
        return out, bad

    def _user(self, raw: bytes) -> Tuple[List[Record], int]:
        out: List[Record] = []
        bad = 0
        # A hook refusal is marked by permissionDecision; its text alone also reads as one, so a Claude
        # Code that drops the mark still counts it. A marked refusal whose text does not parse is unread.
        hook = self.source == "hook"
        if hook or HOOK_ERROR_TEXT in raw:
            blocks, ok = _blocks(self.content)
            found = False
            for b in blocks:
                if b.type != "tool_result" or not b.is_error:
                    continue
                m = REFUSAL_RE.match(_result_text(b.content))
                if m is None:
                    if hook:
                        found = True
                        bad += 1
                    continue
                found = True
                out.append(Record(REFUSAL, event=m.group(1), tool=m.group(2), command=m.group(3) or "",
                                  rule=m.group(4) or ""))
            if hook and (not ok or not found):
                bad += 1
            if hook or found:
                return out, bad
        s = self.content
        # A subagent's prompt is Claude's, not the user's.
        if not isinstance(s, str) or self.is_meta or self.sidechain or s == "":
            return out, bad
        if s.startswith(BASH_INPUT) or s.startswith(NOT_PROMPTS):
            return out, bad
        m = COMMAND_RE.search(s)
        out.append(Record(COMMAND_BY_USER, name=m.group(1)) if m else Record(PROMPT))
        return out, bad

    def _attachment(self) -> Tuple[List[Record], int]:
        event, _, tool = self.hook_name.partition(":")
        if self.hook_event:
            event = self.hook_event
        ran = {"hook_success": HOOK_RAN, "hook_non_blocking_error": HOOK_ERROR, "hook_cancelled": HOOK_CANCELLED}
        t = self.a_type
        if t in ran:
            return [Record(ran[t], event=event, tool=tool, command=self.a_command, duration_ms=self.a_duration)], 0
        if t == "hook_blocking_error":
            m = RULE_RE.match(self.blocking_text)
            return [Record(STOP_BLOCK, event=event, tool=tool, command=self.blocking_command,
                           rule=m.group(1) if m else "")], 0
        if t == "skill_listing":
            return [Record(SKILL_LISTING, names=list(self.names))], 0
        if t in ("hook_additional_context", "hook_system_message"):
            return [], 0  # what a hook printed, beside its hook_success: not a run
        return [], 1 if t.startswith("hook_") else 0


@dataclass
class _Block:
    type: str = ""
    name: str = ""
    is_error: bool = False
    text: str = ""
    input: Any = None
    content: Any = _MISSING


def _blocks(content: Any) -> Tuple[List[_Block], bool]:
    """A message's content blocks, and whether the content was a list of blocks of the known shape.

    A field of another type is left empty and the list still returned, so one odd block hides no other.
    """
    if content is None:
        return [], True
    if not isinstance(content, list):
        return [], False
    out: List[_Block] = []
    ok = True
    for item in content:
        b = _Block()
        if isinstance(item, dict):
            for attr, key, kind in (("type", "type", str), ("name", "name", str), ("text", "text", str),
                                    ("is_error", "is_error", bool)):
                v = item.get(key)
                if isinstance(v, kind):
                    setattr(b, attr, v)
                elif v is not None:
                    ok = False
            for key in ("id", "tool_use_id"):
                if not isinstance(item.get(key, ""), str) and item.get(key) is not None:
                    ok = False
            b.input = item.get("input")
            b.content = item.get("content", _MISSING)
        elif item is not None:
            ok = False
        out.append(b)
    return out, ok


def _result_text(content: Any) -> str:
    """A tool_result's content: a string, or its text blocks joined."""
    if isinstance(content, str):
        return content
    return "\n".join(b.text for b in _blocks(content)[0] if b.type == "text")


# An unquoted redirection word: ">x", ">>x", "<x", "2>&1", "&>x", or a bare operator whose target is
# the next word (group 1 empty).
REDIRECT_RE = re.compile(r"(?:[0-9]*|&)(?:>>?|<)([^\n]*)")


def program(command: str) -> str:
    """A hook command reduced to its program and arguments: each word unquoted, redirections dropped,
    a word with a "/" cut to its last element."""
    words: List[str] = []
    cur: List[str] = []
    in_word = quoted = skip_target = False
    quote = ""

    def flush() -> None:
        nonlocal in_word, quoted, skip_target
        if in_word:
            w = "".join(cur)
            m = REDIRECT_RE.fullmatch(w)
            if skip_target:
                skip_target = False
            elif m is not None and not quoted:
                skip_target = m.group(1) == ""
            else:
                words.append(w.rsplit("/", 1)[-1])
        del cur[:]
        in_word = quoted = False

    for c in command:
        if quote:
            if c == quote:
                quote = ""
            else:
                cur.append(c)
        elif c in "\"'":
            quote, in_word, quoted = c, True, True
        elif c in " \t\n":
            flush()
        else:
            cur.append(c)
            in_word = True
    flush()
    return " ".join(words)
