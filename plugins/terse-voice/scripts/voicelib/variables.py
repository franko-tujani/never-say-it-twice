"""The spec's Variables: which variables a command sets to plain text, so that the reader may read `$f` as
that text. A variable qualifies when one top-level statement that is only NAME=<exact word> sets it and
nothing else in the command may set it; eval, source, ., a command name that is not exact and a set of IFS
make none qualify.
"""
from __future__ import annotations

import os
import re
from types import SimpleNamespace
from typing import Dict, Iterator, List, Optional, Set, Tuple

from voicelib.words import unquote

RUNNERS = ("eval", "source", ".")  # they may set any variable
# the wrapper programs the reader removes; here they are skipped to find a command's name
WRAPPERS = ("env", "sudo", "timeout", "nice", "xargs", "time", "command", "builtin", "nohup", "exec")
ASSIGNMENT = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)(\[[^]]*\])?\+?=", re.S)
IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
DECLARERS = ("export", "local", "declare", "typeset", "readonly", "unset")
NAME_AT_START = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)(\[[^]]*\])?(\+?=|$)", re.S)
VALUE_OPTS = {"read": ("-d", "-n", "-N", "-p", "-t", "-u", "-i"),
              "mapfile": ("-d", "-n", "-O", "-s", "-u", "-C", "-c"),
              "readarray": ("-d", "-n", "-O", "-s", "-u", "-C", "-c")}

Word = Tuple[str, bool]  # a word's text and whether it is exact


def known_variables(statements: List[Tuple[object, bool]], home: str) -> Dict[str, Tuple[int, str]]:
    """The spec's Variables, from the command's top-level statements in order, each with whether it is at
    the top: each variable the command sets exactly once, by a top statement that is only
    NAME=<exact word>, and that nothing else may set; with that statement's position (from 1) and its
    text."""
    found: Dict[str, Tuple[int, str]] = {}
    for pos, (node, top) in enumerate(statements, 1):
        if top and type(node).__name__ == "Command" and len(node.words) == 1 and not node.redirects:
            m = ASSIGNMENT.match(node.words[0].value)
            if m and not m.group(2) and not m.group(0).endswith("+="):
                value = SimpleNamespace(value=node.words[0].value[m.end():], parts=node.words[0].parts)
                text, ok = unquote(value, home, {})
                if ok:
                    found[m.group(1)] = (pos, text)
    sets: Dict[str, int] = {}
    barred: Set[str] = set()
    for node in _all_nodes([node for node, _ in statements]):
        kind = type(node).__name__
        if kind == "Command":
            if not _command_sets(node, home, sets, barred):
                return {}
        elif kind in ("For", "Select"):
            barred.add(node.var)
        elif kind == "ArithVar":
            barred.add(node.name)
        elif kind == "ForArith":
            barred.update(IDENTIFIER.findall(" ".join((node.init, node.cond, node.incr))))
        elif kind == "ArithmeticCommand":
            barred.update(IDENTIFIER.findall(node.raw_content or ""))
        elif kind == "ParamExpansion" and "=" in (node.op or ""):
            barred.add(node.param)
    if "IFS" in sets or "IFS" in barred:
        return {}  # unquoted words split otherwise
    return {n: v for n, v in found.items() if sets.get(n) == 1 and n not in barred}


def _command_sets(node, home: str, sets: Dict[str, int], barred: Set[str]) -> bool:
    """Count the variables one command assigns and bar those it may set otherwise. False when it may set
    any variable: eval, source, ., a command name that is not exact, or a setter whose name is not."""
    words = list(node.words)
    names = []
    while words and ASSIGNMENT.match(words[0].value):
        names.append(ASSIGNMENT.match(words[0].value).group(1))
        words = words[1:]
    for name in names:
        if name != "IFS" or not words:  # IFS= read ...: for that command only
            sets[name] = sets.get(name, 0) + 1
    texts = [unquote(w, home, {}) for w in words]
    while texts and texts[0][1] and (os.path.basename(texts[0][0]).lower() in WRAPPERS or texts[0][0].startswith("-")
                                     or ASSIGNMENT.match(texts[0][0]) or texts[0][0][:1].isdigit()):
        texts = texts[1:]  # wrappers and their options, roughly: this only needs the command's name
    if not texts:
        return True
    name, ok = os.path.basename(texts[0][0]).lower(), texts[0][1]
    if not ok or name in RUNNERS:
        return False
    names = _setter_names(name, texts[1:])
    if names is None:
        return False
    barred.update(names)
    return True


def _setter_names(name: str, args: List[Word]) -> Optional[List[str]]:
    """The variables a setter command names: each from the literal part of its word before `=`. None when
    one of them is not literal, so that any variable may be set."""
    out: List[str] = []

    def add(word: Word, value_too: bool = False) -> bool:
        text, ok = word
        m = NAME_AT_START.match(text)
        if m is None:
            return ok  # a literal that names no variable sets nothing
        out.append(m.group(1))
        if value_too and m.group(3).endswith("="):  # declare -n r=f: r is f
            if not ok:
                return False
            out.extend(IDENTIFIER.findall(text[m.end():]))
        return True

    if name == "let":
        for text, ok in args:
            if not ok:
                return None
            out.extend(IDENTIFIER.findall(text))
        return out
    if name in DECLARERS:
        nameref = False
        for text, ok in args:
            if ok and text.startswith("-"):
                nameref = nameref or "n" in text
            elif not add((text, ok), nameref):
                return None
        return out
    if name == "printf":
        for i, (text, ok) in enumerate(args):
            if text == "-v" and ok:
                return out if i + 1 < len(args) and add(args[i + 1]) else None
            if text.startswith("-v") and ok:
                return out if add((text[2:], ok)) else None
            if not (ok and text.startswith("-")):
                break
        return out
    if name not in ("read", "mapfile", "readarray", "getopts"):
        return out
    operands: List[Word] = []
    i = 0
    while i < len(args):
        text, ok = args[i]
        if ok and text in VALUE_OPTS.get(name, ()):
            i += 2
            continue
        if ok and name == "read" and text == "-a" and i + 1 < len(args):
            operands.append(args[i + 1])
            i += 2
            continue
        if not (ok and text.startswith("-") and len(text) > 1):
            operands.append(args[i])
        i += 1
    if name in ("mapfile", "readarray"):
        operands, out = operands[-1:], ["MAPFILE"]
    elif name == "getopts":
        operands, out = operands[1:2], ["OPTARG", "OPTIND"]
    elif not operands:
        out = ["REPLY"]
    return out if all(add(w) for w in operands) else None


def _all_nodes(roots: list) -> Iterator:
    """Every node under roots, words and their substitutions included."""
    stack = list(reversed(roots))
    while stack:
        node = stack.pop()
        yield node
        for value in vars(node).values():
            if isinstance(value, list):
                stack.extend(v for v in value if hasattr(v, "kind"))
            elif hasattr(value, "kind"):
                stack.append(value)
