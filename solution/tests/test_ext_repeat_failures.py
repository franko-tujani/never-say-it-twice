from __future__ import annotations

import unittest

from tests import support

RULE = """---
commands: ["make deploy*"]
---
Deploy with the release script.
"""
COMMAND = "make deploy --force"
ERROR = "kaboom-unique-error-line\nsecond line"


class RepeatFailuresTest(unittest.TestCase):
    def setUp(self):
        self.data = support.temp_dir(self)

    def failure(self, project, session, command=COMMAND):
        payload = {"session_id": session, "hook_event_name": "PostToolUseFailure", "tool_name": "Bash",
                   "tool_input": {"command": command}, "cwd": str(project), "error": ERROR}
        code, out, err = support.run_hook("PostToolUseFailure", payload, project, self.data)
        self.assertEqual(code, 0, err)
        return out["hookSpecificOutput"]["additionalContext"] if out else ""

    def test_third_session_gets_the_message_once(self):
        project = support.make_project(self, {"CLAUDE.md": "# Project\n"})
        self.assertNotIn("sessions", self.failure(project, "s1"))
        self.assertNotIn("sessions", self.failure(project, "s2"))
        text = self.failure(project, "s3")
        self.assertIn("`make deploy` has failed in 3 sessions", text)
        self.assertNotIn("keeps failing", text)
        again = self.failure(project, "s3")
        self.assertNotIn("has failed in", again)
        self.assertNotIn("keeps failing", again)
        self.assertNotIn("kaboom", "".join(p.read_text() for p in (self.data / "projects").glob("*.json")))

    def test_failure_fixed_in_each_session_is_not_counted(self):
        project = support.make_project(self, {"CLAUDE.md": "# Project\n"})
        for session in ("s1", "s2", "s3"):
            self.assertNotIn("has failed in", self.failure(project, session))
            payload = {"session_id": session, "hook_event_name": "PostToolUse", "tool_name": "Bash",
                       "tool_input": {"command": COMMAND}, "cwd": str(project)}
            code, out, err = support.run_hook("PostToolUse", payload, project, self.data)
            self.assertEqual((code, out), (0, None), err)

    def test_another_script_passing_does_not_clear_the_count(self):
        project = support.make_project(self, {"CLAUDE.md": "# Project\n"})
        texts = []
        for session in ("s1", "s2", "s3"):
            texts.append(self.failure(project, session, "bun run test"))
            payload = {"session_id": session, "hook_event_name": "PostToolUse", "tool_name": "Bash",
                       "tool_input": {"command": "bun run check"}, "cwd": str(project)}
            code, _, err = support.run_hook("PostToolUse", payload, project, self.data)
            self.assertEqual(code, 0, err)
        self.assertIn("`bun run test` has failed in 3 sessions", texts[-1])

    def test_runner_script_rule_adds_nothing(self):
        rule = '---\ncommands: ["bun run test*"]\n---\nRun the suite with the dev shell on.\n'
        project = support.make_project(self, {"CLAUDE.md": "# Project\n", ".claude/learned/tests.md": rule})
        for session in ("s1", "s2", "s3"):
            self.assertNotIn("sessions", self.failure(project, session, "bun run test"))

    def test_matching_rule_adds_nothing(self):
        project = support.make_project(self, {"CLAUDE.md": "# Project\n", ".claude/learned/deploy.md": RULE})
        for session in ("s1", "s2", "s3"):
            self.assertNotIn("sessions", self.failure(project, session))


if __name__ == "__main__":
    unittest.main()
