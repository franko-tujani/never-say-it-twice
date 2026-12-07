from __future__ import annotations

import unittest

from tests import support


class FailureLearningTest(unittest.TestCase):
    def setUp(self):
        self.project = support.make_project(self, {"CLAUDE.md": "# Project\n"})
        self.data = support.temp_dir(self)

    def run_event(self, event, command, extra=None):
        payload = {"session_id": "s1", "hook_event_name": event, "tool_name": "Bash",
                   "tool_input": {"command": command}, "cwd": str(self.project)}
        payload.update(extra or {})
        code, out, err = support.run_hook(event, payload, self.project, self.data)
        self.assertEqual(code, 0, err)
        return out

    def fail(self, command):
        return self.run_event("PostToolUseFailure", command, {"error": "boom\nmore"})

    def succeed(self, command):
        return self.run_event("PostToolUse", command, {"tool_response": {"stdout": "ok"}})

    def context_of(self, out):
        return out["hookSpecificOutput"]["additionalContext"]

    def test_first_failure_silent_second_nudges(self):
        self.assertIsNone(self.fail("npm test"))
        self.assertIn("keeps failing", self.context_of(self.fail("npm test")))

    def test_third_failure_does_not_nag(self):
        self.fail("npm test")
        self.fail("npm test")
        self.assertIsNone(self.fail("npm test"))

    def test_fixed_after_failure(self):
        self.fail("npm test")
        text = self.context_of(self.succeed("npm run test:unit"))
        self.assertIn("earlier `npm test` failed", text)
        self.assertIn("npm run test:unit", text)
        self.assertIsNone(self.succeed("npm run test:unit"))

    def test_same_command_passing_resolves_silently(self):
        self.fail("npm test")
        self.assertIsNone(self.succeed("npm test"))
        self.assertIsNone(self.succeed("npm run test:unit"))

    def test_fix_matched_by_last_token(self):
        self.fail("make build")
        text = self.context_of(self.succeed("cargo build"))
        self.assertIn("earlier `make build` failed", text)

    def test_unrelated_success_silent(self):
        self.fail("npm test")
        self.assertIsNone(self.succeed("git status"))


if __name__ == "__main__":
    unittest.main()
