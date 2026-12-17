"""The hook picks each commit's and pr's rule from terse-voice.json: by an exact -R or --repo, else by the
origin of the call's directory; the defaults when neither can be had. A bad file is a warning, never a
refusal of its own.

Ports Go's TestVoiceFollowsRepoFlag and the type-scope row of TestVoiceChecksCommitMessages. Go checks only
in a scope; here every post is checked, and the rule decides only the subject shape and the PR template.
"""
from __future__ import annotations

import json
import unittest

from tests.support import Answer, bash, claude_dir, repo, temp_dir, words
from tests.test_check_commit_pr import TEMPLATE, TEMPLATE_BODY, TYPE_SCOPE

ALLOWED = (0, None, "")
SHAPE = "subject must read `type(scope): what`"
HEADINGS = "markdown headings in a PR body"
BODY = TEMPLATE_BODY % ("x", "y", "it shows")  # passes with the template rule, has headings without it


def body_file(folder) -> str:
    path = folder / "body.md"
    path.write_text(BODY, encoding="utf-8")
    return str(path)


class Case(unittest.TestCase):
    def assertAllowed(self, a: Answer, what: str = "") -> None:
        self.assertEqual((a.code, a.deny, a.stderr), ALLOWED, what)

    def assertRefused(self, a: Answer, why: str, what: str = "") -> None:
        self.assertEqual((a.code, a.stderr), (0, ""), what)
        self.assertIn(why, a.deny or "", what)


class TestTheCallsRepository(Case):
    def test_the_type_scope_shape(self):  # Go's TestVoiceChecksCommitMessages, the shape row
        r, claude = repo(self), claude_dir(self, TYPE_SCOPE)
        self.assertAllowed(bash("git commit -m 'fix(#101): x'", r, claude))
        a = bash("git commit -m '#101 add x'", r, claude)
        self.assertTrue((a.deny or "").startswith("terse-voice:"), a.deny)
        self.assertIn("type(scope): what", a.deny)

    def test_the_rule_of_the_calls_repository_shapes_the_subject(self):
        r, elsewhere, claude = repo(self), temp_dir(self), claude_dir(self, TYPE_SCOPE)
        (r / "sub").mkdir()
        for cmd in ("git -C %s commit -m 'Add the export'" % r, "cd %s && git commit -m 'Add the export'" % r,
                    "cd %s/sub && git commit -m 'Add the export'" % r,
                    "bash -c 'cd %s && git commit -m \"Add the export\"'" % r):
            with self.subTest(cmd):
                self.assertRefused(bash(cmd, elsewhere, claude), SHAPE)
        self.assertAllowed(bash("git commit -m 'Add the export'", elsewhere, claude))
        other = repo(self, origin="https://gitlab.example.com/other/app.git")
        self.assertAllowed(bash("git commit -m 'Add the export'", other, claude))
        self.assertAllowed(bash("git -C %s commit -m 'Add the export'" % other, r, claude))

    def test_the_rule_of_the_calls_repository_shapes_the_pr(self):
        r, elsewhere, claude = repo(self), temp_dir(self), claude_dir(self, TEMPLATE)
        cmd = "glab mr create --description-file %s" % body_file(elsewhere)
        self.assertAllowed(bash(cmd, r, claude))
        self.assertRefused(bash(cmd, elsewhere, claude), HEADINGS)
        self.assertAllowed(bash("cd %s && %s" % (r, cmd), elsewhere, claude))

    def test_an_unknown_directory_is_the_defaults(self):
        r, claude = repo(self), claude_dir(self, TYPE_SCOPE)
        for cmd in ("cd \"$X\" && git commit -m 'Add the export'",
                    "if true; then cd /; fi; git commit -m 'Add the export'"):
            with self.subTest(cmd):
                self.assertAllowed(bash(cmd, r, claude))

    def test_no_repository_no_origin_no_git_are_the_defaults(self):  # review focus 4
        for cwd, path in ((temp_dir(self), None), (repo(self, origin=None), None), (repo(self), "/nonexistent")):
            a = bash("git commit -m 'Add the export'", cwd, claude_dir(self, TYPE_SCOPE), path=path)
            self.assertEqual((a.code, a.deny, a.stderr), (0, None, ""))


