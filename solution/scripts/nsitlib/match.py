"""Match edited paths and Bash commands against rule globs."""
from __future__ import annotations

import fnmatch
import re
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
