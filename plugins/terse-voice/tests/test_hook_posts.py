"""The hook on plain posting commands: which commands post, what text each flag gives, and the refusals."""
from __future__ import annotations

import unittest

from tests.support import bash, claude_dir, repo, temp_dir, words

REFUSAL = ("terse-voice: this reads verbose or AI-generated. Rewrite it per the terse-voice skill, show the new "
           "draft, then post. Problems: ")


class TestTheRefusal(unittest.TestCase):
    def test_a_post_is_checked_with_no_config_and_no_repository(self):
        claude = claude_dir(self)
        a = bash('git commit -m "fix: x" -m "%s"' % words(51), temp_dir(self), claude)
        self.assertEqual(a.code, 0)
        self.assertTrue(a.deny.startswith(REFUSAL), a.deny)
        self.assertIn("[commit] body is 51 words, max 50", a.deny)
        self.assertIn('ask them to run "! touch %s", then retry.' % (claude / ".terse-skip"), a.deny)

    def test_a_clean_post_prints_nothing(self):
        a = bash("git commit -m 'fix: stop retrying capture calls'", repo(self), claude_dir(self))
        self.assertEqual((a.code, a.deny, a.stderr), (0, None, ""))

    def test_text_built_at_run_time_is_refused(self):
        a = bash('git commit -m "$(cat notes.txt)"', repo(self), claude_dir(self))
        self.assertIn('the text "$(cat notes.txt)" is built at run time; blocking to be safe. '
                      "Put it in a file or a quoted heredoc.", a.deny)

    def test_problems_of_every_post_are_joined_and_labelled(self):
        cmd = 'git commit -m "fix: x" -m "%s" && glab mr note 5 -m "%s"' % (words(51), words(91))
        a = bash(cmd, repo(self), claude_dir(self))
        self.assertIn("Problems: [commit] body is 51 words, max 50; keep only the why, in a line or two; "
                      "[comment] 91 words, max 90. Only if the user explicitly said", a.deny)


class TestHookBlocksLongGlabNote(unittest.TestCase):
    def test_a_long_note_is_refused_and_a_short_one_allowed(self):
        r, claude = repo(self), claude_dir(self)
        a = bash('glab issue note 12 -m "%s"' % words(100), r, claude)
        self.assertTrue(a.deny.startswith("terse-voice:"))
        self.assertIn("[comment] 100 words, max 90", a.deny)
        a = bash('glab issue note 12 -m "done and in QA"', r, claude)
        self.assertEqual((a.code, a.deny, a.stderr), (0, None, ""))


class TestEachPostingCommand(unittest.TestCase):
    """Go's TestVoiceChecksEachPostingCommand, widened to every text-flag row of the spec's table. Go's
    last case (acli in a GitLab repository is not checked) is reversed: every post is checked everywhere."""

    ROWS = (
        ("gh pr create --title t --body", "pr"),
        ("gh pr edit 5 -b", "pr"),
        ("gh pr comment 5 --body", "comment"),
        ("gh issue comment 5 -b", "comment"),
        ("glab mr create --assignee me --description", "pr"),
        ("glab mr update 5 -d", "pr"),
        ("glab mr note draft create 5 -m", "comment"),
        ("glab mr note draft update 5 --message", "comment"),
        ("glab mr note update 5 -m", "comment"),
        ("glab mr note create 5 -m", "comment"),
        ("glab mr note 5 -m", "comment"),
        ("glab issue create --description", "description"),
        ("glab issue update 3 --description", "description"),
        ("glab issue note create 3 -m", "comment"),
        ("glab issue note 3 -m", "comment"),
        ("acli jira workitem comment create --body", "comment"),
        ("acli jira workitem comment update --body", "comment"),
        ("acli jira workitem create --description", "description"),
        ("acli jira workitem edit --description", "description"),
    )

    def test_each_is_refused_when_long(self):
        r, long = repo(self), words(200)
        for prefix, kind in self.ROWS:
            with self.subTest(prefix):
                a = bash('%s "%s"' % (prefix, long), r, claude_dir(self))
                self.assertEqual(a.code, 0)
                self.assertTrue(a.deny.startswith(REFUSAL), a.deny)
                self.assertIn("[%s] 200 words" % kind, a.deny)

    def test_a_program_is_matched_by_its_base_name(self):
        a = bash('/usr/local/bin/glab issue note 3 -m "%s"' % words(100), repo(self), claude_dir(self))
        self.assertIn("[comment] 100 words, max 90", a.deny)

    def test_a_program_in_upper_case_is_read(self):  # macOS runs GIT as git
        r = repo(self)
        a = bash('GIT commit -m "fix: x" -m "%s"' % words(51), r, claude_dir(self))
        self.assertIn("[commit] body is 51 words, max 50", a.deny or "")
        a = bash('/usr/local/bin/GLAB issue note 12 -m "%s"' % words(91), r, claude_dir(self))
        self.assertIn("[comment] 91 words, max 90", a.deny or "")

    def test_note_subcommands_that_post_nothing_are_not_read_as_notes(self):
        for prefix in ("glab mr note list 5", "glab mr note resolve 5", "glab mr note reopen 5",
                       "glab mr note delete 5", "glab mr note draft publish 5", "glab mr note draft list"):
            with self.subTest(prefix):
                a = bash('%s -m "%s"' % (prefix, words(100)), repo(self), claude_dir(self))
                self.assertEqual((a.code, a.deny, a.stderr), (0, None, ""))


