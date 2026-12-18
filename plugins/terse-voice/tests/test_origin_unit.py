"""parse_origin and the -R lookup: one of the few unit tests, since the forms are many."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from voicelib.check import Rule  # noqa: E402
from voicelib.config import origin_of, parse_origin, rule_for_origin, rule_for_repo  # noqa: E402
from tests.support import temp_dir  # noqa: E402

RULE = Rule(commit_subject="type-scope")
RULES = [([("gitlab.example.com", "team/")], RULE)]


class TestParseOrigin(unittest.TestCase):
    def test_the_forms(self):
        for url in [
            "git@gitlab.example.com:group/app.git",
            "ssh://git@gitlab.example.com:2222/group/app.git",
            "https://user@Gitlab.Example.com/group/app/",
            "https://user:p@ss@GitLab.Example.com/group/app.git",
            "https://gitlab.example.com/group/app",
            "git@GITLAB.example.com:group/app.git",
            "gitlab.example.com:group/app.git",
        ]:
            self.assertEqual(parse_origin(url), ("gitlab.example.com", "group/app"), url)

    def test_no_host_or_no_path(self):
        for url in ["https://host", "nothing", "", "https://host/", ":group/app"]:
            self.assertIsNone(parse_origin(url), url)


class TestRuleForOrigin(unittest.TestCase):
    def test_the_host_in_any_case_and_the_path_prefix(self):
        self.assertIs(rule_for_origin(RULES, "git@GitLab.Example.com:team/app.git"), RULE)
        self.assertIsNone(rule_for_origin(RULES, "git@gitlab.example.com:other/app.git"))
        self.assertIsNone(rule_for_origin(RULES, "git@github.com:team/app.git"))

    def test_a_wiki_fits_no_rule(self):
        self.assertIsNone(rule_for_origin(RULES, "git@gitlab.example.com:team/app.wiki.git"))


class TestRuleForRepo(unittest.TestCase):
    def test_the_forms_of_an_r_value(self):
        self.assertIs(rule_for_repo(RULES, "team/app"), RULE)
        self.assertIs(rule_for_repo(RULES, "gitlab.example.com/team/app"), RULE)
        self.assertIs(rule_for_repo(RULES, "https://gitlab.example.com/team/app.git"), RULE)

    def test_a_host_that_does_not_fit_or_a_path_that_does_not(self):
        self.assertIsNone(rule_for_repo(RULES, "github.com/team/app"))
        self.assertIsNone(rule_for_repo(RULES, "other/app"))


class TestOriginOf(unittest.TestCase):
    def test_a_missing_directory_and_a_missing_git_are_none(self):
        self.assertIsNone(origin_of(str(temp_dir(self) / "gone")))
        old = os.environ["PATH"]
        os.environ["PATH"] = str(temp_dir(self))
        try:
            self.assertIsNone(origin_of(str(temp_dir(self))))
        finally:
            os.environ["PATH"] = old


if __name__ == "__main__":
    unittest.main()
