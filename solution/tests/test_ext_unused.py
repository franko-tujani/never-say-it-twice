from __future__ import annotations

import unittest

import json

from tests import support
from nsitlib.state import ProjectState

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
    ".claude/learned/pnpm.md": rule('commands: ["npm *"]\nbreaks-if: { run: ["npm install*"] }\nblock: true'),
    ".claude/learned/frozen.md": rule('paths: ["src/**"]\nbreaks-if: { edit: ["src/x.py"] }'),
}


class UnusedRulesTest(unittest.TestCase):
    def setUp(self):
        self.data = support.temp_dir(self)
        self.project = support.make_project(self, FILES)

    def start(self, source=None) -> str:
        payload = {"session_id": "s"}
        if source:
            payload["source"] = source
        code, out, err = support.run_hook("SessionStart", payload, self.project, self.data, TODAY)
        self.assertEqual(code, 0, err)
        return out["hookSpecificOutput"]["additionalContext"]

    def project_state(self) -> ProjectState:
        return ProjectState.load(self.data, self.project)

    def hook(self, event: str, tool: str, tool_input: dict):
        payload = {"session_id": "s", "cwd": str(self.project), "hook_event_name": event,
                   "tool_name": tool, "tool_input": tool_input}
        code, out, err = support.run_hook(event, payload, self.project, self.data)
        self.assertEqual(code, 0, err)
        return out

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
                denied = self.hook("PreToolUse", "Bash", {"command": "npm install left-pad"})
                self.assertEqual(denied["hookSpecificOutput"]["permissionDecision"], "deny")
                self.hook("PostToolUse", "Edit", {"file_path": str(self.project / "src/x.py"),
                                                  "old_string": "x", "new_string": "y"})
        self.assertIn("Unused:\n- .claude/rules/never-opened.md: no use in the last 20 sessions", text)
        for name in ("used.md", "young.md", "global.md", "deploy.md", "pnpm.md", "frozen.md"):
            self.assertNotIn(name, text)

    def test_only_startup_and_clear_count_as_sessions(self):
        self.start("startup")
        self.start("clear")
        self.start()
        self.assertIn("nsit is on", self.start("compact"))
        self.start("resume")
        self.assertEqual(self.project_state().counts["sessions"]["n"], 3)

    def test_corrupt_project_state_keeps_the_intro_line(self):
        state = self.project_state()
        state.path.parent.mkdir(parents=True)
        state.path.write_text(json.dumps({"counts": {"sessions": {"n": 40, "since": 0},
                                                     "hit:never-opened": [1]}}), encoding="utf-8")
        self.assertTrue(self.start().startswith("nsit is on"))
        self.assertIn("AttributeError", (self.data / "errors.log").read_text(encoding="utf-8"))

    def test_five_sessions_report_nothing(self):
        for _ in range(5):
            text = self.start()
        self.assertNotIn("Unused:", text)


if __name__ == "__main__":
    unittest.main()


class UnusedBackedByTest(unittest.TestCase):
    def test_unused_rule_names_its_check(self):
        data = support.temp_dir(self)
        project = support.make_project(self, {
            "src/x.py": "x",
            ".claude/rules/team.md": rule('paths: ["src/**"]\nbacked-by: "eslint.config.js"'),
        })
        for _ in range(20):
            code, out, err = support.run_hook("SessionStart", {"session_id": "s"}, project, data, TODAY)
            self.assertEqual(code, 0, err)
        text = out["hookSpecificOutput"]["additionalContext"]
        self.assertIn(".claude/rules/team.md: no use in the last 20 sessions; backed by eslint.config.js", text)
