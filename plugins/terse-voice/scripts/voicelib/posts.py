"""The posting commands and the texts a call posts. Ports Go's voice/extract.go (match, flags, read) and
shell.GitSubcommand; the table is the union of Go's GithubForge, GitlabPostCommands and jira PostCommands,
in the spec's order.
"""
from __future__ import annotations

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


def _name(call: Call) -> str:
    """The program's base name in lower case (macOS ignores case)."""
    return os.path.basename(call.argv[0]).lower() if call.argv else ""


def _match(call: Call) -> Tuple[Optional[Pattern], List[str]]:
    name = _name(call)
    if name == "git":
        sub, args = git_subcommand(call.argv)
        return (COMMIT, args) if sub == "commit" else (None, [])
    for p in TABLE:
        n = len(p.argv)
        if len(call.argv) >= n and name == p.argv[0] and tuple(call.argv[1:n]) == p.argv[1:]:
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


NOT_READ_YET = "the text comes from a file or stdin, which is not read yet"


def posts(call: Call, home: str) -> List[Post]:
    """The texts call posts; [] when it posts nothing. A text that cannot be read is one Post with err."""
    pat, args = _match(call)
    if pat is None:
        return []
    cmd = "`" + " ".join(pat.argv) + "`"
    hits, missing = _flags(args, len(call.argv) - len(args), pat)
    out: List[Post] = []
    commit: List[str] = []  # a commit's messages are one text
    for flag, value, at in hits:
        what = cmd + " " + flag
        if flag in pat.text_flags:
            if not call.exact[at]:
                return [Post(pat.kind, err="%s: the text %s is built at run time" % (what, value))]
            if pat.kind == "commit":
                commit.append(value)
            else:
                out.append(Post(pat.kind, text=value))
            continue
        return [Post(pat.kind, err="%s: %s" % (what, NOT_READ_YET))]
    if missing:
        return [Post(pat.kind, err="%s %s: the flag has no value that can be read" % (cmd, missing))]
    if pat.stdin and not hits:
        return _stdin_post(call, pat, cmd)
    if commit:
        out.append(Post("commit", text="\n\n".join(commit)))
    return out


def _stdin_post(call: Call, pat: Pattern, cmd: str) -> List[Post]:
    """The text a posting command reads from stdin when no flag gives one. A call with no stdin source, or
    one that only asks for help, posts nothing."""
    if "--help" in call.argv or "-h" in call.argv or call.stdin.kind == "none":
        return []
    return [Post(pat.kind, err="%s (stdin): %s" % (cmd, NOT_READ_YET))]
