"""usage.py: how often Claude Code's hooks and skills ran, blocked, failed and were overridden.

It reads one Claude folder (transcripts, settings.json, usage/*.jsonl, usage/owners.json) and prints a
table or JSON. It only reads: nothing is written anywhere, and no word of a prompt, a reply or a
command's output is printed.
"""
from __future__ import annotations

import os
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Optional

# the script's real folder: called through a link, a package beside the link never loads
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
# It only reads: no __pycache__ beside the plugin's own modules either.
sys.dont_write_bytecode = True

from usagelib import report  # noqa: E402
from usagelib.collect import ReadError, collect  # noqa: E402

USAGE = "usage: usage.py [--since <n>d|YYYY-MM-DD] [--sessions] [--json] [--claude-dir <path>]"

DAYS = re.compile(r"^([0-9]+)d$")
DATE = re.compile(r"^([0-9]{4})-([0-9]{2})-([0-9]{2})$")


class WrongCall(Exception):
    pass


def parse_since(text: str, now: datetime) -> datetime:
    """`<n>d` is n days before now; `YYYY-MM-DD` is that day's start in local time."""
    try:
        m = DAYS.match(text)
        if m:
            return now - timedelta(days=int(m.group(1)))
        m = DATE.match(text)
        if m:
            return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3))).astimezone()
    except (ValueError, OverflowError):
        pass
    raise WrongCall("--since %r: want <n>d or YYYY-MM-DD" % text)


def parse_args(argv: List[str]) -> dict:
    opts = {"since": "30d", "sessions": False, "json": False, "claude_dir": None}
    args = list(argv)
    while args:
        arg = args.pop(0)
        name, eq, value = arg.partition("=")
        if arg in ("--sessions", "--json"):
            opts[arg[2:]] = True
        elif name in ("--since", "--claude-dir"):
            if not eq:
                if not args:
                    raise WrongCall("%s needs a value" % name)
                value = args.pop(0)
            if name == "--claude-dir" and not value:
                # An unset shell variable must not turn into a report on the default folder.
                raise WrongCall("--claude-dir needs a folder")
            opts[name[2:].replace("-", "_")] = value
        else:
            raise WrongCall("unknown argument %r" % arg)
    return opts


def claude_folder(given: Optional[str]) -> Path:
    if given:
        return Path(given)
    env = os.environ.get("CLAUDE_CONFIG_DIR")
    return Path(env) if env else Path.home() / ".claude"


def main(argv: List[str]) -> int:
    try:
        opts = parse_args(argv)
        since = parse_since(opts["since"], datetime.now().astimezone())
    except WrongCall as e:
        sys.stderr.write("usage.py: %s\n%s\n" % (e, USAGE))
        return 64
    try:
        rep = collect(claude_folder(opts["claude_dir"]), since)
    except (ReadError, OSError) as e:
        sys.stderr.write("usage.py: %s\n" % e)
        return 1
    text = report.to_json(rep) if opts["json"] else report.to_text(rep, opts["sessions"])
    try:
        sys.stdout.buffer.write(text.encode("utf-8", "replace"))
        sys.stdout.buffer.flush()
    except BrokenPipeError:
        # The reader (`| head -1`) has what it wanted. Point stdout away, or Python's flush at exit
        # complains about the closed pipe.
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
