"""Match edited paths and Bash commands against rule globs."""
from __future__ import annotations

import fnmatch
import functools
import re
import shlex
import sys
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
    glob = re.sub(r"(?:\*\*/){2,}", "**/", glob)  # `**/**/` means `**/`; stacked, the regex backtracks for ages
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


# The default macOS disk ignores letter case, so `SRC/Checkout/a.ts` is the frozen file too.
_CASE = re.IGNORECASE if sys.platform == "darwin" else 0


def _plain_glob(glob: str) -> str:
    """A glob as written by hand: a leading `./` or `/` means the project root."""
    while glob.startswith("./"):
        glob = glob[2:]
    return glob.lstrip("/")


@functools.lru_cache(maxsize=512)
def glob_to_regex(glob: str) -> "re.Pattern":
    """A path glob as a regex. A glob with no wildcard, or ending in `/`, also covers what is under it,
    so `src/checkout` freezes the folder."""
    alternatives = []
    for option in _expand_braces(_plain_glob(glob)):
        folder = option.endswith("/") or not any(c in option for c in "*?")
        alternatives.append(_single_glob_regex(option.rstrip("/")) + ("(?:/.*)?" if folder else ""))
    return re.compile("^(?:" + "|".join(alternatives) + ")$", _CASE)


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


_HEREDOC = re.compile(r"(?<!<)<<(?!<)(-?)\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\2")


_RUNS_ITS_INPUT = {"bash", "sh", "zsh", "dash", "ssh", "eval"}


def _feeds_a_shell(head: str) -> bool:
    """True when the command a heredoc belongs to runs its input: `bash <<EOF`, `ssh host <<EOF`."""
    words = _unwrap(re.split(r"[|;&]", head)[-1]).split()
    return bool(words) and words[0].rsplit("/", 1)[-1] in _RUNS_ITS_INPUT


def _without_heredoc_bodies(command: str) -> str:
    """The command without the lines of its heredocs: those are text, not commands. Kept: the body of a
    heredoc fed to a shell. `<<` inside quotes or `$(( ))` starts no heredoc."""
    lines = command.replace("\\\n", " ").split("\n")  # a backslash-newline continues the line
    kept: List[str] = []
    quote = ""
    i = 0
    while i < len(lines):
        line = lines[i]
        kept.append(line)
        i += 1
        tags = []
        j = 0
        while j < len(line):
            ch = line[j]
            if quote:
                if ch == "\\" and quote == '"':
                    j += 1
                elif ch == quote:
                    quote = ""
            elif ch in "'\"":
                quote = ch
            elif ch == "#" and (j == 0 or line[j - 1].isspace()):
                break  # a comment
            else:
                found = _HEREDOC.match(line, j)
                if found and line.rfind("$((", 0, j) <= line.rfind("))", 0, j):
                    tags.append((found.group(3), bool(found.group(1)), _feeds_a_shell(line[:j])))
                    j = found.end() - 1
            j += 1
        for tag, strip_tabs, runs in tags:
            while i < len(lines):
                body = lines[i]
                i += 1
                if (body.lstrip("\t") if strip_tabs else body) == tag:
                    break
                if runs:
                    kept.append(body)
    return "\n".join(kept)


def _split_unquoted(command: str) -> List[str]:
    command = _without_heredoc_bodies(command)
    parts: List[str] = []
    current = ""
    quote = ""
    i = 0
    while i < len(command):
        ch = command[i]
        if not quote and ch == "#" and (not current or current[-1].isspace()):
            while i < len(command) and command[i] != "\n":
                i += 1  # a comment runs to the end of its line; an apostrophe in it opens no quote
            continue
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


# Words that only wrap the command that follows them.
_KEYWORDS = {"if", "then", "else", "elif", "do", "while", "until", "time", "nohup", "command", "exec", "builtin"}
_SHELLS = {"bash", "sh", "zsh", "dash"}
_GIT_OPTION_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace"}


