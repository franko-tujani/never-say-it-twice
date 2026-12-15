"""A Bash command -> the calls it makes: each simple command's words, whether each is exact, the directory
it runs in and its stdin.

Parable (vendor/parable.py) is imported here only, inside parse_source, so a command that names no posting
program never loads it. The walk dispatches on node class names for the same reason.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from voicelib.words import unquote


@dataclass
class Stdin:
    kind: str = "none"  # "none" | "exact" | "file" | "inexact"
    text: str = ""  # kind == "exact"
    path: str = ""  # kind == "file"
    path_exact: bool = False


@dataclass
class Call:
    argv: List[str]
    exact: List[bool]
    dir: Optional[str]  # None: unknown
    stdin: Stdin


class Unparsable(Exception):
    """Parable's ParseError or MatchedPairError: bash rejects the command too."""


def parse_source(command: str) -> list:
    """Parable's top-level nodes for command. Raises Unparsable."""
    from vendor import parable

    try:
        return parable.parse(command)
    except (parable.ParseError, parable.MatchedPairError) as e:
        raise Unparsable(str(e)) from e


@dataclass
class _State:
    """What the walk carries from one statement to the next."""
    dir: Optional[str]
    stdin: Stdin = field(default_factory=Stdin)


def read(command: str, cwd: Optional[str], home: str) -> List[Call]:
    """The calls command makes, in order, starting in cwd. Raises Unparsable."""
    walker = _Walker(home)
    state = _State(dir=cwd)
    for node in parse_source(command):
        walker.node(node, state)
    return walker.calls


class _Walker:
    def __init__(self, home: str):
        self.home = home
        self.calls: List[Call] = []

    def node(self, node, state: _State) -> None:
        kind = type(node).__name__
        if kind == "Command":
            self.command(node, state)
        elif kind == "List":
            for part in node.parts:
                if type(part).__name__ != "Operator":
                    self.node(part, state)
        elif kind == "Pipeline":
            for part in node.commands:
                if type(part).__name__ != "PipeBoth":
                    self.node(part, state)
        # anything else (compound commands, functions, negation, time) is not read

    def command(self, node, state: _State) -> None:
        argv: List[str] = []
        exact: List[bool] = []
        for word in node.words:
            text, ok = unquote(word, self.home, {})
            argv.append(text)
            exact.append(ok)
        if argv:
            self.calls.append(Call(argv=argv, exact=exact, dir=state.dir, stdin=state.stdin))
