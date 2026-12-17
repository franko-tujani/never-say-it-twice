"""A Bash command -> the calls it makes: each simple command's words, whether each is exact, the directory
it runs in and its stdin.

The walk follows the spec's "Reading a command": cd and git -C, the wrappers, bash -c and eval scripts,
substitutions, functions and compound commands with their redirects, and the variables set to plain text.
It ports what Go's shell/parse.go and wrappers.go keep for voice, narrower where the spec says so.

Parable (vendor/parable.py) is imported here only, inside parse_source, so a command that names no posting
program never loads it. The walk dispatches on node class names for the same reason.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field, replace
from types import SimpleNamespace
from typing import Callable, Dict, Iterator, List, Optional, Sequence, Set, Tuple

from voicelib.posts import GIT_VALUE_OPTS
from voicelib.words import heredoc_text, unquote

MAX_DEPTH = 5  # scripts, substitutions and function calls read inside each other
MAX_REREADS = 32  # function bodies read again for a stdin source, per command
SHELLS = ("bash", "sh", "zsh", "dash", "ksh")
SETTERS = ("read", "mapfile", "readarray", "getopts", "unset", "export", "local", "declare", "typeset",
           "readonly", "let")
RUNNERS = ("eval", "source", ".")  # they may set any variable
WRAPPERS = ("env", "sudo", "timeout", "nice", "xargs", "time", "command", "builtin", "nohup", "exec")
SUDO_VALUE_OPTS = ("-u", "-g", "-h", "-p", "-C", "-r", "-t", "-U", "-T", "--user", "--group", "--host",
                   "--prompt", "--close-from", "--role", "--type", "--other-user", "--command-timeout")
XARGS_VALUE_OPTS = ("-n", "-L", "-P", "-s", "-E", "-d", "-a", "-R", "-S")
ASSIGNMENT = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)(\[[^]]*\])?\+?=", re.S)
IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")

Word = Tuple[str, bool]  # a word's text and whether it is exact


@dataclass
class Stdin:
    kind: str = "none"  # "none" | "exact" | "file" | "inexact"
    text: str = ""  # kind == "exact"
    path: str = ""  # kind == "file": absolute, or relative when opened in a directory that is not known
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
class _Shell:
    """What a cd changes: shared by the statements of one shell, copied for a subshell."""
    dir: Optional[str]


@dataclass(frozen=True)
class _State:
    shell: _Shell
    stdin: Stdin = field(default_factory=Stdin)  # what an enclosing redirect feeds
    piped: bool = False  # on the right of a pipe
    top: bool = False  # at the top of the command, where a known variable may be read


Chain = Tuple[list, List[str], str]  # an and-or list: its commands, the operators between them, what ends it


def read(command: str, cwd: Optional[str], home: str) -> List[Call]:
    """The calls command makes, in order, starting in cwd. Raises Unparsable."""
    chains = _chains(parse_source(command))
    walker = _Walker(home, _known_variables(chains, home))
    state = _State(_Shell(cwd), top=True)
    for chain in chains:
        walker.chain(chain, state, top_level=True)
    return walker.calls


def _chains(nodes: Sequence) -> List[Chain]:
    """The statements of nodes in order, each an and-or list."""
    out: List[Chain] = []
    for node in nodes:
        if type(node).__name__ != "List":
            out.append(([node], [], ""))
            continue
        cmds, ops = [], []
        for part in node.parts:
            if type(part).__name__ != "Operator":
                cmds.append(part)
            elif part.op in ("&&", "||"):
                ops.append(part.op)
            else:  # ; & or a newline ends the statement
                out.append((cmds, ops, part.op))
                cmds, ops = [], []
        if cmds:
            out.append((cmds, ops, ""))
    return out


def _is_top(chain: Chain) -> bool:
    """A statement whose commands are at the top: not run apart (&), not in a || list."""
    return chain[2] != "&" and "||" not in chain[1]


@dataclass
class _Func:
    body: object
    dir: Optional[str]  # the directory its body was read in
    moved: bool = False  # a read of its body moved the directory


class _Walker:
    def __init__(self, home: str, known: Dict[str, Tuple[int, str]]):
        self.home = home
        self.known = known  # variables set to plain text: the top-level position that sets each, its text
        self.pos = 0  # the top-level position being walked
        self.depth = 0
        self.rereads = 0
        self.funcs: Dict[str, _Func] = {}
        self.calls: List[Call] = []

    def chain(self, chain: Chain, st: _State, top_level: bool = False) -> None:
        cmds, ops, end = chain
        if end == "&":  # runs apart: its cd stays there
            st = replace(st, shell=_Shell(st.shell.dir))
        inner = replace(st, top=st.top and _is_top(chain))
        start = st.shell.dir
        for node in cmds:
            if top_level:
                self.pos += 1
            self.node(node, inner)
        if len(cmds) > 1 and st.shell.dir != start:
            st.shell.dir = None  # a cd after the first command may not have run

    def node(self, node, st: _State) -> None:
        kind = type(node).__name__
        if kind == "Command":
            self.command(node, st)
        elif kind == "List":
            for chain in _chains([node]):
                self.chain(chain, st)
        elif kind == "Pipeline":
            sides = [part for part in node.commands if type(part).__name__ != "PipeBoth"]
            for i, part in enumerate(sides):  # each side runs apart; the right reads the pipe, not what came in
                side = replace(st, shell=_Shell(st.shell.dir), top=False)
                self.node(part, side if i == 0 else replace(side, stdin=Stdin(), piped=True))
        elif kind in ("Negation", "Time"):
            self.node(node.pipeline, st)
        elif kind == "Coproc":
            self.node(node.command, replace(st, shell=_Shell(st.shell.dir), top=False))
        elif kind == "Function":  # read where it is defined; again where it is called elsewhere or with stdin
            fn = self.funcs[node.name] = _Func(node.body, st.shell.dir)
            inner = replace(st, shell=_Shell(st.shell.dir), top=False)
            self.node(node.body, inner)
            fn.moved = fn.moved or inner.shell.dir != fn.dir
        elif hasattr(node, "redirects") and kind not in ("ArithmeticCommand", "ConditionalExpr"):
            self.compound(kind, node, replace(st, stdin=self.stdin(node.redirects, st)))
        # Empty, Comment, (( )) and [[ ]] are not read

    def compound(self, kind: str, node, st: _State) -> None:
        """A compound command, with what its own redirect feeds as the stdin of what it encloses."""
        if kind == "Subshell":
            self.node(node.body, replace(st, shell=_Shell(st.shell.dir)))
        elif kind == "BraceGroup":
            self.node(node.body, replace(st, top=False))
        elif kind == "Case":
            self.substitutions(node.word, st)
            self.branches(st, [p.body for p in node.patterns])
        elif kind == "If":
            self.conditional(node.condition, [node.then_body, node.else_body], st)
        elif kind in ("While", "Until", "For", "Select", "ForArith"):
            self.loop(kind, node, st)

    def conditional(self, condition, bodies: list, st: _State) -> None:
        """A condition and the bodies it may run: a condition that moves the directory is part of the
        branch, so after it the directory is unknown."""
        start = st.shell.dir
        self.node(condition, replace(st, top=False))
        moved = st.shell.dir != start
        self.branches(st, bodies)
        if moved:
            st.shell.dir = None

    def loop(self, kind: str, node, st: _State) -> None:
        """A loop. When its condition or body moves the directory, a later pass runs elsewhere: its calls
        are read again with the directory unknown, in place of those read from the start."""
        for word in getattr(node, "words", None) or []:
            self.substitutions(word, st)
        start, calls, rereads = st.shell.dir, len(self.calls), self.rereads
        once = replace(st, shell=_Shell(start))
        if kind in ("While", "Until"):
            self.conditional(node.condition, [node.body], once)
        else:
            self.branches(once, [node.body])
        if once.shell.dir == start or start is None:
            st.shell.dir = once.shell.dir
            return
        del self.calls[calls:]
        self.rereads = rereads
        st.shell.dir = None
        if kind in ("While", "Until"):
            self.conditional(node.condition, [node.body], st)
        else:
            self.branches(st, [node.body])

    def branches(self, st: _State, bodies: list) -> None:
        """Bodies that may or may not run, each from st's directory: after them it is unknown when one
        moved it."""
        start = st.shell.dir
        for body in bodies:
            if body is None:
                continue
            inner = replace(st, shell=_Shell(start), top=False)
            self.node(body, inner)
            if inner.shell.dir != start:
                st.shell.dir = None

    def deeper(self, read: Callable[[], None]) -> None:
        """Read a script, substitution or function body inside this one, at most MAX_DEPTH deep."""
        if self.depth >= MAX_DEPTH:
            return
        self.depth += 1
        try:
            read()
        finally:
            self.depth -= 1

    def substitutions(self, word, st: _State) -> None:
        """The $(...), backtick and <(...) commands in word, each in a copy of the shell."""
        for part in word.parts or []:
            if type(part).__name__ in ("CommandSubstitution", "ProcessSubstitution") and part.command is not None:
                inner = replace(st, shell=_Shell(st.shell.dir))
                self.deeper(lambda: self.node(part.command, inner))

    def script(self, text: str, at: Optional[str], stdin: Stdin) -> None:
        """A script given to a shell or eval, read in the directory the call runs in."""
        try:
            nodes = parse_source(text)
        except Unparsable:
            return
        st = _State(_Shell(at), stdin=stdin)

        def walk() -> None:
            for chain in _chains(nodes):
                self.chain(chain, st)
        self.deeper(walk)

    def command(self, node, st: _State) -> None:
        values = {n: text for n, (at, text) in self.known.items() if at < self.pos} if st.top else {}
        targets = [r.target for r in node.redirects or [] if type(r).__name__ == "Redirect"]
        for word in list(node.words) + targets:  # bash runs them before the command
            self.substitutions(word, st)
        lead = 0
        while lead < len(node.words) and ASSIGNMENT.match(node.words[lead].value):
            lead += 1  # NAME=value before the command, as written: "a=b" quoted is a command name
        words = [unquote(word, self.home, values) for word in node.words[lead:]]
        self.simple(words, self.stdin(node.redirects, st, values), st)

    def simple(self, words: List[Word], stdin: Stdin, st: _State) -> None:
        """One simple command: the wrappers removed (Go's simple()), then what its name does."""
        at, i, ext, fed = st.shell.dir, 0, False, False
        while i < len(words) and words[i][1]:
            name = os.path.basename(words[i][0]).lower()
            if name not in WRAPPERS:
                break
            by_path = "/" in words[i][0]
            if name == "env":
                ext = True
                i, at = self.env(words, i + 1, at)
                if i < 0:
                    return  # env -S splits a script: not read
            elif name == "sudo":
                ext = True
                i, at = self.options(words, i + 1, SUDO_VALUE_OPTS, at, ("-D", "--chdir"))
                while i < len(words) and ASSIGNMENT.match(words[i][0]):
                    i += 1
            elif name == "timeout":
                ext = True
                i = self.options(words, i + 1, ("-s", "-k", "--signal", "--kill-after"), at)[0] + 1
            elif name == "nice":
                ext = True
                i = self.options(words, i + 1, ("-n", "--adjustment"), at)[0]
            elif name == "xargs":
                ext = fed = True
                i = self.xargs(words, i + 1)
            else:  # time, command and builtin run a builtin in this shell; by path they are programs
                ext = ext or by_path or name in ("nohup", "exec")
                i = self.options(words, i + 1, ("-f", "-o", "-a"), at)[0]
        if i >= len(words) or not words[i][1]:
            return  # nothing runs, or a command whose name is not exact: not read
        words = words[i:]
        argv, exact = [w[0] for w in words], [w[1] for w in words]
        name = os.path.basename(argv[0]).lower()
        if fed:
            stdin = Stdin("inexact")  # xargs runs it: no stdin the reader can know
        if name in ("cd", "pushd", "popd"):
            if not ext and "/" not in argv[0] and argv[0] == argv[0].lower():  # only the builtin moves it
                self.chdir(name, words[1:], st)
            return
        if name == "git":
            at = self.git_dir(words, at)
        self.calls.append(Call(argv=argv, exact=exact, dir=at, stdin=stdin))
        if fed:
            return  # a script or function xargs runs is not read
        if name in SHELLS:
            found = _shell_script(argv[1:])
            if found is not None and exact[found[0] + 1]:
                self.script(found[1], at, stdin)
        elif name == "eval" and len(argv) > 1 and all(exact[1:]):
            self.script(" ".join(argv[1:]), at, stdin)
        fn = self.funcs.get(argv[0])
        if fn is not None:
            self.call_function(fn, stdin, st)

    def call_function(self, fn: _Func, stdin: Stdin, st: _State) -> None:
        """A call of a function: its body read again with the call's stdin source, or from a directory
        other than the one it was read in. A body that moves the directory leaves the caller's unknown."""
        here = st.shell.dir
        if (stdin.kind != "none" or here is None or here != fn.dir) and self.rereads < MAX_REREADS:
            self.rereads += 1
            inner = _State(_Shell(here), stdin=stdin)
            self.deeper(lambda: self.node(fn.body, inner))
            fn.moved = fn.moved or inner.shell.dir != here
        if fn.moved:
            st.shell.dir = None

    def env(self, words: List[Word], i: int, at: Optional[str]) -> Tuple[int, Optional[str]]:
        """env's assignments and options from i: the index of its command, and its directory; -1 for -S."""
        while i < len(words):
            t, ok = words[i]
            if "=" in t and not t.startswith("-") and (ok or ASSIGNMENT.match(t)):
                i += 1
            elif not ok:
                break
            elif t.startswith("-S") or t.startswith("--split-string"):
                return -1, at
            elif t in ("-C", "--chdir") and i + 1 < len(words):
                at = _resolve(at, words[i + 1])
                i += 2
            elif t.startswith("--chdir="):
                at = _resolve(at, (t[len("--chdir="):], ok))
                i += 1
            elif t in ("-u", "--unset", "-P") and i + 1 < len(words):
                i += 2
            elif t.startswith("-"):
                i += 1
            else:
                break
        return i, at

    @staticmethod
    def options(words: List[Word], i: int, with_value: Sequence[str], at: Optional[str],
                dir_opts: Sequence[str] = ()) -> Tuple[int, Optional[str]]:
        """A wrapper's options from i: the index after them, and the directory a dir_opt names."""
        while i < len(words) and words[i][1]:
            t = words[i][0]
            if t in dir_opts and i + 1 < len(words):
                at = _resolve(at, words[i + 1])
                i += 2
            elif t in with_value and i + 1 < len(words):
                i += 2
            elif t.startswith("-") and t != "-":
                i += 1
            else:
                break
        return i, at

    @staticmethod
    def xargs(words: List[Word], i: int) -> int:
        """xargs' options from i; the words holding its placeholder become not exact."""
        repl = ""
        while i < len(words) and words[i][1]:
            t = words[i][0]
            if t in ("-I", "-J") and i + 1 < len(words):
                repl = words[i + 1][0]
                i += 2
            elif t in ("-i", "--replace"):
                repl, i = "{}", i + 1
            elif t.startswith(("-I", "-J", "-i", "--replace=")):
                repl, i = t[len("--replace="):] if t.startswith("--") else t[2:], i + 1
            elif t in XARGS_VALUE_OPTS and i + 1 < len(words):
                i += 2
            elif t.startswith("-") and t != "-":
                i += 1
            else:
                break
        if repl:
            for j in range(i, len(words)):
                if repl in words[j][0]:
                    words[j] = (words[j][0], False)
        return i

    def chdir(self, name: str, args: List[Word], st: _State) -> None:
        """The cd builtin moves the shell; pushd and popd leave it unknown."""
        if name != "cd":
            st.shell.dir = None
            return
        while args and len(args[0][0]) >= 2 and args[0][0].startswith("-"):  # -L, -P, -e, -@, --
            done = args[0][0] == "--"
            args = args[1:]
            if done:
                break
        if not args:
            st.shell.dir = self.home or None
        elif args[0][0] == "-":
            st.shell.dir = None
        else:
            st.shell.dir = _resolve(st.shell.dir, args[0])

    @staticmethod
    def git_dir(words: List[Word], at: Optional[str]) -> Optional[str]:
        """The directory git runs in: each -C among its global options moves it."""
        i = 1
        while i < len(words) and words[i][0].startswith("-"):
            t = words[i][0]
            if t not in GIT_VALUE_OPTS:
                i += 1
                continue
            if i + 1 >= len(words):
                break
            if t == "-C":
                at = _resolve(at, words[i + 1])
            i += 2
        return at

    def stdin(self, redirects, st: _State, values: Dict[str, str] = {}) -> Stdin:
        """A call's or compound's stdin: its own last heredoc, here-string or `< file`; else what an
        enclosing redirect feeds; else, on the right of a pipe, not exact; else nothing."""
        own = None
        for r in redirects or []:
            kind = type(r).__name__
            if kind == "HereDoc" and r.fd in (-1, 0):
                body, ok = heredoc_text(r)
                own = Stdin("exact", text=body) if ok else Stdin("inexact")
            elif kind == "Redirect":
                fd, op = _split_fd(r.op)
                if fd not in ("", "0"):
                    continue
                if op == "<<<":
                    text, ok = unquote(r.target, self.home, values)
                    own = Stdin("exact", text=text + "\n") if ok else Stdin("inexact")
                elif op == "<" and not r.target.value.startswith("&"):  # <&3 and <&- copy or close
                    path, ok = unquote(r.target, self.home, values)
                    if ok and st.shell.dir is not None and not path.startswith("~/"):
                        path = os.path.join(st.shell.dir, path)  # bash opens it here; relative when that is unknown
                    own = Stdin("file", path=os.path.normpath(path) if ok and os.path.isabs(path) else path,
                                path_exact=ok)
        if own is not None:
            return own
        if st.stdin.kind != "none":
            return st.stdin
        return Stdin("inexact") if st.piped else Stdin()


def _resolve(at: Optional[str], word: Word) -> Optional[str]:
    """The directory a word names from at; None when it cannot be worked out."""
    text, ok = word
    if not ok or text.startswith("~"):
        return None
    if os.path.isabs(text):
        return os.path.normpath(text)
    return None if at is None else os.path.normpath(os.path.join(at, text))


def _shell_script(args: List[str]) -> Optional[Tuple[int, str]]:
    """The script a shell's -c gives (the first operand after its options: bash -c -x 'cmd'), as (its index
    in args, its text); None when the shell reads a file or stdin. Go's shellScript."""
    inline = False
    i = 0
    while i < len(args):
        a = args[i]
        if a.startswith("--command="):
            return i, a[len("--command="):]
        if a == "--command":
            return (i + 1, args[i + 1]) if i + 1 < len(args) else None
        if a in ("--version", "--help") or (a == "-" and not inline):
            return None
        if a == "--":
            i += 1
            break
        if a in ("--rcfile", "--init-file", "-o", "+o", "-O", "+O"):
            i += 2
            continue
        if a.startswith("--") or (len(a) > 1 and a[0] == "+"):
            i += 1
            continue
        if a.startswith("-") and len(a) > 1:
            if "c" in a:
                inline = True
            elif "s" in a and not inline:
                return None
            i += 1
            continue
        break
    return (i, args[i]) if inline and i < len(args) else None


def _split_fd(op: str) -> Tuple[str, str]:
    """Parable's redirect op with its fd in front ("0<") -> ("0", "<")."""
    i = 0
    while i < len(op) and op[i].isdigit():
        i += 1
    return op[:i], op[i:]


def _known_variables(chains: List[Chain], home: str) -> Dict[str, Tuple[int, str]]:
    """The spec's Variables: each variable the command sets exactly once, by a top-level statement that is
    only NAME=<exact word>, and that nothing else may set; with that statement's position and its text."""
    found: Dict[str, Tuple[int, str]] = {}
    pos = 0
    for chain in chains:
        for node in chain[0]:
            pos += 1
            if _is_top(chain) and type(node).__name__ == "Command" and len(node.words) == 1 and not node.redirects:
                m = ASSIGNMENT.match(node.words[0].value)
                if m and not m.group(2) and not m.group(0).endswith("+="):
                    value = SimpleNamespace(value=node.words[0].value[m.end():], parts=node.words[0].parts)
                    text, ok = unquote(value, home, {})
                    if ok:
                        found[m.group(1)] = (pos, text)
    sets: Dict[str, int] = {}
    barred: Set[str] = set()
    for node in _all_nodes([n for chain in chains for n in chain[0]]):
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
    while words and ASSIGNMENT.match(words[0].value):
        name = ASSIGNMENT.match(words[0].value).group(1)
        if name != "IFS" or len(words) == 1:  # IFS= read ...: for that command only
            sets[name] = sets.get(name, 0) + 1
        words = words[1:]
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


DECLARERS = ("export", "local", "declare", "typeset", "readonly", "unset")
NAME_AT_START = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)(\[[^]]*\])?(\+?=|$)", re.S)
VALUE_OPTS = {"read": ("-d", "-n", "-N", "-p", "-t", "-u", "-i"),
              "mapfile": ("-d", "-n", "-O", "-s", "-u", "-C", "-c"),
              "readarray": ("-d", "-n", "-O", "-s", "-u", "-C", "-c")}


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
