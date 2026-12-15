"""One Parable word as the program gets it: its text with the quoting removed, and whether that is exact.

A word is exact when it is made only of literal text, single quotes, double quotes, $'...' and backslashes,
a leading ~ or ~/, and $HOME or ${HOME}. Anything else (a substitution, a variable, arithmetic, $"...", an
unquoted glob or brace expansion) makes it not exact, and its text is then its source. Ports what Go's
shell/words.go keeps for voice; globs and brace expansions are not exact here, as the spec says.
"""
from __future__ import annotations

from typing import List, Mapping, Optional, Tuple

NAME_START = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_"
NAME_CHARS = NAME_START + "0123456789"
# what may follow $ to make an expansion; any other $ is a literal dollar
EXPANSION_START = NAME_CHARS + "{([@*#?$!-"
SPLIT_CHARS = " \t\n*?["  # unquoted, a value holding one of these may become other words
SIMPLE_ESCAPES = {"a": "\a", "b": "\b", "e": "\x1b", "E": "\x1b", "f": "\f", "n": "\n", "r": "\r", "t": "\t",
                  "v": "\v", "\\": "\\", "'": "'", '"': '"', "?": "?"}
HEX = "0123456789abcdefABCDEF"


class _NotExact(Exception):
    pass


def unquote(word, home: str, values: Mapping[str, str]) -> Tuple[str, bool]:
    """A Parable Word -> (text, exact). Not exact: text is word.value. `values` holds known variables
    (Task 5; not read yet)."""
    src = word.value
    try:
        return _Reader(src, home).text(), True
    except _NotExact:
        return src, False


class _Reader:
    def __init__(self, src: str, home: str):
        self.s, self.home, self.i = src, home, 0
        self.out: List[str] = []
        self.braces: List[bool] = []  # per unquoted { still open: whether a , or .. came after it

    def text(self) -> str:
        s = self.s
        if self.home and (s == "~" or s.startswith("~/")):
            self.out.append(self.home)
            self.i = 1
        while self.i < len(s):
            c = s[self.i]
            if c == "'":
                self._single()
            elif c == '"':
                self.i += 1
                self._double()
            elif c == "\\":
                self._unquoted_backslash()
            elif c == "$":
                self._dollar(quoted=False)
            elif c in "`*?[(<>":  # a substitution, a glob, an extglob or a process substitution
                raise _NotExact
            elif c in "{,.}":
                self._brace(c)
            else:
                self.out.append(c)
                self.i += 1
        return "".join(self.out)

    def _single(self) -> None:
        end = self.s.find("'", self.i + 1)
        if end < 0:
            raise _NotExact
        self.out.append(self.s[self.i + 1:end])
        self.i = end + 1

    def _double(self) -> None:
        """From just after an opening double quote to just after its closing one."""
        s = self.s
        while self.i < len(s):
            c = s[self.i]
            if c == '"':
                self.i += 1
                return
            if c == "\\" and self.i + 1 < len(s) and s[self.i + 1] in '$`"\\\n':
                if s[self.i + 1] != "\n":
                    self.out.append(s[self.i + 1])
                self.i += 2
            elif c == "`":
                raise _NotExact
            elif c == "$":
                self._dollar(quoted=True)
            else:
                self.out.append(c)
                self.i += 1
        raise _NotExact  # unterminated: Parable would not have given the word

    def _unquoted_backslash(self) -> None:
        s = self.s
        if self.i + 1 >= len(s):
            self.out.append("\\")
            self.i += 1
            return
        if s[self.i + 1] != "\n":
            self.out.append(s[self.i + 1])
        self.i += 2

    def _dollar(self, quoted: bool) -> None:
        s, i = self.s, self.i
        nxt = s[i + 1] if i + 1 < len(s) else ""
        if not quoted and nxt == "'":
            self.i += 2
            self.out.append(self._ansi_c())
            return
        if nxt == "" or (nxt not in EXPANSION_START and (quoted or nxt != '"')):
            self.out.append("$")  # a literal dollar
            self.i += 1
            return
        name = self._plain_param()
        if name != "HOME" or not self.home:
            raise _NotExact
        if not quoted and any(ch in SPLIT_CHARS for ch in self.home):
            raise _NotExact
        self.out.append(self.home)

    def _plain_param(self) -> Optional[str]:
        """$NAME or ${NAME} at self.i: the name, with self.i past it; None for anything else."""
        s, i = self.s, self.i + 1
        braced = s[i] == "{"
        if braced:
            i += 1
        j = i
        if j < len(s) and s[j] in NAME_START:
            while j < len(s) and s[j] in NAME_CHARS:
                j += 1
        if j == i:
            return None
        if braced:
            if j >= len(s) or s[j] != "}":
                return None
            self.i = j + 1
        else:
            self.i = j
        return s[i:j]

    def _ansi_c(self) -> str:
        """The body of $'...' from self.i (just after the opening quote), escapes decoded as bash does."""
        s, out = self.s, []
        while self.i < len(s):
            c = s[self.i]
            if c == "'":
                self.i += 1
                return "".join(out)
            if c != "\\" or self.i + 1 >= len(s):
                out.append(c)
                self.i += 1
                continue
            e = s[self.i + 1]
            self.i += 2
            if e in SIMPLE_ESCAPES:
                out.append(SIMPLE_ESCAPES[e])
            elif e in "01234567":
                out.append(self._code(e, "01234567", 2, 8, byte=True))
            elif e in "xuU":
                width = {"x": 2, "u": 4, "U": 8}[e]
                if self.i < len(s) and s[self.i] in HEX:
                    out.append(self._code("", HEX, width, 16, byte=e == "x"))
                else:
                    out.append("\\" + e)
            elif e == "c" and self.i < len(s):
                ch = s[self.i]
                self.i += 1
                out.append("\x7f" if ch == "?" else chr(ord(ch.upper()) & 0x1F))
            else:
                out.append("\\" + e)
        raise _NotExact

    def _code(self, first: str, digits: str, more: int, base: int, byte: bool) -> str:
        """A numeric escape. Bash ends the text at a NUL, and writes \\ooo and \\xHH as one byte, which
        past ASCII is no character: neither is read exactly, nor is a code that is no character."""
        s, j = self.s, self.i
        while j < len(s) and j - self.i < more and s[j] in digits:
            j += 1
        n = int(first + s[self.i:j], base)
        self.i = j
        if n == 0 or (byte and n > 0x7F) or n > 0x10FFFF or 0xD800 <= n <= 0xDFFF:
            raise _NotExact
        return chr(n)

    def _brace(self, c: str) -> None:
        """Unquoted { , . }: a brace expansion ({a,b}, {1..3}) makes the word not exact; {a} is text."""
        if c == "{":
            self.braces.append(False)
        elif c == "," and self.braces:
            self.braces[-1] = True
        elif c == "." and self.braces and self.s.startswith("..", self.i):
            self.braces[-1] = True
        elif c == "}" and self.braces:
            if self.braces.pop():
                raise _NotExact
        self.out.append(c)
        self.i += 1
