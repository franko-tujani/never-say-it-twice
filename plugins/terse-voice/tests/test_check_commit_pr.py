from __future__ import annotations

import json
import unittest

from tests.support import claude_dir, repo, run_check, words
from tests.test_check_text import CheckTextCase

MATCH = [{"host": "gitlab.example.com", "pathPrefix": "team/"}]
TYPE_SCOPE = '{"rules": [{"match": [{"host": "gitlab.example.com", "pathPrefix": "team/"}], "commitSubject": "type-scope"}]}'


def rule_file(**rule) -> str:
    return json.dumps({"rules": [dict(match=MATCH, **rule)]})


KEY_PREFIX = rule_file(commitSubject="key-prefix")
NO_SHAPE = rule_file()
TEMPLATE = rule_file(prTemplate={"prose": ["Description", "Changes"], "steps": ["Test guide"]})

# the headings of the merge request template: Description and Changes are prose, Test guide is steps
TEMPLATE_BODY = """Work on #101

# Description:

%s

# Changes:

- %s

# Test guide:

<!-- How a reviewer can verify this change. Optional, the test-guide AI skill can write it for you. -->

**Preconditions:** a user with the right.

1. Open the page.
   Expected: %s

# General Checklist:

- [x] I added unit tests for my code changes.
- [ ] I have tested the changes locally and they are working as expected.
- [ ] I rebased this MR on the latest dev branch
"""


class CommitPRCase(CheckTextCase):
    def check(self, kind: str, text: str, config=None):
        """The problem lines of `check` run in a repository the config's rule matches."""
        code, out, err = run_check(kind, text, repo(self), claude_dir(self, config))
        self.assertEqual(err, "")
        if out == "ok\n":
            self.assertEqual(code, 0)
            return []
        self.assertEqual(code, 1, out)
        lines = out.splitlines()
        self.assertEqual(lines[-1], "%d problem(s)" % (len(lines) - 1))
        return [l[2:] for l in lines[:-1]]


class TestLimitsPerKind(CommitPRCase):
    def test_a_pr_is_ok_at_120_words_and_over_at_121(self):
        self.assertEqual(self.check("pr", words(120)), [])
        p = self.check("pr", words(121))
        self.assertEqual(len(p), 1)
        self.assertIn("max", p[0])

    def test_a_commit_body_is_ok_at_50_words_and_over_at_51(self):
        self.assertEqual(self.check("commit", "feat: x\n\n" + words(50)), [])
        p = self.check("commit", "feat: x\n\n" + words(51))
        self.assertEqual(len(p), 1)
        self.assertIn("max", p[0])


class TestCommitSubjectLengthAndTrailers(CommitPRCase):
    def test_a_subject_over_72_chars_is_named(self):
        long = "feat: " + "a" * 67
        self.assertHas(self.check("commit", long), "subject is 73 chars, max 72")

    def test_a_subject_of_72_chars_is_ok(self):
        self.assertEqual(self.check("commit", ("feat: " + "a" * 67)[:72]), [])

    def test_a_sign_off_is_not_counted(self):
        self.assertEqual(self.check("commit", "fix: x\n\nWhy.\n\nSigned-off-by: A B <a@example.com>"), [])


class TestCommitSubjectShapes(CommitPRCase):
    def test_the_subject_shapes(self):
        for config, subject, ok in [
            (TYPE_SCOPE, "feat(#12): add x", True),
            (TYPE_SCOPE, "fix: add x", True),
            (TYPE_SCOPE, "feat(api)!: add x", True),
            (TYPE_SCOPE, "add x", False),
            (TYPE_SCOPE, "Feat(#12): add x", False),
            (TYPE_SCOPE, "feat(#12):add x", False),
            (TYPE_SCOPE, "Merge branch 'a' into b", True),
            (TYPE_SCOPE, 'Revert "feat: x"', True),
            (TYPE_SCOPE, "fixup! feat: x", True),
            (KEY_PREFIX, "PROJ-1: add x", True),
            (KEY_PREFIX, "feat(#12): add x", False),
            (KEY_PREFIX, "PROJ-1 add x", False),
            (NO_SHAPE, "add x", True),
            (None, "add x", True),
        ]:
            with self.subTest(config=config, subject=subject):
                self.assertEqual(self.check("commit", subject, config) == [], ok)

    def test_the_message_names_the_shape(self):
        self.assertHas(self.check("commit", "add x", TYPE_SCOPE), "type(scope): what")
        self.assertHas(self.check("commit", "add x", KEY_PREFIX), "KEY-1: what")

    def test_a_subject_shape_comes_from_the_rule_of_the_repository(self):
        claude = claude_dir(self, TYPE_SCOPE)
        code, out, _ = run_check("commit", "Add the export", repo(self), claude)
        self.assertIn("subject must read `type(scope): what`", out)
        other = repo(self, "git@github.com:someone/else.git")
        self.assertEqual(run_check("commit", "Add the export", other, claude)[:2], (0, "ok\n"))

    def test_no_config_file_means_no_shape(self):
        self.assertEqual(run_check("commit", "Add the export", repo(self), claude_dir(self))[:2], (0, "ok\n"))

    def test_the_first_rule_that_fits_wins(self):
        both = json.dumps({"rules": [
            {"match": MATCH, "commitSubject": "key-prefix"},
            {"match": MATCH, "commitSubject": "type-scope"}]})
        self.assertEqual(self.check("commit", "PROJ-1: add x", both), [])
        self.assertHas(self.check("commit", "feat: add x", both), "KEY-1: what")

    def test_a_repository_without_origin_gets_no_shape(self):
        code, out, _ = run_check("commit", "Add the export", repo(self, None), claude_dir(self, TYPE_SCOPE))
        self.assertEqual((code, out), (0, "ok\n"))

    def test_a_wiki_repository_fits_no_rule(self):
        wiki = repo(self, "git@gitlab.example.com:team/app.wiki.git")
        self.assertEqual(run_check("commit", "Add the export", wiki, claude_dir(self, TYPE_SCOPE))[:2], (0, "ok\n"))


