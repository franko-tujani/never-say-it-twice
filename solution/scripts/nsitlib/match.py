"""Match edited paths and Bash commands against rule globs."""
from __future__ import annotations

import fnmatch
import re
import shlex
from pathlib import Path
from typing import List, Optional

_ENV_PREFIX = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")


def _expand_braces(glob: str) -> List[str]:
    """Expand the first non-nested {a,b} group, recursively for later groups."""
    m = re.search(r"\{([^{}]*)\}", glob)
    if not m:
        return [glob]
    out: List[str] = []
    for option in m.group(1).split(","):
        out.extend(_expand_braces(glob[:m.start()] + option + glob[m.end():]))
    return out


def _single_glob_regex(glob: str) -> str:
    out = ""
    i = 0
    while i < len(glob):
        if glob.startswith("**/", i):
            out += "(?:.*/)?"
            i += 3
        elif glob.startswith("/**", i) and i + 3 == len(glob):
            out += "/.*"
            i += 3
        elif glob.startswith("**", i):
            out += ".*"
            i += 2
        elif glob[i] == "*":
            out += "[^/]*"
            i += 1
        elif glob[i] == "?":
            out += "[^/]"
            i += 1
        else:
            out += re.escape(glob[i])
            i += 1
    return out


def glob_to_regex(glob: str) -> "re.Pattern":
    alternatives = [_single_glob_regex(g) for g in _expand_braces(glob)]
    return re.compile("^(?:" + "|".join(alternatives) + ")$")


def path_matches(globs: List[str], rel_path: str) -> bool:
    return any(glob_to_regex(g).match(rel_path) for g in globs)


def rel_to_root(file_path: str, root: Path) -> Optional[str]:
    """POSIX path of file_path relative to root, or None when outside (or the root itself)."""
    resolved_root = Path(root).expanduser().resolve()
    path = Path(file_path).expanduser()
    if not path.is_absolute():
        path = resolved_root / path
    try:
        rel = path.resolve().relative_to(resolved_root)
    except ValueError:
        return None
    return rel.as_posix() if rel.parts else None


def _split_unquoted(command: str) -> List[str]:
    parts: List[str] = []
    current = ""
    quote = ""
    i = 0
    while i < len(command):
        ch = command[i]
        if quote:
            current += ch
            if ch == "\\" and quote == '"' and i + 1 < len(command):
                current += command[i + 1]
                i += 1
            elif ch == quote:
                quote = ""
        elif ch in "'\"":
            quote = ch
            current += ch
        elif command.startswith("&&", i) or command.startswith("||", i):
            parts.append(current)
            current = ""
            i += 1
        elif ch == "|" and current.endswith(">"):
            current += ch  # `>|` is a redirect, not a pipe
        elif ch in ";|\n":
            parts.append(current)
            current = ""
        else:
            current += ch
        i += 1
    parts.append(current)
    return parts


def _drop_env_prefix(segment: str) -> str:
    segment = segment.strip()
    while _ENV_PREFIX.match(segment):
        i = segment.index("=") + 1
        quote = ""
        while i < len(segment):
            ch = segment[i]
            if quote:
                if ch == quote:
                    quote = ""
            elif ch in "'\"":
                quote = ch
            elif ch.isspace():
                break
            i += 1
        segment = segment[i:].strip()
    return segment


def command_segments(command: str) -> List[str]:
    segments = (_drop_env_prefix(p) for p in _split_unquoted(command))
    return [s for s in segments if s]


def command_matches(globs: List[str], command: str) -> bool:
    candidates = command_segments(command) + [command.strip()]
    return any(fnmatch.fnmatchcase(c, g) for g in globs for c in candidates)


def edited_path(tool_name: str, tool_input: dict, root: Path) -> Optional[str]:
    if tool_name in ("Edit", "Write", "MultiEdit"):
        raw = tool_input.get("file_path")
    elif tool_name == "NotebookEdit":
        raw = tool_input.get("notebook_path")
    else:
        return None
    return rel_to_root(raw, root) if isinstance(raw, str) and raw else None


_REDIRECTS = (">", ">>", "&>", "&>>", ">|")
_ARGS_ARE_PATHS = ("rm", "touch", "mv", "cp", "install", "ln")
_IN_PLACE = re.compile(r"^-[a-zA-Z]*i|^--in-place")


def _tokens(segment: str) -> Optional[List[str]]:
    """Words of one segment. punctuation_chars makes `>`, `>>` and `&>` their own tokens, even glued to a path."""
    lexer = shlex.shlex(segment, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    try:
        return list(lexer)
    except ValueError:  # unbalanced quote
        return None


def _split_redirects(tokens: List[str]):
    """(words, redirect targets): the words without redirections, and the files they write to."""
    words: List[str] = []
    targets: List[str] = []
    i = 0
    while i < len(tokens):
        if tokens[i] in _REDIRECTS and i + 1 < len(tokens):
            if words and words[-1].isdigit():
                words.pop()  # the 2 in `2>err.log`
            if not tokens[i + 1].startswith("&"):
                targets.append(tokens[i + 1])
            i += 2
        elif tokens[i] == ">&":
            i += 2  # `2>&1` duplicates a descriptor, no file
        else:
            words.append(tokens[i])
            i += 1
    return words, targets


def _file_args(command: str, args: List[str]) -> List[str]:
    """The files a known writing command touches; its other arguments are dropped."""
    if command == "tee":
        return [a for a in args if not a.startswith("-")]
    if command in ("sed", "perl"):
        if not any(_IN_PLACE.match(a) for a in args):
            return []
        files: List[str] = []
        has_script = False
        i = 0
        while i < len(args):
            arg = args[i]
            if arg in ("-e", "-f", "--expression", "--file"):
                has_script = True
                i += 1  # its script
            elif arg == "-i" and i + 1 < len(args) and args[i + 1] == "":
                i += 1  # macOS: the empty backup suffix is its own argument
            elif not arg.startswith("-") or arg == "":
                files.append(arg)
            i += 1
        return files if has_script else files[1:]  # the first plain word is the script
    if command == "truncate":
        skip = {i + 1 for i, a in enumerate(args) if a in ("-s", "-r")}
        return [a for i, a in enumerate(args) if not a.startswith("-") and i not in skip]
    if command == "chmod":
        return [a for a in args if not a.startswith("-")][1:]  # the first word is the mode
    if command in _ARGS_ARE_PATHS:
        return [a for a in args if not a.startswith("-")]
    return []


def bash_written_paths(command: str, root: Path, cwd: Optional[Path] = None) -> List[str]:
    """Project-relative paths a Bash command writes to, deletes or moves (redirects, tee, sed -i, rm, mv ...)."""
    here = Path(cwd) if cwd else Path(root)
    found: List[str] = []
    for segment in command_segments(command):
        tokens = _tokens(segment)
        if not tokens:
            continue
        words, raw_paths = _split_redirects(tokens)
        while words and words[0] == "sudo":
            words = words[1:]
        if not words:
            continue
        name = Path(words[0]).name
        if name == "cd":
            if len(words) > 1 and words[1] != "-":
                here = here / Path(words[1]).expanduser()
            continue
        raw_paths += _file_args(name, words[1:])
        for raw in raw_paths:
            rel = rel_to_root(str(here / Path(raw).expanduser()), root)
            if rel is not None and rel not in found:
                found.append(rel)
    return found