def _drop_flags(words: List[str], with_value: Optional[set] = None) -> List[str]:
    """words without its leading flags; a flag in with_value takes the next word along."""
    while words and words[0].startswith("-"):
        words = words[2:] if with_value and words[0] in with_value else words[1:]
    return words


def _unwrap(segment: str) -> str:
    """The command a segment really runs: without `(`, `{`, shell keywords, sudo, env, timeout, an absolute
    program path, or git's `-C dir`; runs of spaces outside quotes become one."""
    while True:
        before = segment
        segment = _drop_env_prefix(segment.lstrip("({! \t"))
        while segment.endswith(")") and segment.count(")") > segment.count("("):
            segment = segment[:-1].rstrip()
        segment = segment.rstrip("&").rstrip()
        if segment.endswith("}") and "{" not in segment:
            segment = segment[:-1].rstrip()
        words = segment.split()
        if not words:
            return ""
        first = words[0]
        if first in _KEYWORDS and not (first == "command" and len(words) > 1 and words[1].startswith("-")):
            segment = segment[len(first):]  # `command -v git` asks about git; it runs nothing
        elif first == "sudo":
            segment = " ".join(_drop_flags(words[1:], {"-u", "-g"}))
        elif first == "env":
            segment = " ".join(_drop_flags(words[1:], {"-u"}))
        elif first == "timeout":
            segment = " ".join(_drop_flags(words[1:], {"-s", "-k"})[1:])  # then its duration
        elif first == "git" and len(words) > 1 and words[1].startswith("-") and "'" not in segment \
                and '"' not in segment:
            segment = " ".join(["git"] + _drop_flags(words[1:], _GIT_OPTION_WITH_VALUE))
        elif first.startswith("/") and "'" not in first and '"' not in first:
            segment = first.rsplit("/", 1)[1] + segment[len(first):]
        if segment == before:
            break
    if "'" not in segment and '"' not in segment:
        segment = " ".join(segment.split())
    return segment


def _inner_command(segment: str) -> Optional[str]:
    """The script of `bash -c "..."` (or sh, zsh), which runs as commands of its own."""
    if segment.split(None, 1)[0] not in _SHELLS:
        return None
    try:
        words = shlex.split(segment)
    except ValueError:
        return None
    for i, word in enumerate(words[1:-1], 1):
        if not word.startswith("-"):
            return None  # `bash build.sh -c test`: the -c belongs to the script
        if not word.startswith("--") and word.endswith("c"):
            return words[i + 1]
    return None


MAX_COMMAND_CHARS = 100000


def command_segments(command: str) -> List[str]:
    """The single commands of a Bash command line, each as it really runs (see _unwrap).
    A command too long to take apart in a hook's time gives none."""
    if len(command) > MAX_COMMAND_CHARS:
        return []
    found: List[str] = []
    for part in _split_unquoted(command):
        segment = _unwrap(part)
        if not segment:
            continue
        found.append(segment)
        inner = _inner_command(segment)
        if inner and inner != command:
            found.extend(command_segments(inner))
    return found


def command_matches(globs: List[str], command: str) -> bool:
    """True when a glob matches the command, one of its segments as it really runs, or a segment as it was
    typed, so a glob that names the wrapper (`sudo apt*`, `git -C app *`) keeps matching."""
    typed = [] if len(command) > MAX_COMMAND_CHARS else [_drop_env_prefix(p) for p in _split_unquoted(command)]
    candidates = command_segments(command) + [t for t in typed if t] + [command.strip()]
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
_ARGS_ARE_PATHS = ("rm", "touch", "mv")
_LAST_ARG_IS_WRITTEN = ("cp", "install", "ln")  # their other arguments are only read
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
    if command in _LAST_ARG_IS_WRITTEN:
        plain = [a for a in args if not a.startswith("-")]
        return plain[-1:] if len(plain) > 1 else []
    if command == "git" and args[:1] in (["rm"], ["mv"]):
        return [a for a in args[1:] if not a.startswith("-")]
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
        name = Path(words[0]).name if words else ""  # no word at all: a bare `> file` still empties it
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
