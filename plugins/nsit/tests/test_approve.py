from __future__ import annotations

import unittest

from tests.support import NSIT, temp_dir
from nsitlib.approve import own_call, shell_words

RUN = 'python3 "%s" ' % NSIT


class ShellWordsTest(unittest.TestCase):
    def test_plain_quoting_is_read(self):
        self.assertEqual(shell_words("a 'b c' \"d e\" f'g'"), ["a", "b c", "d e", "fg"])
        self.assertEqual(shell_words("--text 'Don'\\''t call `toISOString()`'"), ["--text", "Don't call `toISOString()`"])
        self.assertEqual(shell_words("--paths 'src/**'"), ["--paths", "src/**"])

    def test_anything_a_shell_acts_on_is_refused(self):
        for command in ["a; b", "a && b", "a | b", "a > f", "a < f", "a & ", "$(a)", "`a`", '"$(a)"', '"`a`"', '"$HOME"',
                        "a\nb", "a \\\n b", "a *", "a ?", "a [bc]", "~/a", "a {b,c}", "a # c", "!a", "(a)", "'unclosed",
                        '"back\\slash"', "a\\ b", "A=1 a",
                        "a\rb", "a\x0bb", "a\x0cb", "a 'b\nc'", 'a "b\nc"', "a\x00b", "a 'b\x00'", "a\x1bb", "a\xa0b",
                        "a b", "=a b", "a ^b", '"!a"', "a $'b'", 'a $"b"', "a 'b' \\", "a \"b",
                        "''=ls", '""=ls']:
            self.assertIsNone(shell_words(command), repr(command))

    def test_tabs_and_spaces_separate_words(self):
        self.assertEqual(shell_words("a \t b\t'c\td'"), ["a", "b", "c\td"])


class OwnCallTest(unittest.TestCase):
    def call(self, rest, script=NSIT):
        return own_call(RUN + rest, script)

    def test_keep_and_drop_are_read(self):
        call = self.call("keep --text 'Don'\\''t call `x()`' --why 'w' --paths 'src/**' --paths 'lib/**' --block")
        self.assertEqual((call.verb, call.slug), ("keep", None))
        self.assertEqual(call.opts["paths"], ["src/**", "lib/**"])
        self.assertIn("Don't call `x()`", call.values())
        self.assertEqual(self.call("keep --slug checkout-freeze --block").slug, "checkout-freeze")
        self.assertEqual((self.call("drop checkout-freeze").verb, self.call("drop checkout-freeze").slug),
                         ("drop", "checkout-freeze"))
        for rest in ("broke checkout-freeze", "list", "until-check merged redesign"):
            self.assertIsNotNone(self.call(rest), rest)

    def test_values_hold_every_word_the_secret_check_needs(self):
        self.assertEqual(self.call("drop a-b").values(), ["a-b"])
        self.assertEqual(self.call("until-check merged feat/x").values(), ["merged", "feat/x"])
        self.assertEqual(sorted(self.call("keep --slug s --why w --paths p --paths q --global").values()),
                         ["p", "q", "s", "w"])

    def test_not_ours(self):
        for rest in ["keep --text 'T' --why 'w'; rm -rf x", "keep --text \"$(cat .env)\" --why 'w'", "keep --nope x",
                     "keep stray --text 'T'", "drop a b", "drop ../x", "drop", "frobnicate", "list extra",
                     "until-check merged 'a b; c'", "",
                     "drop ''", "broke ''", "list ''", "keep --text '' --why w", "until-check merged ''",
                     "keep --text ''=ls --why w", "keep --text= --why w", "keep --text='' --why w",
                     "keep --text t --why w --paths=", "keep --slug= --block", "keep --slug s --paths=''",
                     "keep --slug Bad_Slug --block", "keep --slug '' --block", "drop Capital", "broke sub/dir",
                     "until-check when x", "until-check merged " + "a" * 201, "keep --text 'a\nb' --why w",
                     "keep --text 'a\x00b' --why w", "list\x0b", "list\nlist"]:
            self.assertIsNone(self.call(rest), repr(rest))
        self.assertIsNone(own_call("python3 /tmp/other/nsit.py list", NSIT))
        self.assertIsNone(own_call("python %s list" % NSIT, NSIT))
        self.assertIsNone(own_call("cd /tmp && " + RUN + "list", NSIT))
        self.assertIsNone(own_call("PYTHONPATH=x " + RUN + "list", NSIT))
        self.assertIsNone(own_call("python3 -c 'x' list", NSIT))
        self.assertIsNone(own_call("python3 -m nsit list", NSIT))
        self.assertIsNone(own_call("/usr/bin/python3 '%s' list" % NSIT, NSIT))
        self.assertIsNone(own_call("python3", NSIT))

    def test_a_relative_script_path_is_not_ours(self):
        self.assertIsNone(own_call("python3 scripts/nsit.py list", NSIT.parent.parent))
        self.assertIsNone(own_call("python3 nsit.py list", NSIT))

    def test_a_link_to_the_script_is_ours(self):
        link = temp_dir(self) / "nsit.py"
        link.symlink_to(NSIT)
        self.assertIsNotNone(own_call('python3 "%s" list' % link, NSIT))

    def test_a_path_with_dot_dot_is_not_ours(self):
        self.assertIsNone(own_call('python3 "%s/nsitlib/../nsit.py" list' % NSIT.parent, NSIT))
