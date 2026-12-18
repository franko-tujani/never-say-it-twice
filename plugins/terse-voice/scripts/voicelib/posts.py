"""The posting commands and the texts a call posts. Ports Go's voice/extract.go (match, flags, read,
stdinPost, fileText, jsonPosts) and shell.GitSubcommand; the table is the union of Go's GithubForge,
GitlabPostCommands and jira PostCommands, in the spec's order.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import TYPE_CHECKING, List, Optional, Tuple

if TYPE_CHECKING:  # the hook imports this module before it knows it will read the command
    from voicelib.reader import Call

PROGRAMS = ("git", "gh", "glab", "acli")


@dataclass
class Post:
    kind: str
    text: str = ""
    err: str = ""  # set instead of text: Go's Post.Err wording


@dataclass(frozen=True)
class Pattern:
    argv: Tuple[str, ...]
    kind: str
    text_flags: Tuple[str, ...] = ()
    file_flags: Tuple[str, ...] = ()
    stdin: bool = False


def _p(argv: str, kind: str, text: Tuple[str, ...] = (), files: Tuple[str, ...] = (), stdin: bool = False) -> Pattern:
    return Pattern(tuple(argv.split()), kind, text, files, stdin)


def _none(argv: str) -> Pattern:
    """A command that posts nothing, listed so that a shorter entry does not catch it."""
    return _p(argv, "comment")


COMMIT = _p("git commit", "commit", ("-m", "--message"), ("-F", "--file"))
GH_TEXT, GH_FILE = ("--body", "-b"), ("--body-file", "-F")
GL_MSG, GL_DESC, GL_FILE = ("-m", "--message"), ("--description", "-d"), ("--description-file",)
TABLE = (
    _p("gh pr create", "pr", GH_TEXT, GH_FILE),
    _p("gh pr edit", "pr", GH_TEXT, GH_FILE),
    _p("gh pr comment", "comment", GH_TEXT, GH_FILE),
    _p("gh issue comment", "comment", GH_TEXT, GH_FILE),
    _p("glab mr create", "pr", GL_DESC, GL_FILE),
    _p("glab mr update", "pr", GL_DESC, GL_FILE),
    _none("glab mr note list"),
    _none("glab mr note resolve"),
    _none("glab mr note reopen"),
    _none("glab mr note delete"),
    _p("glab mr note draft create", "comment", GL_MSG, stdin=True),
    _p("glab mr note draft update", "comment", GL_MSG, stdin=True),
    _none("glab mr note draft"),  # list, delete, publish and any other
    _p("glab mr note update", "comment", GL_MSG, stdin=True),
    _p("glab mr note create", "comment", GL_MSG, stdin=True),
    _p("glab mr note", "comment", GL_MSG, stdin=True),
    _p("glab issue create", "description", GL_DESC, GL_FILE),
    _p("glab issue update", "description", GL_DESC, GL_FILE),
    _p("glab issue note create", "comment", GL_MSG, stdin=True),
    _p("glab issue note", "comment", GL_MSG, stdin=True),
    _p("acli jira workitem comment create", "comment", ("--body",), ("--body-file",)),
    _p("acli jira workitem comment update", "comment", ("--body",), ("--body-file", "--body-adf")),
    _p("acli jira workitem create", "description", ("--description",), ("--description-file", "--from-json")),
    _p("acli jira workitem edit", "description", ("--description",), ("--description-file",)),
)

# git's global options that take the next word
GIT_VALUE_OPTS = ("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--super-prefix", "--config-env")


def git_subcommand(argv: List[str]) -> Tuple[str, List[str]]:
    """The subcommand of a git argv and its arguments, after git's global options; ("", []) when there is
    none."""
    i = 1
    while i < len(argv):
        a = argv[i]
        if a in GIT_VALUE_OPTS:
            if i + 1 >= len(argv):
                return "", []
            i += 2
        elif a.startswith("-"):
            i += 1
        else:
            return a, argv[i + 1:]
    return "", []


def name(call: Call) -> str:
    """The program's base name in lower case (macOS ignores case)."""
    return os.path.basename(call.argv[0]).lower() if call.argv else ""


