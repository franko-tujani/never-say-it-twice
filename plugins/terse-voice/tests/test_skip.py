"""The skip file: one use, ten minutes, its guard and its record. Ports Go's TestSkipFileIsOneUse (without its
Atlassian part)."""
from __future__ import annotations

import json
import os
import stat
import time
import unittest

from tests.support import bash, claude_dir, edit, repo, run_hook, words

LONG = 'glab issue note 12 -m "%s"' % words(91)
REASON = "[comment] 91 words, max 90"


class TestSkipFile(unittest.TestCase):
    def setUp(self):
        self.r = repo(self)
        self.claude = claude_dir(self)
        self.skip = self.claude / ".terse-skip"
        self.log = self.claude / "usage" / "terse-voice.jsonl"

    def records(self):
        return [json.loads(line) for line in self.log.read_text().splitlines()]

    def age(self, seconds):
        os.utime(self.skip, (time.time() - seconds,) * 2)

    def test_a_fresh_skip_file_lets_one_post_through_and_is_recorded(self):
        refused = bash(LONG, self.r, self.claude).deny
        self.assertIn('ask them to run "! touch %s"' % self.skip, refused)
        self.skip.touch()
        a = bash(LONG, self.r, self.claude)
        self.assertEqual((a.code, a.deny, a.stderr), (0, None, ""))
        self.assertFalse(self.skip.exists())
        (rec,) = self.records()
        self.assertEqual((rec["hook"], rec["checks"], rec["session"], rec["reason"]),
                         ("pre-bash", {"terse-voice": "off"}, "s1", REASON))
        self.assertRegex(rec["time"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        self.assertEqual(stat.S_IMODE(os.stat(self.log.parent).st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(os.stat(self.log).st_mode), 0o600)
        self.assertIn("terse-voice:", bash(LONG, self.r, self.claude).deny)  # used up
        self.assertEqual(len(self.records()), 1)

    def test_a_skip_file_eleven_minutes_old_is_deleted_and_ignored(self):
        self.skip.touch()
        self.age(660)
        self.assertIn("terse-voice:", bash(LONG, self.r, self.claude).deny)
        self.assertFalse(self.skip.exists())
        self.assertFalse((self.claude / "usage").exists())

    def test_a_skip_file_one_minute_old_works(self):
        self.skip.touch()
        self.age(60)
        self.assertIsNone(bash(LONG, self.r, self.claude).deny)
        self.assertFalse(self.skip.exists())
        self.assertEqual(len(self.records()), 1)

    def test_a_clean_post_leaves_the_skip_file(self):
        self.skip.touch()
        self.assertIsNone(bash('glab issue note 12 -m "done"', self.r, self.claude).deny)
        self.assertTrue(self.skip.exists())
        self.assertFalse((self.claude / "usage").exists())

    def test_the_skip_file_does_not_help_unreadable_text(self):
        self.skip.touch()
        a = bash('glab issue note 12 -m "$(cat f)"', self.r, self.claude)
        self.assertIn("terse-voice:", a.deny)
        self.assertTrue(self.skip.exists())
        self.assertFalse((self.claude / "usage").exists())

    def test_a_skip_file_that_cannot_be_deleted_refuses(self):
        self.skip.mkdir()
        self.assertIn("terse-voice:", bash(LONG, self.r, self.claude).deny)
        self.assertFalse((self.claude / "usage").exists())

    def test_a_record_that_cannot_be_written_never_stops_the_post(self):
        (self.claude / "usage").write_text("")
        self.skip.touch()
        a = bash(LONG, self.r, self.claude)
        self.assertEqual((a.code, a.deny), (0, None))
        self.assertFalse(self.skip.exists())

    def test_a_used_skip_file_with_a_config_warning_allows_and_warns(self):
        (self.claude / "terse-voice.json").write_text("{not json")
        self.skip.touch()
        a = bash('git commit -m "feat: x" -m "%s"' % words(91), self.r, self.claude)
        self.assertEqual((a.code, a.deny), (1, None))
        self.assertIn("terse-voice", a.stderr)
        self.assertEqual(len(self.records()), 1)

    def test_the_record_has_no_word_of_the_post(self):
        self.skip.touch()
        bash('glab issue note 12 -m "secretword %s"' % words(91), self.r, self.claude)
        self.assertNotIn("secretword", self.log.read_text())

    def test_the_record_joins_every_problem(self):
        self.skip.touch()
        bash('glab issue note 12 -m "%s %s"' % (words(91), "\u2014"), self.r, self.claude)
        (rec,) = self.records()
        self.assertTrue(rec["reason"].startswith("[comment] em/en dash"))
        self.assertTrue(rec["reason"].endswith("; [comment] 91 words, max 90"))


class TestSkipGuard(unittest.TestCase):
    def setUp(self):
        self.r = repo(self)
        self.claude = claude_dir(self)
        self.skip = self.claude / ".terse-skip"

    def test_bash_may_not_name_the_skip_file(self):
        for cmd in ("touch ~/.claude/.terse-skip", "ls -la | grep .TERSE-SKIP", "echo x > '%s'" % self.skip):
            with self.subTest(cmd):
                self.assertEqual(bash(cmd, self.r, self.claude).deny,
                                 'terse-voice: only the person creates the skip file; ask them to run '
                                 '"! touch %s".' % self.skip)
        self.assertFalse(self.skip.exists())

    def test_the_edit_tools_may_not_write_the_skip_file(self):
        link = self.r / "link"
        link.symlink_to(self.skip)
        for tool in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
            for path in (str(self.skip), str(self.skip).upper(), str(link), os.path.relpath(self.skip, self.r)):
                with self.subTest(tool=tool, path=path):
                    self.assertIn("only the person creates the skip file", edit(tool, path, self.r, self.claude).deny)
            self.assertIsNone(edit(tool, str(self.r / "notes.txt"), self.r, self.claude).deny)

    def test_a_symlinked_claude_folder_and_a_skip_symlink_are_guarded(self):
        alias = self.r / "claude-alias"
        alias.symlink_to(self.claude)
        target = self.r / "elsewhere"
        self.skip.symlink_to(target)
        for path in (str(alias / ".terse-skip"), str(target)):
            with self.subTest(path):
                self.assertIn("only the person creates the skip file", edit("Write", path, self.r, self.claude).deny)

    def test_odd_paths_are_allowed_silently(self):
        for tool_input in ({}, {"file_path": 7}, {"file_path": None}, None, "x"):
            with self.subTest(tool_input):
                a = run_hook({"tool_name": "Write", "tool_input": tool_input, "cwd": str(self.r)}, self.claude)
                self.assertEqual((a.code, a.deny, a.stderr), (0, None, ""))


if __name__ == "__main__":
    unittest.main()
