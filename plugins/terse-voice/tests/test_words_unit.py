"""The word unquoter on the odd shapes a word can take: one of the few unit tests, since the shapes are many."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))

from vendor import parable  # noqa: E402
from voicelib.words import unquote  # noqa: E402

HOME = "/Users/u"


def word(src: str):
    """The Parable word for src, as the second word of a command."""
    return parable.parse("echo " + src)[0].words[1]


class TestUnquote(unittest.TestCase):
    def check(self, src: str, want: str, exact: bool, home: str = HOME) -> None:
        self.assertEqual(unquote(word(src), home, {}), (want, exact), src)

    def test_exact_words(self):
        for src, want in (
            ("'a b'", "a b"),
            ('"a \\"b\\" \\$c \\\\ d"', 'a "b" $c \\ d'),
            ('"a \\b"', "a \\b"),  # in double quotes a backslash stays before other characters
            ("a\\ b", "a b"),
            ("$'a\\nb\\t\\x41\\u00e9'", "a\nb\tAé"),
            ("$'it\\'s'", "it's"),
            ("~/x", HOME + "/x"),
            ("~", HOME),
            ("a~b", "a~b"),
            ('"~/x"', "~/x"),
            ("''", ""),
            ("'*.md'", "*.md"),
            ('"{a,b}"', "{a,b}"),
            ("\\*", "*"),
            ("{a}", "{a}"),
            ("$HOME/x", HOME + "/x"),
            ('"${HOME}/x"', HOME + "/x"),
            ('"costs $ 5"', "costs $ 5"),
            ("a'b'\"c\"d", "abcd"),
        ):
            with self.subTest(src):
                self.check(src, want, True)

    def test_words_that_are_not_exact_are_their_source(self):
        for src in ("*.md", "a?", "[ab]", "{a,b}", "{1..3}", "$x", "`date`", "$((1+2))", '$"loc"', "<(ls)",
                    '"$x"', '"a `date`"', "${x:-y}", '"$@"', "$HOME$x", "-m$(cat f)"):
            with self.subTest(src):
                self.check(src, src, False)

    def test_no_home_leaves_the_tilde(self):
        self.check("~/x", "~/x", True, home="")

    def test_an_unquoted_home_with_a_blank_is_not_exact(self):
        self.check("$HOME/x", "$HOME/x", False, home="/Users/u v")
        self.check('"$HOME/x"', "/Users/u v/x", True, home="/Users/u v")


if __name__ == "__main__":
    unittest.main()
