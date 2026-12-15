from __future__ import annotations

import subprocess
import unittest

from tests import support

RULE = """---
paths: ["src/checkout/**"]
commands: ["npm run e2e*"]
breaks-if: { edit: ["src/checkout/**"] }
until: { merged: "redesign" }
said-by: Franko
said-on: 2026-12-04
broken: 0
block: false
---
Leave the checkout page alone until the redesign branch is merged.
Why: the redesign rewrites it; edits now mean merge conflicts.
"""
RULE_PATH = ".claude/rules/checkout-freeze.md"

PNPM = """---
breaks-if: { run: ["npm install*"] }
block: true
---
Use pnpm, not npm.
Why: the lockfile is pnpm's.
"""


class BreaksTest(unittest.TestCase):
    def setUp(self):
        self.project = support.make_project(self, {RULE_PATH: RULE, "src/checkout/page.ts": "x"})
        self.data = support.temp_dir(self)
        # the branch the rule waits for exists and has work of its own, so the rule is live
        for args in (["checkout", "-q", "-b", "redesign"],
                     ["-c", "commit.gpgsign=false", "commit", "-q", "--allow-empty", "-m", "redesign work"],
                     ["checkout", "-q", "main"]):
            subprocess.run(["git", *args], cwd=str(self.project), check=True, capture_output=True)

    def hook(self, event, tool, tool_input):
        payload = {"session_id": "s1", "hook_event_name": event, "tool_name": tool,
                   "tool_input": tool_input, "cwd": str(self.project)}
        code, out, err = support.run_hook(event, payload, self.project, self.data)
        self.assertEqual(code, 0, err)
        return out

    def edit(self, event, rel):
        return self.hook(event, "Edit", {"file_path": str(self.project / rel),
                                         "old_string": "a", "new_string": "b"})

    def rule_text(self):
        return (self.project / RULE_PATH).read_text(encoding="utf-8")

    def test_edit_in_scope_counts_break(self):
        out = self.edit("PostToolUse", "src/checkout/page.ts")
        self.assertIn("broke rule checkout-freeze", out["hookSpecificOutput"]["additionalContext"])
        self.assertIn("broken: 1", self.rule_text())

    def test_second_break_proposes_block(self):
        first = self.edit("PostToolUse", "src/checkout/page.ts")
        self.assertNotIn("turning this rule into a block", first["hookSpecificOutput"]["additionalContext"])
        second = self.edit("PostToolUse", "src/checkout/page.ts")
        self.assertIn("turning this rule into a block", second["hookSpecificOutput"]["additionalContext"])

    def test_blocked_rule_denies(self):
        (self.project / RULE_PATH).write_text(RULE.replace("block: false", "block: true"), encoding="utf-8")
        out = self.edit("PreToolUse", "src/checkout/page.ts")["hookSpecificOutput"]
        self.assertEqual(out["permissionDecision"], "deny")
        self.assertIn(".claude/rules/checkout-freeze.md", out["permissionDecisionReason"])
        self.assertIn("Why: the redesign rewrites it", out["permissionDecisionReason"])

    def test_out_of_scope_is_silent(self):
        before = self.rule_text()
        self.assertIsNone(self.edit("PreToolUse", "src/cart/x.ts"))
        self.assertIsNone(self.edit("PostToolUse", "src/cart/x.ts"))
        self.assertEqual(self.rule_text(), before)

    def test_editing_the_rule_file_is_not_a_break(self):
        (self.project / RULE_PATH).write_text(RULE.replace("src/checkout/**\"] }", "**\"] }"), encoding="utf-8")
        self.assertIsNone(self.edit("PostToolUse", RULE_PATH))

    def test_run_rule_blocks_bash(self):
        (self.project / ".claude/learned").mkdir()
        (self.project / ".claude/learned/use-pnpm.md").write_text(PNPM, encoding="utf-8")
        out = self.hook("PreToolUse", "Bash", {"command": "npm install x"})["hookSpecificOutput"]
        self.assertEqual(out["permissionDecision"], "deny")
        self.assertIsNone(self.hook("PreToolUse", "Bash", {"command": "pnpm install x"}))

    def test_bash_append_to_blocked_path_denied(self):
        (self.project / RULE_PATH).write_text(RULE.replace("block: false", "block: true"), encoding="utf-8")
        out = self.hook("PreToolUse", "Bash", {"command": "printf '# x\\n' >> src/checkout/page.ts"})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn("To lift it", out["hookSpecificOutput"]["permissionDecisionReason"])

    def test_bash_remove_of_blocked_directory_denied(self):
        (self.project / RULE_PATH).write_text(RULE.replace("block: false", "block: true"), encoding="utf-8")
        out = self.hook("PreToolUse", "Bash", {"command": "rm -rf src/checkout"})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_bash_read_of_blocked_path_allowed(self):
        (self.project / RULE_PATH).write_text(RULE.replace("block: false", "block: true"), encoding="utf-8")
        self.assertIsNone(self.hook("PreToolUse", "Bash", {"command": "cat src/checkout/page.ts"}))

    def test_bash_write_counts_break(self):
        out = self.hook("PostToolUse", "Bash", {"command": "sed -i '' 's/a/b/' src/checkout/page.ts"})
        self.assertIn("broke rule checkout-freeze", out["hookSpecificOutput"]["additionalContext"])
        self.assertIn("broken: 1", self.rule_text())


if __name__ == "__main__":
    unittest.main()
