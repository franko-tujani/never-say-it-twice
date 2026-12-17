"""A Bash command -> the calls it makes: each simple command's words, whether each is exact, the directory
it runs in and its stdin.

The walk follows the spec's "Reading a command": cd and git -C, the wrappers, bash -c and eval scripts,
substitutions, functions and compound commands with their redirects, and the variables set to plain text
(worked out in variables.py).
It ports what Go's shell/parse.go and wrappers.go keep for voice, narrower where the spec says so.

Parable (vendor/parable.py) is imported here only, inside parse_source, so a command that names no posting
program never loads it. The walk dispatches on node class names for the same reason.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field, replace
from typing import Callable, Dict, List, Optional, Sequence, Set, Tuple

from voicelib.posts import GIT_VALUE_OPTS
from voicelib.variables import ASSIGNMENT, WRAPPERS, known_variables
from voicelib.words import heredoc_text, unquote

MAX_DEPTH = 5  # scripts, substitutions and function calls read inside each other
MAX_REREADS = 32  # function bodies read again where they are called, per command
MOVERS = ("cd", "pushd", "popd")
SHELLS = ("bash", "sh", "zsh", "dash", "ksh")
SUDO_VALUE_OPTS = ("-u", "-g", "-h", "-p", "-C", "-r", "-t", "-U", "-T", "--user", "--group", "--host",
                   "--prompt", "--close-from", "--role", "--type", "--other-user", "--command-timeout")
XARGS_VALUE_OPTS = ("-n", "-L", "-P", "-s", "-E", "-d", "-a", "-R", "-S")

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


class ReadLimit(Exception):
    """The reader ran out of a budget (depth, re-reads): it cannot say what the command posts. The message
    holds no text of the command."""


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
    walker = _Walker(home, known_variables([(n, _is_top(c)) for c in chains for n in c[0]], home))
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


Context = Tuple[Optional[str], str, str, str, bool]  # a directory and a stdin source


def _context(here: Optional[str], stdin: Stdin) -> Context:
    return here, stdin.kind, stdin.text, stdin.path, stdin.path_exact


@dataclass
class _Func:
    name: str
    body: object
    read_in: Set[Context]  # the directories and stdin sources its body was read with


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
            self.funcs[node.name] = _Func(node.name, node.body, {_context(st.shell.dir, self.stdin([], st))})
            self.node(node.body, replace(st, shell=_Shell(st.shell.dir), top=False))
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
        """A loop, read once. When its condition or body may move the directory, a later pass runs
        elsewhere, so it is read from an unknown directory: only an absolute cd makes it known again."""
        for word in getattr(node, "words", None) or []:
            self.substitutions(word, st)
        condition = getattr(node, "condition", None)
        if self.moves(node.body) or (condition is not None and self.moves(condition)):
            st.shell.dir = None
        if condition is not None:
            self.conditional(condition, [node.body], st)
        else:
            self.branches(st, [node.body])

    def moves(self, node, explored: Optional[Set[str]] = None, local: Optional[Dict[str, list]] = None) -> bool:
        """Whether node may move this shell's directory: a cd, pushd or popd builtin it runs here (not in a
        subshell, a pipe or the background), an eval whose script does or cannot be read, a command whose
        name is not exact, or a call of a function that does, known or defined in node. Commands are named
        as the walk names them. Each function is looked at once per question."""
        explored = set() if explored is None else explored
        local = _functions_in(node) if local is None else local
        kind = type(node).__name__
        if kind == "Command":
            words = self.words(node, {})
            i, _, ext, fed = self.unwrap(list(words), None)
            if i < 0 or i >= len(words) or fed:
                return False  # nothing runs here, or a program xargs runs
            if not words[i][1]:
                return True  # cannot tell
            argv0, args = words[i][0], words[i + 1:]
            name = os.path.basename(argv0).lower()
            if name in MOVERS:
                return _builtin(argv0, ext)
            if name == "eval" and args:
                if not all(ok for _, ok in args):
                    return True
                try:
                    nodes = parse_source(" ".join(t for t, _ in args))
                except Unparsable:
                    return False
                return any(self.moves(n, explored, local) for n in nodes)
            bodies = local.get(argv0, []) + ([self.funcs[argv0].body] if argv0 in self.funcs else [])
            if not bodies or argv0 in explored:
                return False
            explored.add(argv0)
            return any(self.moves(b, explored, {**local, **_functions_in(b)}) for b in bodies)
        if kind == "List":
            return any(self.moves(n, explored, local) for chain in _chains([node]) if chain[2] != "&"
                       for n in chain[0])
        if kind in ("Negation", "Time"):
            return self.moves(node.pipeline, explored, local)
        if kind == "Case":
            return any(p.body is not None and self.moves(p.body, explored, local) for p in node.patterns)
        if kind in ("Subshell", "Function", "Pipeline", "Coproc"):
            return False  # runs apart, or is only defined
        return any(getattr(node, a, None) is not None and self.moves(getattr(node, a), explored, local)
                   for a in ("condition", "then_body", "else_body", "body"))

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
            raise ReadLimit("the command is nested too deeply to read")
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

    def script(self, text: str, st: _State) -> None:
        """A script given to a shell (in a child's state) or to eval (in this shell's)."""
        try:
            nodes = parse_source(text)
        except Unparsable:
            return

        def walk() -> None:
            for chain in _chains(nodes):
                self.chain(chain, st)
        self.deeper(walk)

    def command(self, node, st: _State) -> None:
        values = {n: text for n, (at, text) in self.known.items() if at < self.pos} if st.top else {}
        targets = [r.target for r in node.redirects or [] if type(r).__name__ == "Redirect"]
        for word in list(node.words) + targets:  # bash runs them before the command
            self.substitutions(word, st)
        self.simple(self.words(node, values), self.stdin(node.redirects, st, values), st)

    def words(self, node, values: Dict[str, str]) -> List[Word]:
        """A simple command's words after its NAME=value words, as written ("a=b" quoted is a command)."""
        lead = 0
        while lead < len(node.words) and ASSIGNMENT.match(node.words[lead].value):
            lead += 1
        return [unquote(word, self.home, values) for word in node.words[lead:]]

    def unwrap(self, words: List[Word], at: Optional[str]) -> Tuple[int, Optional[str], bool, bool]:
        """The wrappers removed, as Go's simple() does: the index of the command's name (-1 for env -S,
        which splits a script that is not read), its directory, whether a program runs it, and whether
        xargs does."""
        i, ext, fed = 0, False, False
        while i < len(words) and words[i][1]:
            name = os.path.basename(words[i][0]).lower()
            if name not in WRAPPERS:
                break
            by_path = "/" in words[i][0]
            if name == "env":
                ext = True
                i, at = self.env(words, i + 1, at)
                if i < 0:
                    break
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
        return i, at, ext, fed

    def simple(self, words: List[Word], stdin: Stdin, st: _State) -> None:
        """One simple command: the wrappers removed, then what its name does."""
        i, at, ext, fed = self.unwrap(words, st.shell.dir)
        if i < 0 or i >= len(words) or not words[i][1]:
            return  # nothing runs, or a command whose name is not exact: not read
        words = words[i:]
        argv, exact = [w[0] for w in words], [w[1] for w in words]
        name = os.path.basename(argv[0]).lower()
        if fed:
            stdin = Stdin("inexact")  # xargs runs it: no stdin the reader can know
        if name in MOVERS:
            if _builtin(argv[0], ext):  # only the builtin moves it
                self.chdir(name, words[1:], st)
            return
        if name == "git":
            at = self.git_dir(words, at)
        self.calls.append(Call(argv=argv, exact=exact, dir=at, stdin=stdin))
        if fed:
            return  # a script or function xargs runs is not read
        if name in SHELLS:  # a child: it moves nothing here
            found = _shell_script(argv[1:])
            if found is not None and exact[found[0] + 1]:
                self.script(found[1], _State(_Shell(at), stdin=stdin))
        elif name == "eval" and len(argv) > 1:  # runs in this shell: its cd moves it
            if all(exact[1:]):
                self.script(" ".join(argv[1:]), replace(st, stdin=stdin, piped=False, top=False))
            else:
                st.shell.dir = None  # not read, and it may move the shell
        fn = self.funcs.get(argv[0])
        if fn is not None:
            self.call_function(fn, stdin, st)

    def call_function(self, fn: _Func, stdin: Stdin, st: _State) -> None:
        """A call of a function: its body read again with the call's stdin source, or from a directory
        other than the one it was read in. A body that moves the directory leaves the caller's unknown."""
        here = st.shell.dir
        context = _context(here, stdin)
        if context not in fn.read_in:  # once per directory and stdin source
            if self.rereads >= MAX_REREADS:
                raise ReadLimit("the command calls its functions in too many places to read")
            self.rereads += 1
            fn.read_in.add(context)
            inner = _State(_Shell(here), stdin=stdin)
            self.deeper(lambda: self.node(fn.body, inner))
        if self.moves(fn.body, {fn.name}):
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


def _builtin(argv0: str, ext: bool) -> bool:
    """Whether a command word names a shell builtin: written bare and in lower case, not run by a program."""
    return not ext and "/" not in argv0 and argv0 == argv0.lower()


def _functions_in(node) -> Dict[str, list]:
    """The functions defined anywhere under node: name -> bodies."""
    out: Dict[str, list] = {}
    stack = [node]
    while stack:
        n = stack.pop()
        if type(n).__name__ == "Function":
            out.setdefault(n.name, []).append(n.body)
        for value in vars(n).values():
            if isinstance(value, list):
                stack.extend(v for v in value if hasattr(v, "kind"))
            elif hasattr(value, "kind"):
                stack.append(value)
    return out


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
