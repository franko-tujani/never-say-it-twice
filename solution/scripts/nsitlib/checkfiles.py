"""Check files: `.claude/checks/<slug>.py` with test(lines, i), scanned with ast and run in a child."""
from __future__ import annotations

import ast
import difflib
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import List, Optional

from . import hookio

CHECKS_DIR = ".claude/checks"
RUNNER = Path(__file__).with_name("checkrun.py")
TIMEOUT_SECONDS = 2

FORBIDDEN_NAMES = {
    "open", "exec", "eval", "compile", "__import__", "getattr", "setattr", "delattr",
    "globals", "locals", "vars", "input", "breakpoint",
}
RE_ATTRIBUTES = {
    "search", "match", "fullmatch", "compile", "findall", "finditer", "escape", "sub", "split",
    "I", "IGNORECASE", "M", "MULTILINE", "S", "DOTALL", "X", "VERBOSE",
}
# Attribute names a check may use on any value: the public methods of the types it can reach. Everything else
# (gi_frame, f_back, f_globals ...) is refused, so no frame or function object can be walked to the real builtins.
METHOD_TYPES = (str, list, dict, set, frozenset, tuple, type(re.compile("")), type(re.match("", "")))
METHODS = {n for t in METHOD_TYPES for n in dir(t) if not n.startswith("_")} - {"format", "format_map"}
COMMENT_STARTS = ("//", "#", "*", "/*", "--", "<!--")


MAX_CHECK_CHARS = 64 * 1024


def scan_check(source: str) -> Optional[str]:
    """None when the check may run, else why not. The gate: run_check never starts a refused file."""
    if len(source) > MAX_CHECK_CHARS:
        return "too large"  # refused before parsing: a huge file would stall every edit
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return "can't be parsed"
    top_level = set(map(id, tree.body))
    re_uses = set()  # `re` names that are the object of an allow-listed attribute
    for node in ast.walk(tree):
        if isinstance(node, (ast.Yield, ast.YieldFrom)):
            return "uses yield"  # a generator is truthy, so every line would be a hit
        if isinstance(node, ast.Import):
            if id(node) not in top_level or [(a.name, a.asname) for a in node.names] != [("re", None)]:
                return "imports something other than re"
        elif isinstance(node, ast.ImportFrom):
            return "imports something other than re"
        elif isinstance(node, ast.Attribute):
            chain = []  # a.b.c: judge b before c, so the first offence in the chain is the one named
            while isinstance(node, ast.Attribute):
                chain.insert(0, node)
                node = node.value
            for attr in chain:
                if isinstance(attr.value, ast.Name) and attr.value.id == "re":
                    if attr.attr not in RE_ATTRIBUTES:
                        return "uses re." + attr.attr
                    re_uses.add(id(attr.value))
                elif attr.attr not in METHODS:
                    return "uses " + attr.attr
        elif isinstance(node, ast.Name):
            if node.id in FORBIDDEN_NAMES or node.id.startswith("__"):
                return "uses " + node.id
        elif type(node).__name__ == "MatchClass":  # `case x(__class__=y)` reads an attribute by string
            for attr in node.kwd_attrs:
                if attr not in METHODS:
                    return "uses " + attr
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id == "re" and id(node) not in re_uses:
            return "uses re other than as re.<name>"  # `r = re` would dodge the attribute list
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == "test":
            args = node.args
            if len(args.posonlyargs) + len(args.args) == 2 and not (args.vararg or args.kwonlyargs or args.kwarg):
                return None
    return "has no test(lines, i)"


