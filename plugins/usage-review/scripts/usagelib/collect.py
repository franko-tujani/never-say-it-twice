"""Reads one Claude folder and counts its hooks and skills into a Report."""
from __future__ import annotations

import json
import os
import re
import warnings
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Pattern

from usagelib import transcript as tr
from usagelib.transcript import Record, program, read_transcript
from usagelib.usagelog import LogRecord, read_log


class ReadError(Exception):
    """A file that is there but can't be used; the message names it."""


@dataclass
class Report:
    since: datetime                                  # aware, local
    hooks: List[dict] = field(default_factory=list)   # most blocks first, then most runs, then key
    skills: List[dict] = field(default_factory=list)  # most uses first, then name
    events: List[dict] = field(default_factory=list)  # by time
    unread: dict = field(default_factory=lambda: {"records": 0, "files": 0})
    paths: Dict[str, str] = field(default_factory=dict)  # session -> its transcript; not in the JSON


# A record without a time sorts first and prints as year 1.
NO_TIME = datetime.min.replace(tzinfo=timezone.utc)

# The program of a hook record without a command.
NO_COMMAND = "(no command)"

RUN_KINDS = (tr.HOOK_RAN, tr.HOOK_ERROR, tr.HOOK_CANCELLED, tr.STOP_SUMMARY)

# A settings hook on one of these events gets its runs from other records than its own: tool calls,
# prompts, Stop summaries or sessions.
RUNS_COUNTED = ("PreToolUse", "PostToolUse", "UserPromptSubmit", "Stop", "SessionStart")