class TestVoiceFollowsRepoFlag(Case):
    """Go's TestVoiceFollowsRepoFlag. Go checks a post only when -R names a repository in a scope; here
    every post is checked, so the twins show the rule: a templated body passes only when -R picks the
    template's rule, and a body with headings is refused under the defaults."""

    def test_a_repo_flag_picks_the_rule(self):
        claude = claude_dir(self, TEMPLATE)
        for cwd in (temp_dir(self), repo(self, origin="git@gitlab.example.com:other/app.git")):
            f = body_file(cwd)
            for flag in ("-R team/app", "--repo team/app", "--repo=team/app", "-Rteam/app",
                         "-R gitlab.example.com/team/app", "-R https://gitlab.example.com/team/app.git",
                         "-R GITLAB.example.com/team/app"):
                for prog in ("gh pr create %s --body-file %s", "glab mr create %s --description-file %s"):
                    cmd = prog % (flag, f)
                    with self.subTest(cmd):
                        self.assertAllowed(bash(cmd, cwd, claude), cmd)
            for flag in ("-R team/app", "-R gitlab.example.com/team/app"):
                self.assertAllowed(bash("cd %s && gh pr create %s --body-file %s" % (cwd, flag, f), cwd, claude))

    def test_a_repo_flag_outside_every_rule_is_the_defaults(self):
        r, claude = repo(self), claude_dir(self, TEMPLATE)  # r's origin fits the rule; -R does not
        f = body_file(r)
        for flag in ("-R elsewhere/thing", "-R github.com/team/app", '-R "$REPO"', "--repo"):
            cmd = "gh pr create --body-file %s %s" % (f, flag)
            with self.subTest(cmd):
                self.assertRefused(bash(cmd, r, claude), HEADINGS)
        self.assertAllowed(bash("gh pr create --body-file %s" % f, r, claude))

    def test_a_comment_is_checked_whatever_the_repository(self):
        claude, long = claude_dir(self, TEMPLATE), words(100)
        for cwd in (temp_dir(self), repo(self)):
            self.assertRefused(bash('gh pr comment 5 -R team/app -b "%s"' % long, cwd, claude), "[comment] 100 words")
            a = bash('glab issue note 12 -R team/app -m "%s"' % long, cwd, claude)
            self.assertRefused(a, "[comment] 100 words")
            self.assertAllowed(bash('gh pr comment 5 -R team/app -b "done"', cwd, claude))
            self.assertAllowed(bash('gh pr comment 5 -R "$REPO" -b done', cwd, claude))


class TestABadConfigFile(Case):
    def test_a_bad_config_file_warns_when_the_post_passes(self):  # review focus 3
        a = bash("git commit -m 'fix: x'", repo(self), claude_dir(self, "{"))
        self.assertEqual((a.code, a.deny), (1, None))
        self.assertIn("terse-voice.json", a.stderr)

    def test_a_bad_config_file_rides_on_the_refusal(self):
        a = bash('git commit -m "fix: x" -m "%s"' % words(51), repo(self), claude_dir(self, "{"))
        self.assertEqual(a.code, 0)
        self.assertIn("51 words", a.deny)
        self.assertIn("terse-voice.json", a.deny)

    def test_a_wrong_shape_is_one_line_and_the_defaults_check(self):  # review focus 3
        r = repo(self)
        for config in ('{"rules": {}}', '{"rules": [{"commitSubject": "type-scope"}]}',
                       json.dumps({"rules": [{"match": [{"host": "gitlab.example.com", "pathPrefix": "team/"}],
                                              "commitSubject": "conventional"}]})):
            with self.subTest(config):
                a = bash("git commit -m 'Add the export'", r, claude_dir(self, config))
                self.assertEqual((a.code, a.deny), (1, None))
                self.assertEqual(len(a.stderr.splitlines()), 1)
                self.assertTrue(a.stderr.startswith("terse-voice: terse-voice.json: "), a.stderr)
                a = bash("git commit -m 'Add the export' -m '%s'" % words(51), r, claude_dir(self, config))
                self.assertIn("[commit] body is 51 words", a.deny or "")
                self.assertNotIn(SHAPE, a.deny or "")
                self.assertIn("(terse-voice.json: ", a.deny or "")

    def test_a_command_with_no_commit_or_pr_never_reads_the_file(self):
        r, claude = repo(self), claude_dir(self, "{")
        self.assertAllowed(bash("glab mr note 5 -m done", r, claude))
        self.assertAllowed(bash("glab issue create --description done", r, claude))
        a = bash('glab mr note 5 -m "%s"' % words(91), r, claude)
        self.assertRefused(a, "[comment] 91 words")
        self.assertNotIn("terse-voice.json", a.deny)


if __name__ == "__main__":
    unittest.main()