class TestPRBody(CommitPRCase):
    def test_report_sections_and_headings(self):
        p = self.check("pr", "link\n\n## Summary\nx")
        self.assertHas(p, "report-style sections (summary)")
        self.assertHas(p, "markdown headings")

    def test_a_bold_section(self):
        self.assertHas(self.check("pr", "**Testing**\nran it"), "report-style sections (testing)")

    def test_a_table(self):
        self.assertHas(self.check("pr", "| a | b |\n| --- | --- |"), "table")

    def test_a_run_of_blank_lines_is_checked_in_time(self):  # the table pattern is linear, as Go's RE2 is
        text = "x" + "\n" * 3000 + "y"
        self.assertEqual(run_check("pr", text, repo(self), claude_dir(self), timeout=5)[:2], (0, "ok\n"))

    def test_more_than_two_notes_bullets(self):
        self.assertHas(self.check("pr", "x\n\n**Notes**\n- a\n- b\n- c\n"), "more than 2 Notes bullets")

    def test_two_notes_bullets_and_rules_suggestions_pass(self):
        text = "x\n\n**Notes**\n- a\n- b\n\n**Suggested .rules additions**\n- c\n- d\n- e"
        self.assertEqual(self.check("pr", text), [])

    def test_link_and_spec_lines_are_not_counted(self):
        text = "PROJ-1\nhttps://example.com/x\nspec: docs/a.md\n[PROJ-1]: https://example.com\n" + words(120)
        self.assertEqual(self.check("pr", text), [])

    def test_rules_suggestions_are_not_counted(self):
        text = words(100) + "\n**Suggested .rules additions**\n" + words(100)
        self.assertEqual(self.check("pr", text), [])


class TestPRTemplate(CommitPRCase):
    def test_a_short_description_in_the_template_passes(self):
        body = TEMPLATE_BODY % ("The export is named after the project.", "the writer fills headers", "it shows")
        self.assertEqual(self.check("pr", body, TEMPLATE), [])

    def test_without_the_template_option_the_headings_still_fail(self):
        body = TEMPLATE_BODY % ("The export is named after the project.", "the writer fills headers", "it shows")
        self.assertHas(self.check("pr", body), "markdown headings")

    def test_description_and_changes_count_together(self):
        long = TEMPLATE_BODY % (words(80), words(50), "it shows")
        self.assertHas(self.check("pr", long, TEMPLATE), "133 words, max 120")

    def test_a_heading_inside_a_prose_section_fails(self):
        inner = TEMPLATE_BODY % ("x\n\n## Summary\ny", "z", "it shows")
        p = self.check("pr", inner, TEMPLATE)
        self.assertHas(p, "report-style sections (summary)")
        self.assertHas(p, "markdown headings")

    def test_ai_phrasing_in_a_prose_section_fails(self):
        tell = TEMPLATE_BODY % ("A robust fix.", "z", "it shows")
        self.assertHas(self.check("pr", tell, TEMPLATE), "stock AI phrasing: robust")

    def test_phrasing_in_the_test_guide_fails(self):
        tell = TEMPLATE_BODY % ("x", "y", "a seamless page — done")
        p = self.check("pr", tell, TEMPLATE)
        self.assertHas(p, "stock AI phrasing: seamless")
        self.assertHas(p, "em/en dash")

    def test_a_test_guide_over_250_words_fails(self):
        long = TEMPLATE_BODY % ("x", "y", words(250))
        p = self.check("pr", long, TEMPLATE)
        self.assertHas(p, "test guide is 2")
        self.assertHas(p, "max 250")

    def test_a_body_without_the_templates_headings_is_checked_as_any_pr(self):
        self.assertHas(self.check("pr", "link\n\n## Summary\nx", TEMPLATE), "markdown headings")


if __name__ == "__main__":
    unittest.main()
