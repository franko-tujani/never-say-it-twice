"""The PreToolUse hook's steps, in the spec's order: the prefilter, the reading, the texts that cannot be
read, the problems. Ports Go's hook/voice.go (voiceCalls, voiceAnswer)."""
from __future__ import annotations

import os
from typing import List, Mapping, Optional, Tuple

from voicelib import check as checks
from voicelib import config
from voicelib.posts import PROGRAMS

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


def run(payload: dict, env: Mapping[str, str], now: float) -> Tuple[Optional[str], Optional[str]]:
    """(reason to refuse with, warning for stderr); (None, None) allows silently."""
    command = _command(payload)
    # the prefilter only saves loading the parser: without letter case, as programs are matched
    if command is None or not any(p in command.lower() for p in PROGRAMS):
        return None, None
    cwd = payload.get("cwd")
    if not isinstance(cwd, str) or not os.path.isdir(cwd):
        return None, None

    from voicelib import posts, reader  # after the prefilter: reading may load the parser

    home = env.get("HOME", "")
    try:
        calls = reader.read(command, cwd, home)
    except reader.Unparsable:
        return None, None  # bash rejects it too
    problems: List[str] = []
    for call in calls:
        for post in posts.posts(call, home):
            if post.err:
                return ("terse-voice: the text " + post.err + "; blocking to be safe. "
                        "Put it in a file or a quoted heredoc."), None
            problems += ["[%s] %s" % (post.kind, p) for p in checks.check(post.kind, post.text, None)]
    if not problems:
        return None, None
    return _refusal(problems, str(config.claude_dir(env) / SKIP_FILE)), None