def repo_flag(call: Call) -> Tuple[str, bool, bool]:
    """The repository the call names with -R or --repo: (value, exact, found). Go's repoFlag."""
    argv = call.argv
    for i in range(1, len(argv)):
        a = argv[i]
        if a == "--":
            return "", False, False
        if a in ("-R", "--repo"):
            if i + 1 < len(argv):
                return argv[i + 1], call.exact[i + 1], True
            return "", False, True
        if a.startswith("--repo="):
            return a[len("--repo="):], call.exact[i], True
        if a.startswith("-R"):
            return a[2:], call.exact[i], True
    return "", False, False


def _match(call: Call) -> Tuple[Optional[Pattern], List[str]]:
    prog = name(call)
    if prog == "git":
        sub, args = git_subcommand(call.argv)
        return (COMMIT, args) if sub == "commit" else (None, [])
    for p in TABLE:
        n = len(p.argv)
        if len(call.argv) >= n and prog == p.argv[0] and tuple(call.argv[1:n]) == p.argv[1:]:
            return p, call.argv[n:]
    return None, []


def _flags(args: List[str], base: int, pat: Pattern) -> Tuple[List[Tuple[str, str, int]], str]:
    """The pattern's valued flags in order, as (flag, value, index in argv of the word holding the value):
    --name value, --name=value, -n value, -nvalue, and the flag at the end of a short cluster (-am).
    The second item names a flag that has no value."""
    valued = pat.text_flags + pat.file_flags
    hits: List[Tuple[str, str, int]] = []
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--":
            return hits, ""
        if a.startswith("--"):
            name, has, val = a.partition("=")
            if name in valued:
                if not has:
                    if i + 1 >= len(args):
                        return hits, name
                    i += 1
                    val = args[i]
                hits.append((name, val, base + i))
        elif len(a) > 1 and a[0] == "-":
            for j in range(1, len(a)):
                name = "-" + a[j]
                if name not in valued:
                    continue
                val = a[j + 1:]
                if val == "":
                    if i + 1 >= len(args):
                        return hits, name
                    i += 1
                    val = args[i]
                hits.append((name, val, base + i))
                break
        i += 1
    return hits, ""


JSON_FLAG = "--from-json"  # names a whole JSON body, of which the description is read
STDIN_INEXACT = "the text comes from stdin, which cannot be read exactly (a pipe, or a heredoc with substitutions)"


def posts(call: Call, home: str) -> List[Post]:
    """The texts call posts; [] when it posts nothing. A text that cannot be read is one Post with err."""
    pat, args = _match(call)
    if pat is None:
        return []
    cmd = "`" + " ".join(pat.argv) + "`"
    hits, missing = _flags(args, len(call.argv) - len(args), pat)
    out: List[Post] = []
    commit: List[str] = []  # a commit's messages are one text

    def add(text: str) -> None:
        if pat.kind == "commit":
            commit.append(text)
        else:
            out.append(Post(pat.kind, text=text))

    for flag, value, at in hits:
        what = cmd + " " + flag
        if flag in pat.text_flags:
            if not call.exact[at]:
                return [Post(pat.kind, err="%s: the text %s is built at run time" % (what, value))]
            add(value)
            continue
        body, why = _file_text(call, value, call.exact[at], home, call.dir)
        if why:
            return [Post(pat.kind, err=what + ": " + why)]
        if flag != JSON_FLAG:
            add(body)
            continue
        found, why = _json_posts(pat.kind, body)
        if why:
            return [Post(pat.kind, err=what + ": " + why)]
        out += found
    if missing:
        return [Post(pat.kind, err="%s %s: the flag has no value that can be read" % (cmd, missing))]
    if pat.stdin and not hits:
        return _stdin_post(call, pat, cmd, home)
    if commit:
        out.append(Post("commit", text="\n\n".join(commit)))
    return out