def text_after(tool_name: str, tool_input: dict, current: Optional[str]) -> Optional[str]:
    """The file text once an Edit, MultiEdit or Write has been applied; None when it can't be worked out."""
    if tool_name == "Write":
        content = tool_input.get("content")
        return content if isinstance(content, str) else None
    if tool_name == "Edit":
        edits = [tool_input]
    elif tool_name == "MultiEdit":
        edits = tool_input.get("edits")
        if not isinstance(edits, list):
            return None
    else:
        return None
    text = current
    for edit in edits:
        if text is None or not isinstance(edit, dict):
            return None
        old, new = edit.get("old_string"), edit.get("new_string")
        if not isinstance(old, str) or not isinstance(new, str) or not old:
            return None
        if "\r\n" in text and "\r" not in old:  # the tool sends \n endings; line numbers are unchanged
            text = text.replace("\r\n", "\n")
        if old not in text:
            return None
        text = text.replace(old, new, -1 if edit.get("replace_all") is True else 1)
    return text


def added_lines(before: str, after: str) -> List[int]:
    """0-based indexes into after.splitlines() of lines that are new."""
    old, new = before.splitlines(), after.splitlines()
    start = 0  # trim the common head and tail: the diff is quadratic on big files with repeated lines
    while start < len(old) and start < len(new) and old[start] == new[start]:
        start += 1
    end = 0
    while end < len(old) - start and end < len(new) - start and old[-1 - end] == new[-1 - end]:
        end += 1
    matcher = difflib.SequenceMatcher(None, old[start:len(old) - end], new[start:len(new) - end], autojunk=False)
    added: List[int] = []
    for tag, _, _, j1, j2 in matcher.get_opcodes():
        if tag in ("insert", "replace"):
            added.extend(range(start + j1, start + j2))
    return added


def is_comment(line: str) -> bool:
    return line.lstrip().startswith(COMMENT_STARTS)


def candidate_lines(lines: List[str], indexes: List[int], slug: str) -> List[int]:
    marker = re.compile(r"nsit-ok: %s(?![\w-])" % re.escape(slug))
    return [i for i in indexes if not is_comment(lines[i]) and not marker.search(lines[i])]


def run_check(check: Path, lines: List[str], indexes: List[int]) -> Optional[List[int]]:
    """Hit indexes, or None when the check can't be used (missing, refused, crash, bad output, timeout)."""
    if not check.is_file():
        return None
    try:
        source = check.read_text(encoding="utf-8")
        if scan_check(source) is not None:
            return None
        done = subprocess.run(
            [sys.executable, "-I", str(RUNNER)],
            input=json.dumps({"source": source, "lines": lines, "indexes": indexes}),  # the scanned text itself
            capture_output=True, text=True, timeout=TIMEOUT_SECONDS,
        )
        if done.returncode != 0:
            raise RuntimeError("check exited %d" % done.returncode)  # stderr can quote edited lines
        hits = json.loads(done.stdout)["hits"]
        if not isinstance(hits, list) or not all(type(h) is int and h in indexes for h in hits):
            raise ValueError("check returned unusable hits")
        return hits
    except Exception as exc:
        hookio.log_error(exc, "check:" + check.name)
        return None


def check_problems(root: Path, rules: list) -> List[str]:
    """Session-start findings about check files and the rules that name them."""
    items: List[str] = []
    named = set()
    for rule in rules:
        if not rule.has_check:
            continue
        name = rule.breaks_check
        if name is None:
            items.append("%s: breaks-if check must name a .py file" % rule.rel)
            continue
        named.add(name)
        if not rule.breaks_edit:
            items.append("%s: breaks-if has check but no edit globs" % rule.rel)
        if not (root / CHECKS_DIR / name).is_file():
            items.append("%s: names a check file that doesn't exist" % rule.rel)
    folder = root / CHECKS_DIR
    try:
        files = sorted(p for p in folder.glob("*.py") if p.is_file())
    except OSError:
        files = []
    for path in files:
        rel = "%s/%s" % (CHECKS_DIR, path.name)
        try:
            why = scan_check(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError):
            why = "can't be read"
        if why:
            items.append("%s: check can't be run (%s)" % (rel, why))
        if path.name not in named:
            items.append("%s: no rule names this check" % rel)
    return items
