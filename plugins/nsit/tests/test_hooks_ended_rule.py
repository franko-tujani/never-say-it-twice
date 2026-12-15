from __future__ import annotations

import unittest

from tests import support

ENDED_BLOCK = """---
paths: ["src/checkout/**"]
breaks-if: { edit: ["src/checkout/**"], run: ["npm run e2e*"] }
until: { date: 2020-01-01 }
broken: 0
block: true
---
Leave the checkout page alone until the redesign ships.
Why: the redesign rewrites it.
"""
ENDED_REMINDER = """---
commands: ["git commit*"]
until: { date: 2020-01-01 }
broken: 0
block: false
---
Run the formatter before committing.
Why: CI was red for a week.
"""


class EndedRuleTest(unittest.TestCase):
    """A rule whose `until` is met does nothing any more; session start lists it for deletion."""

    def setUp(self):
        self.project = support.make_project(self, {
            ".claude/rules/checkout-freeze.md": ENDED_BLOCK,
            ".claude/learned/format-first.md": ENDED_REMINDER,
            "src/checkout/page.ts": "x"})
        self.data = support.temp_dir(self)

    def hook(self, event, tool, tool_input):
        payload = {"session_id": "s1", "hook_event_name": event, "tool_name": tool,
                   "tool_input": tool_input, "cwd": str(self.project)}
        code, out, err = support.run_hook(event, payload, self.project, self.data)
        self.assertEqual(code, 0, err)
        return out

    def test_no_deny_no_count_no_reminder(self):
        edit = {"file_path": str(self.project / "src/checkout/page.ts"), "old_string": "x", "new_string": "y"}
        self.assertIsNone(self.hook("PreToolUse", "Edit", edit))
        self.assertIsNone(self.hook("PostToolUse", "Edit", edit))
        self.assertIsNone(self.hook("PreToolUse", "Bash", {"command": "npm run e2e"}))
        self.assertIsNone(self.hook("PreToolUse", "Bash", {"command": "git commit -m x"}))
        rule = (self.project / ".claude/rules/checkout-freeze.md").read_text(encoding="utf-8")
        self.assertIn("broken: 0", rule)

    def test_session_start_still_lists_it(self):
        payload = {"session_id": "s1", "hook_event_name": "SessionStart", "source": "startup",
                   "cwd": str(self.project)}
        code, out, err = support.run_hook("SessionStart", payload, self.project, self.data)
        self.assertEqual(code, 0, err)
        self.assertIn("checkout-freeze", out["hookSpecificOutput"]["additionalContext"])


if __name__ == "__main__":
    unittest.main()
