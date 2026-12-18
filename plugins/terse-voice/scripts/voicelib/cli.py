"""The commands of terse-voice.py, `hook` and `check`: their exit codes, and the catch-all that turns any
exception into one line on stderr and exit 1. The check and the config load where they are used, so the
hook's guard and prefilter do without them."""
from __future__ import annotations

import json
import os
import time
from typing import TYPE_CHECKING, List, Mapping, Optional, TextIO

from voicelib import hook, skip

if TYPE_CHECKING:
    from voicelib import check as checks

USAGE = "usage: terse-voice.py check --kind comment|description|pr|commit < draft"  # `hook` is Claude Code's
KINDS = ("comment", "description", "pr", "commit")


def _report(problems: List[str]) -> str:
    if not problems:
        return "ok\n"
    return "".join("- %s\n" % p for p in problems) + "%d problem(s)\n" % len(problems)


def _rule(kind: str, env: Mapping[str, str], stderr: TextIO) -> Optional[checks.Rule]:
    """The rule of the working directory's repository, for a commit or a pr; none without a rules file.
    A bad file is one line on stderr and no rule."""
    if kind not in ("commit", "pr"):
        return None
    from voicelib import config

    try:
        rules = config.load_rules(skip.claude_dir(env))
    except config.ConfigError as e:
        stderr.write("terse-voice: %s\n" % e)
        return None
    if not rules:
        return None
    try:
        origin = config.origin_of(os.getcwd())
    except OSError:  # the working directory is gone
        return None
    return config.rule_for_origin(rules, origin) if origin else None


def _write(stdout: TextIO, text: str) -> None:
    try:
        stdout.write(text)
        stdout.flush()
    except BrokenPipeError:
        # The reader (`| head -1`) has what it wanted. Point stdout away, or Python's flush at exit
        # complains about the closed pipe.
        try:
            os.dup2(os.open(os.devnull, os.O_WRONLY), stdout.fileno())
        except (OSError, ValueError):
            pass


def _hook(stdin: TextIO, stdout: TextIO, stderr: TextIO, env: Mapping[str, str]) -> int:
    """A refusal is the deny answer, exit 0; a warning alone is one line on stderr, exit 1; a warning with
    a refusal rides at the refusal's end."""
    payload = json.loads(stdin.read())
    reason, warning = hook.run(payload if isinstance(payload, dict) else {}, env, time.time())
    if reason is not None:
        if warning:
            reason += " (%s)" % warning
        _write(stdout, json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                                          "permissionDecision": "deny",
                                                          "permissionDecisionReason": reason}}) + "\n")
        return 0
    if warning:
        stderr.write("terse-voice: %s\n" % warning)
        return 1
    return 0


def _check(kind: str, stdin: TextIO, stdout: TextIO, stderr: TextIO, env: Mapping[str, str]) -> int:
    from voicelib import check as checks

    problems = checks.check(kind, stdin.read(), _rule(kind, env, stderr))
    _write(stdout, _report(problems))
    return 1 if problems else 0


def main(argv: List[str], stdin: TextIO, stdout: TextIO, stderr: TextIO, env: Mapping[str, str]) -> int:
    is_hook = argv == ["hook"]
    if not is_hook and (len(argv) != 3 or argv[0] != "check" or argv[1] != "--kind" or argv[2] not in KINDS):
        stderr.write(USAGE + "\n")
        return 64
    try:
        if is_hook:
            return _hook(stdin, stdout, stderr, env)
        return _check(argv[2], stdin, stdout, stderr, env)
    except Exception as e:  # the plugin's own failure never refuses a call, and shows as one line
        stderr.write("terse-voice: %s: %s\n" % (type(e).__name__, " ".join(str(e).split())))
        return 1
