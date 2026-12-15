"""The commands of terse-voice.py: for now `check`."""
from __future__ import annotations

import os
from typing import List, Mapping, TextIO

from voicelib import check as checks

USAGE = "usage: terse-voice.py check --kind comment|description|pr|commit < draft"
KINDS = ("comment", "description", "pr", "commit")


def _report(problems: List[str]) -> str:
    if not problems:
        return "ok\n"
    return "".join("- %s\n" % p for p in problems) + "%d problem(s)\n" % len(problems)


def main(argv: List[str], stdin: TextIO, stdout: TextIO, stderr: TextIO, env: Mapping[str, str]) -> int:
    if len(argv) != 3 or argv[0] != "check" or argv[1] != "--kind" or argv[2] not in KINDS:
        stderr.write(USAGE + "\n")
        return 64
    problems = checks.check(argv[2], stdin.read(), None)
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