class TestVoiceChecksCommitMessages(unittest.TestCase):
    def test_commit_messages(self):
        r, claude = repo(self), claude_dir(self)
        a = bash("git commit -m 'fix(#101): x'", r, claude)
        self.assertEqual((a.code, a.deny, a.stderr), (0, None, ""))
        a = bash("git commit -m 'fix(#101): x\n\n%s'" % words(100), r, claude)
        self.assertIn("[commit] body is 100 words", a.deny)
        a = bash("git commit --amend --no-edit", r, claude)
        self.assertEqual((a.code, a.deny, a.stderr), (0, None, ""))


class TestExtractInlineFlags(unittest.TestCase):
    """Go's TestExtractInlineFlags through the hook: each form with a text over the limit, so the refusal
    shows the kind and how many words were read."""

    def test_the_flag_forms(self):
        r = repo(self)
        long, body = words(100), "fix: x\n\n" + words(51)
        escaped = "\\ ".join(["word"] * 121)  # one unquoted word, its spaces escaped
        rows = (
            ('glab issue note 12 -m "%s"' % long, "[comment] 100 words, max 90"),
            ('glab issue note 12 -m"%s"' % long, "[comment] 100 words, max 90"),
            ("glab mr create --description='%s' -t x" % words(121), "[pr] 121 words, max 120"),
            ("glab mr create -d %s" % escaped, "[pr] 121 words, max 120"),
            ('gh pr create --title t --body "%s"' % words(121), "[pr] 121 words, max 120"),
            ('acli jira workitem create --description "%s" --x y' % words(121),
             "[description] 121 words, max 120"),
            ('git commit -m "%s"' % body, "[commit] body is 51 words, max 50"),
            ('git commit -am "%s"' % body, "[commit] body is 51 words, max 50"),
            ('git -C %s commit --message="%s"' % (r, body), "[commit] body is 51 words, max 50"),
            ('git commit -m "fix: x" -m "%s"' % words(51), "[commit] body is 51 words, max 50"),
            ('cd %s && glab issue note 3 -m "%s" && echo done' % (r, long), "[comment] 100 words, max 90"),
        )
        for cmd, want in rows:
            with self.subTest(cmd[:40]):
                a = bash(cmd, r, claude_dir(self))
                self.assertEqual(a.code, 0)
                self.assertIn(want, a.deny or "")

    def test_the_short_forms_pass(self):
        r = repo(self)
        for cmd in ('glab issue note 12 -m"attached"', "glab mr create -d short", "git commit -m 'feat: x' -m 'why'",
                    "git -C %s commit --message=feat:y" % r):
            with self.subTest(cmd):
                a = bash(cmd, r, claude_dir(self))
                self.assertEqual((a.code, a.deny, a.stderr), (0, None, ""))


class TestExtractSkipsWhatPostsNothing(unittest.TestCase):
    def test_commands_that_post_nothing_are_allowed(self):
        long = words(100)
        for cmd in ('glab issue list -m "%s"' % long, "git commit --amend --no-edit", "git status",
                    "glab mr create --fill", "gh pr view --body", 'echo glab issue note 1 -m "%s"' % long):
            with self.subTest(cmd[:40]):
                a = bash(cmd, repo(self), claude_dir(self))
                self.assertEqual((a.code, a.deny, a.stderr), (0, None, ""))


if __name__ == "__main__":
    unittest.main()
