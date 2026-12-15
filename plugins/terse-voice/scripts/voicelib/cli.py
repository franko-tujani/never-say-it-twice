"""The commands of terse-voice.py: for now `check`."""
from __future__ import annotations

import os
from typing import List, Mapping, Optional, TextIO

from voicelib import check as checks
from voicelib import config

USAGE = "usage: terse-voice.py check --kind comment|description|pr|commit < draft"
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
    try:
        rules = config.load_rules(config.claude_dir(env))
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


def main(argv: List[str], stdin: TextIO, stdout: TextIO, stderr: TextIO, env: Mapping[str, str]) -> int:
    if len(argv) != 3 or argv[0] != "check" or argv[1] != "--kind" or argv[2] not in KINDS:
        stderr.write(USAGE + "\n")
        return 64
    problems = checks.check(argv[2], stdin.read(), _rule(argv[2], env, stderr))
    try:
        stdout.write(_report(problems))
        stdout.flush()
    except BrokenPipeError:
        # The reader (`| head -1`) has what it wanted. Point stdout away, or Python's flush at exit
        # complains about the closed pipe.
        try:
            os.dup2(os.open(os.devnull, os.O_WRONLY), stdout.fileno())
        except (OSError, ValueError):
            pass
    return 1 if problems else 0