@dataclass
class _Hook:
    """A row being counted: a settings hook, a plugin hook seen in the transcripts, a usage-log check
    or an unattributed bucket."""
    key: str = ""
    event: str = ""
    matcher: str = ""
    program: str = ""
    plugin: bool = False
    runs: int = 0
    blocks: int = 0
    errors: int = 0
    cancelled: int = 0
    overrides: int = 0
    rules: Dict[str, int] = field(default_factory=dict)   # blocks per rule
    durs: List[int] = field(default_factory=list)
    sessions: List[str] = field(default_factory=list)     # with a block or override, first seen first

    def row(self) -> dict:
        out: dict = {"key": self.key, "runs": self.runs, "blocks": self.blocks, "errors": self.errors,
                     "cancelled": self.cancelled, "overrides": self.overrides}
        if self.rules:
            out["rules"] = {rule: self.rules[rule] for rule in sorted(self.rules)}
        if self.durs:
            durs = sorted(self.durs)
            n = len(durs)
            out["medianMs"] = durs[n // 2] if n % 2 else (durs[n // 2 - 1] + durs[n // 2]) // 2
            out["slowestMs"] = durs[-1]
        out["sessions"] = self.sessions
        return out


@dataclass
class _Event:
    kind: str   # "block", "override", "error" or "cancelled"
    hook: _Hook
    rule: str
    session: str
    path: str   # the transcript, or the usage log
    line: int
    time: Optional[datetime]
    reason: str = ""

    def when(self) -> datetime:
        return self.time or NO_TIME

    def row(self) -> dict:
        out: dict = {"kind": self.kind, "hook": self.hook.key}
        if self.rule:
            out["rule"] = self.rule
        if self.session:
            out["session"] = self.session
        out.update(path=self.path, line=self.line, time=_rfc3339(self.when()))
        if self.reason:
            out["reason"] = self.reason
        return out


def _rfc3339(t: datetime) -> str:
    """UTC with Z, the fraction only when there is one."""
    t = t.astimezone(timezone.utc)
    frac = (".%06d" % t.microsecond).rstrip("0") if t.microsecond else ""
    return "%04d-%02d-%02dT%02d:%02d:%02d%sZ" % (t.year, t.month, t.day, t.hour, t.minute, t.second, frac)


def collect(claude_dir: Path, since: datetime) -> Report:
    """Count every hook and skill in the window from since."""
    c = _Collector(Path(claude_dir), since)
    c.read_owners()
    c.read_settings()
    recs = c.read_transcripts()
    c.count_transcripts(recs)
    c.read_logs()

    rep = Report(since=since, unread=c.unread)
    events = sorted(c.events, key=_Event.when)
    for e in events:
        if e.kind in ("block", "override") and e.session and e.session not in e.hook.sessions:
            e.hook.sessions.append(e.session)
    rep.events = [e.row() for e in events]
    rep.hooks = [h.row() for h in sorted(c.by_key.values(), key=lambda h: (-h.blocks, -h.runs, h.key))]
    rep.skills = _skills(recs)
    for rec in recs:
        # A session's own file is <session>.jsonl; a subagent's file only stands in.
        p = rep.paths.get(rec.session)
        if p is None or os.path.basename(p) != rec.session + ".jsonl":
            rep.paths[rec.session] = rec.path
    return rep


class _Collector:
    def __init__(self, claude_dir: Path, since: datetime) -> None:
        self.dir = claude_dir
        self.since = since
        self.settings: List[_Hook] = []
        self.plugins: List[_Hook] = []
        self.by_key: Dict[str, _Hook] = {}   # in the order the rows were made
        self.owners: Dict[str, str] = {}     # a rule -> text its hook's program contains
        self.events: List[_Event] = []
        self.unread = {"records": 0, "files": 0}

    def add(self, key: str, hook: _Hook) -> _Hook:
        """The row for key, made from hook when there is none."""
        old = self.by_key.get(key)
        if old is not None:
            return old
        hook.key = key
        self.by_key[key] = hook
        return hook

    def unread_in(self, bad: int) -> None:
        if bad > 0:
            self.unread["records"] += bad
            self.unread["files"] += 1

    def read_owners(self) -> None:
        """usage/owners.json: for a rule not named after its hook, the text to look for instead."""
        path = self.dir / "usage" / "owners.json"
        try:
            data = path.read_bytes()
        except FileNotFoundError:
            return
        try:
            owners = json.loads(data.decode("utf-8", "replace"))
        except (ValueError, RecursionError) as e:
            raise ReadError("%s: %s" % (path, e))
        if not isinstance(owners, dict) or not all(isinstance(v, str) for v in owners.values()):
            raise ReadError("%s: want an object of rule to text, as in {\"my-rule\": \"my-hook\"}" % path)
        self.owners = owners

    def read_settings(self) -> None:
        """The user's hooks: one row per event, matcher and program."""
        path = self.dir / "settings.json"
        try:
            data = path.read_bytes()
        except FileNotFoundError:
            return
        try:
            settings = json.loads(data.decode("utf-8", "replace"))
        except (ValueError, RecursionError) as e:
            raise ReadError("%s: %s" % (path, e))

        def want(value: object, kind: type, what: str) -> object:
            if value is None:
                return kind()
            if not isinstance(value, kind):
                raise ReadError("%s: %s is not %s" % (path, what, {dict: "an object", list: "a list",
                                                                  str: "text"}[kind]))
            return value

        hooks = want(want(settings, dict, "the file").get("hooks"), dict, "hooks")
        for event in sorted(hooks):
            for group in want(hooks[event], list, "hooks.%s" % event):
                group = want(group, dict, "an entry of hooks.%s" % event)
                matcher = want(group.get("matcher"), str, "a matcher of hooks.%s" % event)
                for cmd in want(group.get("hooks"), list, "the hooks of hooks.%s" % event):
                    cmd = want(cmd, dict, "a hook of hooks.%s" % event)
                    prog = program(want(cmd.get("command"), str, "a command of hooks.%s" % event))
                    if not prog:
                        continue
                    name = event if matcher in ("", "*") else event + ":" + matcher
                    h = self.add(name + " " + prog, _Hook(event=event, matcher=matcher, program=prog))
                    if not any(h is s for s in self.settings):
                        self.settings.append(h)

    def read_transcripts(self) -> List[Record]:
        """Every .jsonl file under projects/ modified in the window, its records sorted by time.

        A file or folder that vanishes during the walk is skipped; one that cannot be read counts as
        one unread record, and the walk goes on. Only an error on projects/ itself stops it.
        """
        recs: List[Record] = []
        self._walk(str(self.dir / "projects"), recs, root=True)
        recs.sort(key=lambda r: r.time or NO_TIME)
        return recs

    def _walk(self, folder: str, recs: List[Record], root: bool = False) -> None:
        try:
            with os.scandir(folder) as it:
                entries = sorted(it, key=lambda e: e.name)
        except FileNotFoundError:
            return
        except OSError:
            if root:
                raise
            self.unread_in(1)
            return
        for entry in entries:
            # A link is never followed into a folder; a link named *.jsonl is opened as a file.
            if entry.is_dir(follow_symlinks=False):
                self._walk(entry.path, recs)
            elif entry.name.endswith(".jsonl"):
                self._read(entry, recs)

    def _read(self, entry: "os.DirEntry[str]", recs: List[Record]) -> None:
        bad = 0
        try:
            if entry.stat(follow_symlinks=False).st_mtime < self.since.timestamp():
                return
            got, bad = read_transcript(Path(entry.path), self.since)
            recs.extend(got)
        except FileNotFoundError:
            pass
        except OSError:
            bad = 1
        self.unread_in(bad)

    def find(self, event: str, prog: str, tool: str) -> Optional[_Hook]:
        """The settings hook, then the plugin hook, with this event, program and a matcher matching tool."""
        for h in self.settings + self.plugins:
            if h.event == event and h.program == prog and matches(h.matcher, tool):
                return h
        return None

    def owner(self, r: Record) -> _Hook:
        """The hook a hook record names, making a plugin hook when no settings hook matches. A plugin
        hook's matcher is unknown (a record's tool is the tool called), so it is keyed by its event and
        covers every tool."""
        prog = program(r.command) or NO_COMMAND
        h = self.find(r.event, prog, r.tool)
        if h is None:
            h = self.add(r.event + " " + prog, _Hook(event=r.event, program=prog, plugin=True))
            self.plugins.append(h)
        return h

    def blocked(self, r: Record) -> _Hook:
        """The hook a refusal or Stop block goes to: the one its command names; else the one hook whose
        program contains the rule's name, or the text owners.json gives for the rule; else the only
        hook it could be; else an unattributed row."""
        if r.command:
            return self.owner(r)
        cands = [h for h in self.settings + self.plugins if h.event == r.event and matches(h.matcher, r.tool)]
        needle = self.owners.get(r.rule, r.rule)
        owned = [h for h in cands if needle and needle in h.program]
        if len(owned) == 1:
            return owned[0]
        if len(cands) == 1:
            return cands[0]
        name = r.event + ":" + r.tool if r.tool else r.event
        return self.add(name + " unattributed", _Hook(event=r.event, matcher=r.tool))

    def event(self, kind: str, h: _Hook, r: Record) -> None:
        self.events.append(_Event(kind, h, r.rule, r.session, r.path, r.line, r.time))

    def count_transcripts(self, recs: List[Record]) -> None:
        # Plugin hooks first, so a block without a command can find them.
        for r in recs:
            if r.kind in RUN_KINDS:
                self.owner(r)
        sessions = set()
        for r in recs:
            sessions.add(r.session)
            if r.kind == tr.TOOL_CALL:
                for h in self.settings:
                    if h.event in ("PreToolUse", "PostToolUse") and matches(h.matcher, r.tool):
                        h.runs += 1
            elif r.kind == tr.PROMPT:
                for h in self.settings:
                    if h.event == "UserPromptSubmit":
                        h.runs += 1
            elif r.kind in RUN_KINDS:
                h = self.owner(r)
                if r.kind == tr.HOOK_ERROR:
                    h.errors += 1
                    self.event("error", h, r)
                if r.kind == tr.HOOK_CANCELLED:
                    h.cancelled += 1
                    self.event("cancelled", h, r)
                # A Stop hook's run is in the Stop summary; its hook_success and error records, when it
                # writes them, repeat that run.
                stop, summary = h.event == "Stop", r.kind == tr.STOP_SUMMARY
                if (stop and summary) or (not stop and (h.plugin or h.event not in RUNS_COUNTED)):
                    h.runs += 1
                if r.duration_ms is not None and stop == summary:
                    h.durs.append(r.duration_ms)
            elif r.kind in (tr.REFUSAL, tr.STOP_BLOCK):
                h = self.blocked(r)
                h.blocks += 1
                if r.rule:
                    h.rules[r.rule] = h.rules.get(r.rule, 0) + 1
                self.event("block", h, r)
        for h in self.settings:
            if h.event == "SessionStart":
                h.runs += len(sessions)

    def read_logs(self) -> None:
        """Every usage/*.jsonl, in name order: a row per hook and check. A log that can't be opened
        counts as one unread record."""
        try:
            with os.scandir(str(self.dir / "usage")) as it:
                names = sorted(e.name for e in it if e.name.endswith(".jsonl") and not e.is_dir())
        except FileNotFoundError:
            return
        for name in names:
            path = self.dir / "usage" / name
            try:
                recs, bad = read_log(path, self.since)
            except FileNotFoundError:
                continue
            except OSError:
                recs, bad = [], 1
            self.unread_in(bad)
            for rec in recs:
                self.count_log(rec, str(path))

    def count_log(self, rec: LogRecord, path: str) -> None:
        """Every record is a run of each of its checks; refused is a block, off an override."""
        for check in sorted(rec.checks):
            h = self.add(rec.hook + " " + check, _Hook())
            h.runs += 1
            if rec.duration_ms is not None:
                h.durs.append(rec.duration_ms)
            outcome = rec.checks[check]
            if outcome == "refused":
                h.blocks += 1
                self.events.append(_Event("block", h, "", rec.session, path, rec.line, rec.time))
            elif outcome == "off":
                h.overrides += 1
                self.events.append(_Event("override", h, "", rec.session, path, rec.line, rec.time, rec.reason))


def _skills(recs: List[Record]) -> List[dict]:
    """Claude's Skill calls and the user's commands that the session's skill listing names. A session
    without a listing in the window takes every listing's names: built-in commands are in none."""
    listed: Dict[str, set] = {}
    every = set()
    for r in recs:
        if r.kind == tr.SKILL_LISTING:
            listed.setdefault(r.session, set()).update(r.names)
            every.update(r.names)
    rows: Dict[str, dict] = {}
    for r in recs:
        by_claude = r.kind == tr.SKILL_BY_CLAUDE
        by_user = r.kind == tr.COMMAND_BY_USER and r.name in listed.get(r.session, every)
        if not r.name or not (by_claude or by_user):
            continue
        row = rows.setdefault(r.name, {"name": r.name, "byClaude": 0, "byUser": 0, "sessions": []})
        row["byClaude" if by_claude else "byUser"] += 1
        if r.session not in row["sessions"]:
            row["sessions"].append(r.session)
    return sorted(rows.values(), key=lambda s: (-(s["byClaude"] + s["byUser"]), s["name"]))


_MATCHERS: Dict[str, Optional[Pattern[str]]] = {}


def matches(matcher: str, tool: str) -> bool:
    """Whether a hook matcher covers a tool (or a SessionStart source): an empty or "*" matcher covers
    all; otherwise the matcher is a whole-string regular expression or, when it does not compile, literal
    text."""
    if matcher in ("", "*"):
        return True
    if matcher not in _MATCHERS:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                _MATCHERS[matcher] = re.compile("(?:" + matcher + ")")
        except (re.error, RecursionError, OverflowError):
            _MATCHERS[matcher] = None
    pattern = _MATCHERS[matcher]
    if pattern is None:
        return matcher == tool
    return pattern.fullmatch(tool) is not None
