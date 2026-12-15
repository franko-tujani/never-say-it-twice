from __future__ import annotations

import unittest

from tests import support

E2E_PATH = ".claude/learned/e2e-headless.md"
E2E = """---
commands: ["npm run e2e*"]
---
Run e2e tests headless.
Why: CI has no display.
"""
UNTIL_PATH = ".claude/learned/old-api.md"
UNTIL = """---
commands: ["curl *legacy*"]
until: { when: "the new API ships" }
---
Call the legacy endpoint with the v1 header.
"""
BLOCKED_PATH = ".claude/rules/pnpm.md"
BLOCKED = """---
commands: ["npm install*"]
breaks-if: { run: ["npm install*"] }
block: true
---
Use pnpm, not npm.
Why: the lockfile is pnpm's.
"""


class RemindersTest(unittest.TestCase):
    def setUp(self):
        self.project = support.make_project(
            self, {E2E_PATH: E2E, UNTIL_PATH: UNTIL, BLOCKED_PATH: BLOCKED})
        self.data = support.temp_dir(self)

    def bash(self, command, session="s1"):
        payload = {"session_id": session, "hook_event_name": "PreToolUse", "tool_name": "Bash",
                   "tool_input": {"command": command}, "cwd": str(self.project)}
        code, out, err = support.run_hook("PreToolUse", payload, self.project, self.data)
        self.assertEqual(code, 0, err)
        return out

    def test_a_learned_rule_holds_its_command_once(self):
        # Claude Code never loads .claude/learned/, and context added to a command arrives with the command
        # already running: so the first matching command is held, with the rule, and the retry goes through
        out = self.bash("npm run e2e -- --grep cart")["hookSpecificOutput"]
        self.assertEqual(out["permissionDecision"], "deny")
        text = out["permissionDecisionReason"]
        self.assertIn("before this command", text)
        self.assertIn(E2E_PATH, text)
        self.assertIn("Run e2e tests headless.", text)
        self.assertIn("run the command again", text)
        self.assertIsNone(self.bash("npm run e2e -- --grep cart --headless"))

    def test_a_loaded_rule_only_adds_its_reminder(self):
        (self.project / ".claude/rules/lockfile.md").write_text(
            "---\ncommands: [\"npm ci*\"]\n---\nCommit the lockfile with it.\n", encoding="utf-8")
        out = self.bash("npm ci")["hookSpecificOutput"]
        self.assertNotIn("permissionDecision", out)
        self.assertIn("Commit the lockfile with it.", out["additionalContext"])

    def test_reminder_once_per_session(self):
        self.assertIsNotNone(self.bash("npm run e2e"))
        self.assertIsNone(self.bash("npm run e2e"))
        self.assertIsNotNone(self.bash("npm run e2e", session="s2"))

    def test_no_reminder_elsewhere(self):
        self.assertIsNone(self.bash("npm run build"))

    def test_until_when_is_shown(self):
        out = self.bash("curl https://x/legacy/items")
        self.assertIn("holds until: the new API ships", out["hookSpecificOutput"]["permissionDecisionReason"])

    def test_denied_command_keeps_reminder_for_later(self):
        out = self.bash("npm install")
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertEqual(self.data.joinpath("sessions").exists(), False)


if __name__ == "__main__":
    unittest.main()