def _stdin_post(call: Call, pat: Pattern, cmd: str, home: str) -> List[Post]:
    """The text a posting command reads from stdin when no flag gives one: a `< file` redirect's file, or
    an exact heredoc or here-string. A call with no stdin source, or one that only asks for help, posts
    nothing; one whose source cannot be read exactly (a pipe, a heredoc with substitutions) is an error."""
    stdin = call.stdin
    if "--help" in call.argv or "-h" in call.argv or stdin.kind == "none":
        return []
    if stdin.kind == "file":  # the reader made the path absolute where it knew the directory it was opened in
        body, why = _file_text(call, stdin.path, stdin.path_exact, home, None)
        if why:
            return [Post(pat.kind, err=cmd + " (stdin): " + why)]
        return [Post(pat.kind, text=body)]
    if stdin.kind == "exact":
        return [Post(pat.kind, text=stdin.text)]
    return [Post(pat.kind, err=cmd + ": " + STDIN_INEXACT + "; use a quoted heredoc, a file redirect or -m")]


def _file_text(call: Call, file: str, exact: bool, home: str, base: Optional[str]) -> Tuple[str, str]:
    """What a file flag's value names: stdin for "-", else the file's text, read with bad bytes replaced; a
    relative path is taken from base, None when it is not known. A file the command writes is not read: the
    hook would see it as it was before the command. The second item says what cannot be read."""
    if file in ("-", "/dev/stdin"):
        if call.stdin.kind != "exact":
            return "", STDIN_INEXACT + "; use a quoted heredoc or a file"
        return call.stdin.text, ""
    if not exact:
        return "", "the file %s is named at run time; pass a plain path" % file  # its source, as written
    if file.startswith("~/"):
        if not home:
            return "", "the file %s cannot be found: $HOME is not defined" % _quoted(file)
        file = os.path.join(home, file[2:])
    if not os.path.isabs(file):
        if base is None:
            return "", ("the file %s is relative to a directory that cannot be worked out; pass an absolute path"
                        % _quoted(file))
        file = os.path.normpath(os.path.join(base, file))
    if os.path.normpath(file) in call.written:
        return "", ("the file %s is written by this command, and the hook reads files before it runs; "
                    "write it in an earlier call" % file)
    try:
        with open(file, encoding="utf-8", errors="replace", newline="") as f:
            return f.read(), ""
    except (OSError, ValueError) as e:  # Go prints os.ReadFile's error: "open <path>: <reason>"
        reason = getattr(e, "strerror", None) or str(e)
        op = "read" if isinstance(e, IsADirectoryError) else "open"  # Go opens a folder, then cannot read it
        return "", "the file %s cannot be read: %s %s: %s" % (file, op, file, reason.lower())


JSON_TYPES = {list: "an array", str: "a string", bool: "a boolean", int: "a number", float: "a number"}


def _json_posts(kind: str, body: str) -> Tuple[List[Post], str]:
    """A whole JSON body: its description (the key matched without letter case, as Go's json does). A
    description that is not a string is rich text, which stays JSON."""
    try:
        doc = json.loads(body)
    except ValueError as e:
        return [], "the file is not a JSON object (%s)" % e
    if doc is None:
        return [], ""
    if not isinstance(doc, dict):
        return [], "the file is not a JSON object (it is %s)" % JSON_TYPES.get(type(doc), "something else")
    raw = None
    for key, value in doc.items():
        if key.lower() == "description":
            raw = value
    if raw is None:
        return [], ""
    if isinstance(raw, str):
        return ([Post(kind, text=raw)] if raw.strip() else []), ""
    return [Post(kind, text=json.dumps(raw, ensure_ascii=False, separators=(",", ":")))], ""


def _quoted(s: str) -> str:
    """s double-quoted with its quotes, backslashes and control characters escaped, as Go's %q does."""
    return json.dumps(s, ensure_ascii=False)
