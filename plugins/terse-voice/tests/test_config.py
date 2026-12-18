from __future__ import annotations

import unittest

from tests.support import claude_dir, repo, run_check

BAD = {
    "rules an object": '{"rules": {}}',
    "a rule with no match": '{"rules": [{"commitSubject": "type-scope"}]}',
    "a conventional subject": '{"rules": [{"match": [{"host": "gitlab.example.com"}], "commitSubject": "conventional"}]}',
    "a prose that is text": '{"rules": [{"match": [{"host": "gitlab.example.com"}], "prTemplate": {"prose": "Description"}}]}',
    "not JSON": "rules: yes",
}


class TestABadConfigFile(unittest.TestCase):
    def test_the_defaults_still_check_and_one_line_names_the_file(self):
        for name, bad in BAD.items():
            with self.subTest(name):
                code, out, err = run_check("commit", "Add the export", repo(self), claude_dir(self, bad))
                self.assertEqual((code, out), (0, "ok\n"))
                self.assertEqual(len(err.splitlines()), 1)
                self.assertIn("terse-voice.json", err)
                self.assertNotIn("Traceback", err)

    def test_the_exit_code_is_still_the_checks(self):
        code, out, err = run_check("commit", "feat: x\n\n" + "word " * 60, repo(self), claude_dir(self, BAD["not JSON"]))
        self.assertEqual(code, 1)
        self.assertIn("body is 60 words", out)
        self.assertEqual(len(err.splitlines()), 1)

    def test_a_config_that_is_a_directory_is_one_line_too(self):
        claude = claude_dir(self)
        (claude / "terse-voice.json").mkdir()
        code, out, err = run_check("commit", "Add the export", repo(self), claude)
        self.assertEqual((code, out), (0, "ok\n"))
        self.assertEqual(len(err.splitlines()), 1)
        self.assertIn("terse-voice.json", err)


if __name__ == "__main__":
    unittest.main()
