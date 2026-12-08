from __future__ import annotations

import subprocess
import unittest
from pathlib import Path

from tests.support import make_project, run_hook, temp_dir

INTRO = ("nsit is on: when the person states a decision, correction or reason worth keeping, "
         "says a kept rule was broken, or a command turns out to be the wrong one for this project and you find the one that works, "
         "follow the remember skill. /nsit:rules lists what is kept.")


def rule(until: str) -> str:
    return "---\nuntil: %s\n---\nKeep it.\n" % until


def git(project: Path, *args: str) -> None:
    subprocess.run(["git", "-c", "commit.gpgsign=false", *args], cwd=str(project),
                   check=True, capture_output=True)


def start(case: unittest.TestCase, project: Path, today: str = "2026-12-04") -> str:
    code, out, err = run_hook("SessionStart", {"session_id": "s1"}, project, temp_dir(case),
                              env={"NSIT_TODAY": today})
    case.assertEqual(code, 0)
    return out["hookSpecificOutput"]["additionalContext"]


class SessionStartEndedTest(unittest.TestCase):
    def test_date_ended(self):
        p = make_project(self, {".claude/rules/old.md": rule("{ date: 2026-12-05 }")})
        self.assertNotIn("Ended:", start(self, p, "2026-12-04"))
        text = start(self, p, "2026-12-06")
        self.assertIn("Ended:", text)
        self.assertIn(".claude/rules/old.md", text)
        self.assertTrue(text.endswith(INTRO))

    def test_ended_rule_names_its_check(self):
        p = make_project(self, {
            ".claude/rules/team.md": "---\nuntil: { date: 2026-12-05 }\nbacked-by: \"eslint.config.js\"\n---\nKeep it.\n",
            ".claude/rules/agent.md": "---\nuntil: { date: 2026-12-05 }\nbreaks-if: { check: x.py }\n---\nKeep it.\n",
        })
        text = start(self, p, "2026-12-06")
        self.assertRegex(text, r"team\.md: [^\n]*; backed by eslint\.config\.js\n")
        self.assertRegex(text, r"agent\.md: [^\n]*; backed by \.claude/checks/x\.py\n")

    def test_merged_branch_ended(self):
        p = make_project(self, {".claude/rules/r.md": rule("{ merged: redesign }")})
        git(p, "switch", "-c", "redesign")
        git(p, "commit", "--allow-empty", "-m", "work")
        git(p, "switch", "main")
        self.assertNotIn("Ended:", start(self, p))
        git(p, "merge", "--no-ff", "redesign", "-m", "m")
        self.assertIn("Ended:", start(self, p))

    def test_deleted_branch_ended(self):
        p = make_project(self, {".claude/rules/r.md": rule("{ merged: redesign }")})
        git(p, "switch", "-c", "redesign")
        git(p, "commit", "--allow-empty", "-m", "work")
        git(p, "switch", "main")
        git(p, "branch", "-D", "redesign")
        text = start(self, p)
        self.assertIn("Ended:", text)
        self.assertIn("branch redesign is gone", text)

    def test_merged_branch_with_only_remote_ref_ended(self):
        p = make_project(self, {".claude/rules/r.md": rule("{ merged: redesign }")})
        git(p, "switch", "-c", "redesign")
        git(p, "commit", "--allow-empty", "-m", "work")
        sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(p), check=True,
                             capture_output=True, text=True).stdout.strip()
        git(p, "switch", "main")
        git(p, "merge", "--no-ff", "redesign", "-m", "m")
        git(p, "branch", "-d", "redesign")
        git(p, "update-ref", "refs/remotes/origin/redesign", sha)
        text = start(self, p)
        self.assertIn("Ended:", text)
        self.assertIn("branch redesign is merged", text)

    def test_gone_and_exists(self):
        p = make_project(self, {
            "src/here.txt": "x",
            ".claude/rules/a.md": rule("{ exists: src/here.txt }"),
            ".claude/rules/b.md": rule("{ gone: src/missing.txt }"),
            ".claude/rules/c.md": rule("{ gone: src/here.txt }"),
            ".claude/rules/d.md": rule("{ exists: src/missing.txt }"),
        })
        text = start(self, p)
        self.assertIn("- .claude/rules/a.md: src/here.txt exists", text)
        self.assertIn("- .claude/rules/b.md: src/missing.txt is gone", text)
        self.assertNotIn("c.md", text)
        self.assertNotIn("d.md", text)

    def test_unreadable_reported(self):
        p = make_project(self, {".claude/rules/bad.md": "---\nuntil: { a: { b: 1 } }\n---\nx\n"})
        text = start(self, p)
        self.assertIn("Unreadable:", text)
        self.assertIn(".claude/rules/bad.md", text)

    def test_empty_project_silent_except_intro(self):
        p = make_project(self, {}, git=False)
        data = temp_dir(self)
        bash = {"tool_name": "Bash", "tool_input": {"command": "npm test"}, "session_id": "s"}
        edit = {"tool_name": "Edit", "session_id": "s",
                "tool_input": {"file_path": str(p / "a.py"), "old_string": "a", "new_string": "b"}}
        events = [
            ("UserPromptSubmit", {"prompt": "please add a button", "session_id": "s"}),
            ("PreToolUse", bash), ("PreToolUse", edit),
            ("PostToolUse", bash), ("PostToolUse", edit),
            ("PostToolUseFailure", dict(bash, error="boom")),
        ]
        code, out, err = run_hook("SessionStart", {"session_id": "s"}, p, data)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out["hookSpecificOutput"]["additionalContext"], INTRO)
        for event, payload in events:
            code, out, err = run_hook(event, payload, p, data)
            self.assertEqual((code, out, err), (0, None, ""), event)


if __name__ == "__main__":
    unittest.main()
