"""The PreToolUse hook's steps, in the spec's order: the prefilter, the reading, each post's rule, the texts
that cannot be read, the problems. Ports Go's hook/voice.go (voiceCalls, voiceScope, voiceAnswer)."""
from __future__ import annotations

import os
from typing import TYPE_CHECKING, Dict, List, Mapping, Optional, Tuple

from voicelib import check as checks
from voicelib import config, posts

if TYPE_CHECKING:
    from voicelib.reader import Call

SKIP_FILE = ".terse-skip"


def _command(payload: dict) -> Optional[str]:
    """The Bash command of the payload; None when there is nothing to read."""
    if payload.get("tool_name") != "Bash":
        return None
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        return None
    command = tool_input.get("command")
    if not isinstance(command, str) or command.strip() == "":
        return None
    return command


def _refusal(problems: List[str], skip: str) -> str:
    return ("terse-voice: this reads verbose or AI-generated. Rewrite it per the terse-voice skill, show the new "
            "draft, then post. Problems: " + "; ".join(problems) + "." +
            ' Only if the user explicitly said to post this exact long text as is: ask them to run "! touch %s", '
            "then retry." % skip)


class _Rules:
    """The rule of each commit's and pr's repository. terse-voice.json is read at the first such post; a
    bad file is the warning, and the defaults check."""

    def __init__(self, env: Mapping[str, str]):
        self.env = env
        self.rules: Optional[config.Rules] = None
        self.warning: Optional[str] = None
        self.origins: Dict[str, Optional[str]] = {}

    def rule(self, call: Call) -> Optional[checks.Rule]:
        if self.rules is None:
            try:
                self.rules = config.load_rules(config.claude_dir(self.env))
            except config.ConfigError as e:
                self.rules, self.warning = [], str(e)
        if not self.rules:
            return None
        if posts.name(call) != "git":
            value, exact, found = posts.repo_flag(call)
            if found:
                return config.rule_for_repo(self.rules, value) if exact else None
        if call.dir is None:
            return None
        if call.dir not in self.origins:
            self.origins[call.dir] = config.origin_of(call.dir)
        origin = self.origins[call.dir]
        return config.rule_for_origin(self.rules, origin) if origin else None


def run(payload: dict, env: Mapping[str, str], now: float) -> Tuple[Optional[str], Optional[str]]:
    """(reason to refuse with, warning for stderr); (None, None) allows silently."""
    command = _command(payload)
    # the prefilter only saves loading the parser: without letter case, as programs are matched
    if command is None or not any(p in command.lower() for p in posts.PROGRAMS):
        return None, None
    cwd = payload.get("cwd")
    if not isinstance(cwd, str) or not os.path.isdir(cwd):
        return None, None

    from voicelib import reader  # after the prefilter: reading may load the parser

    home = env.get("HOME", "")
    try:
        calls = reader.read(command, cwd, home)
    except reader.Unparsable:
        return None, None  # bash rejects it too
    problems: List[str] = []
    rules = _Rules(env)
    for call in calls:
        for post in posts.posts(call, home):
            if post.err:
                return ("terse-voice: the text " + post.err + "; blocking to be safe. "
                        "Put it in a file or a quoted heredoc."), rules.warning
            rule = rules.rule(call) if post.kind in ("commit", "pr") else None
            problems += ["[%s] %s" % (post.kind, p) for p in checks.check(post.kind, post.text, rule)]
    if not problems:
        return None, rules.warning
    return _refusal(problems, str(config.claude_dir(env) / SKIP_FILE)), rules.warning
