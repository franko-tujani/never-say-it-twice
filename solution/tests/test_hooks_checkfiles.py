from __future__ import annotations

import time
import unittest

import support

RULE = """---
breaks-if: { edit: ["src/**/*.ts"], check: "local-today.py" }
block: false
broken: 0
---
Use local dates, not toISOString.
Why: the report shows the wrong day after midnight.
"""
CHECK = "import re\n\ndef test(lines, i):\n    return re.search(r'\\btoISOString\\(', lines[i]) is not None\n"
RULE_PATH = ".claude/learned/local-today.md"
CHECK_PATH = ".claude/checks/local-today.py"
MATCH = "const u = x.toISOString();"


class CheckFilesTest(unittest.TestCase):
    def setUp(self):
        self.project = support.make_project(self, {
            RULE_PATH: RULE, CHECK_PATH: CHECK,
            "src/a.ts": "const t = d.toISOString();\n", "src/a.py": "x = 1\n"})
        self.data = support.temp_dir(self)
        self.n = 0

    def hook(self, event, tool, tool_input, use_id="t1"):
        payload = {"session_id": "s1", "hook_event_name": event, "tool_name": tool, "tool_use_id": use_id,
                   "tool_input": tool_input, "cwd": str(self.project)}
        code, out, err = support.run_hook(event, payload, self.project, self.data)
        self.assertEqual(code, 0, err)
        return out["hookSpecificOutput"] if out else None

    def edit(self, rel, new, old="const t = d.toISOString();\n"):
        return {"file_path": str(self.project / rel), "old_string": old, "new_string": old + new}

    def both(self, tool_input, tool="Edit", use_id="t1"):
        pre = self.hook("PreToolUse", tool, tool_input, use_id)
        post = self.hook("PostToolUse", tool, tool_input, use_id)
        return pre, post

    def rule_text(self):
        return (self.project / RULE_PATH).read_text(encoding="utf-8")

    def set_rule(self, text):
        (self.project / RULE_PATH).write_text(text, encoding="utf-8")

    def set_check(self, text):
        (self.project / CHECK_PATH).write_text(text, encoding="utf-8")

    def assert_no_break(self, post):
        self.assertIsNone(post)
        self.assertIn("broken: 0", self.rule_text())

    def test_added_match_counts_once_pre_then_post(self):
        pre, post = self.both(self.edit("src/a.ts", MATCH + "\n"))
        self.assertIsNone(pre)
        ctx = post["additionalContext"]
        self.assertIn("broke rule local-today", ctx)
        self.assertIn("(line 2)", ctx)
        self.assertIn("broken: 1", self.rule_text())

    def test_existing_match_elsewhere_does_not_count(self):
        _, post = self.both(self.edit("src/a.ts", "const y = 1;\n"))
        self.assert_no_break(post)

    def test_exempt_and_comment_lines_pass(self):
        for text in (MATCH + " // nsit-ok: local-today utc on purpose\n", "// " + MATCH + "\n"):
            _, post = self.both(self.edit("src/a.ts", text))
            self.assert_no_break(post)

    def test_blocked_check_denies(self):
        self.set_rule(RULE.replace("block: false", "block: true"))
        pre, _ = self.both(self.edit("src/a.ts", MATCH + "\n"))
        self.assertEqual(pre["permissionDecision"], "deny")
        self.assertIn("nsit: this breaks a project rule. (line 2)", pre["permissionDecisionReason"])

    def test_out_of_glob_file_not_checked(self):
        _, post = self.both(self.edit("src/a.py", MATCH + "\n", old="x = 1\n"))
        self.assert_no_break(post)

    def test_write_new_file_checks_every_line(self):
        _, post = self.both({"file_path": str(self.project / "src/new.ts"), "content": MATCH + "\n"}, "Write")
        self.assertIn("(line 1)", post["additionalContext"])

    def test_edit_that_cannot_apply_is_ignored(self):
        self.set_rule(RULE.replace("block: false", "block: true"))
        tool_input = {"file_path": str(self.project / "src/a.ts"), "old_string": "absent", "new_string": MATCH}
        pre, post = self.both(tool_input)
        self.assertIsNone(pre)
        self.assertIsNone(post)
        self.assertIn("broken: 0", self.rule_text())

    def test_raising_check_fails_open(self):
        self.set_check("import re\n\ndef test(lines, i):\n    return lines[99]\n")
        pre, post = self.both(self.edit("src/a.ts", MATCH + "\n"))
        self.assertIsNone(pre)
        self.assert_no_break(post)

    def test_hanging_check_fails_open(self):
        self.set_check("import re\n\ndef test(lines, i):\n    while True:\n        pass\n")
        start = time.time()
        pre = self.hook("PreToolUse", "Edit", self.edit("src/a.ts", MATCH + "\n"))
        self.assertLess(time.time() - start, 5)
        self.assertIsNone(pre)
        post = self.hook("PostToolUse", "Edit", self.edit("src/a.ts", MATCH + "\n"))
        self.assert_no_break(post)

    def test_bash_write_to_check_glob_not_counted(self):
        _, post = self.both({"command": "echo 'x.toISOString()' >> src/a.ts"}, "Bash")
        self.assert_no_break(post)

    def start(self):
        payload = {"session_id": "s1", "hook_event_name": "SessionStart", "source": "startup",
                   "cwd": str(self.project)}
        code, out, err = support.run_hook("SessionStart", payload, self.project, self.data)
        self.assertEqual(code, 0, err)
        return out["hookSpecificOutput"]["additionalContext"]

    def test_refused_check_is_unreadable_and_never_runs(self):
        self.set_check("import os\n" + CHECK)
        self.assertIn(".claude/checks/local-today.py: check can't be run (imports something other than re)",
                      self.start())
        _, post = self.both(self.edit("src/a.ts", MATCH + "\n"))
        self.assert_no_break(post)

    def test_check_without_edit_is_unreadable(self):
        self.set_rule(RULE.replace('edit: ["src/**/*.ts"], ', ""))
        self.assertIn(".claude/learned/local-today.md: breaks-if has check but no edit globs", self.start())

    def test_orphan_check_file_reported(self):
        (self.project / ".claude/checks/other.py").write_text(CHECK, encoding="utf-8")
        self.assertIn(".claude/checks/other.py: no rule names this check", self.start())

    def test_write_over_existing_file_counts_only_new_lines(self):
        _, post = self.both({"file_path": str(self.project / "src/a.ts"),
                             "content": "const t = d.toISOString();\nconst y = 1;\n"}, "Write")
        self.assert_no_break(post)

    def test_missing_check_fails_open(self):
        self.set_rule(RULE.replace("block: false", "block: true"))
        (self.project / CHECK_PATH).unlink()
        pre, post = self.both(self.edit("src/a.ts", MATCH + "\n"))
        self.assertIsNone(pre)
        self.assert_no_break(post)
        self.assertIn(".claude/learned/local-today.md: names a check file that doesn't exist", self.start())

    def test_unusable_check_name_never_blocks(self):
        for value in ('"local-today"', "3"):
            self.set_rule(RULE.replace("block: false", "block: true").replace('"local-today.py"', value))
            pre, post = self.both(self.edit("src/a.ts", "const y = 1;\n"))
            self.assertIsNone(pre)
            self.assert_no_break(post)
            self.assertIn(".claude/learned/local-today.md: breaks-if check must name a .py file", self.start())

    def test_check_rule_run_globs_still_fire(self):
        self.set_rule(RULE.replace('check: "local-today.py"', 'run: ["npm install*"], check: "local-today.py"'))
        _, post = self.both({"command": "npm install left-pad"}, "Bash")
        self.assertIn("broke rule local-today", post["additionalContext"])

    def test_secret_in_check_file_denied(self):
        out = self.hook("PreToolUse", "Write", {"file_path": str(self.project / ".claude/checks/x.py"),
                                                "content": "T = 'ghp_" + "a" * 36 + "'\n"})
        self.assertEqual(out["permissionDecision"], "deny")


if __name__ == "__main__":
    unittest.main()
