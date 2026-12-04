from __future__ import annotations

import unittest

from tests import support

TODAY = {"NSIT_TODAY": "2026-12-04"}


def rule(header: str, said_on: str = "2026-11-04") -> str:
    return "---\n%s\nsaid-on: %s\n---\nKeep it.\n" % (header, said_on)


FILES = {
    "src/x.py": "x",
    ".claude/rules/never-opened.md": rule('paths: ["src/**"]'),
    ".claude/rules/used.md": rule('paths: ["src/**"]'),
    ".claude/rules/young.md": rule('paths: ["src/**"]', said_on="2026-12-01"),
    ".claude/rules/global.md": rule("alwaysApply: true"),
    ".claude/learned/deploy.md": rule('commands: ["make deploy*"]'),
}


class UnusedRulesTest(unittest.TestCase):
    def setUp(self):
        self.data = support.temp_dir(self)
        self.project = support.make_project(self, FILES)

    def start(self) -> str:
        code, out, err = support.run_hook("SessionStart", {"session_id": "s"}, self.project, self.data, TODAY)
        self.assertEqual(code, 0, err)
        return out["hookSpecificOutput"]["additionalContext"]

    def loaded(self, rel: str) -> None:
        payload = {"session_id": "s", "cwd": str(self.project), "hook_event_name": "InstructionsLoaded",
                   "file_path": str(self.project / rel), "memory_type": "Project",
                   "load_reason": "path_glob_match"}
        code, out, err = support.run_hook("InstructionsLoaded", payload, self.project, self.data)
        self.assertEqual((code, out), (0, None), err)

    def deploy(self) -> None:
        payload = {"session_id": "s", "cwd": str(self.project), "hook_event_name": "PreToolUse",
                   "tool_name": "Bash", "tool_input": {"command": "make deploy"}}
        code, out, err = support.run_hook("PreToolUse", payload, self.project, self.data)
        self.assertEqual(code, 0, err)
        self.assertIsNotNone(out)

    def test_unused_after_twenty_sessions(self):
        for n in range(1, 21):
            text = self.start()
            if n == 15:
                self.loaded(".claude/rules/used.md")
            if n == 18:
                self.deploy()
        self.assertIn("Unused:\n- .claude/rules/never-opened.md: no use in the last 20 sessions", text)
        for name in ("used.md", "young.md", "global.md", "deploy.md"):
            self.assertNotIn(name, text)

    def test_five_sessions_report_nothing(self):
        for _ in range(5):
            text = self.start()
        self.assertNotIn("Unused:", text)


if __name__ == "__main__":
    unittest.main()
