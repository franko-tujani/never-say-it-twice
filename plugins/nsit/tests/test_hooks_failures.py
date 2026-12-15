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

    def fail_cmd(self, command):
        return self.run_event("PostToolUseFailure", command, {"error": "boom\nmore"})

    def succeed(self, command):
        return self.run_event("PostToolUse", command, {"tool_response": {"stdout": "ok"}})

    def context_of(self, out):
        return out["hookSpecificOutput"]["additionalContext"]

    def test_first_failure_silent_second_nudges(self):
        self.assertIsNone(self.fail_cmd("npm test"))
        self.assertIn("keeps failing", self.context_of(self.fail_cmd("npm test")))

    def test_third_failure_does_not_nag(self):
        self.fail_cmd("npm test")
        self.fail_cmd("npm test")
        self.assertIsNone(self.fail_cmd("npm test"))

    def test_fixed_after_failure(self):
        self.fail_cmd("npm test")
        text = self.context_of(self.succeed("npm run test:unit"))
        self.assertIn("an earlier `test` command failed", text)
        self.assertIn("npm run test:unit", text)
        self.assertIsNone(self.succeed("npm run test:unit"))

    def test_same_command_passing_resolves_silently(self):
        self.fail_cmd("npm test")
        self.assertIsNone(self.succeed("npm test"))
        self.assertIsNone(self.succeed("npm run test:unit"))

    def test_fix_matched_by_task_word(self):
        self.fail_cmd("make build")
        text = self.context_of(self.succeed("cargo build"))
        self.assertIn("an earlier `build` command failed", text)

    def test_unrelated_success_silent(self):
        self.fail_cmd("npm test")
        self.assertIsNone(self.succeed("git status"))

    def test_fix_matched_by_task_on_another_runner(self):
        self.fail_cmd("npm test")
        self.assertIn("an earlier `test` command failed", self.context_of(self.succeed("bun run test")))

    def test_two_scripts_of_one_runner_are_different_commands(self):
        self.fail_cmd("bun run test")
        self.assertIsNone(self.fail_cmd("bun run lint"))

    def test_another_script_passing_leaves_the_failure_open(self):
        self.fail_cmd("bun run test")
        self.assertIsNone(self.succeed("bun run check"))
        self.assertIn("`bun run test` keeps failing", self.context_of(self.fail_cmd("bun run test")))

    def test_same_program_other_task_is_not_a_fix(self):
        self.fail_cmd("cd src-tauri && cargo test")
        self.assertIsNone(self.succeed("cd src-tauri && cargo check"))
        self.fail_cmd("git push")
        self.assertIsNone(self.succeed("git status"))
        self.fail_cmd("git push origin main")
        self.assertIsNone(self.succeed("git checkout main"))

    def test_flag_url_or_runner_is_not_a_task(self):
        self.fail_cmd("make -C web test")
        self.assertIsNone(self.succeed("git -C web status"))
        self.fail_cmd("curl https://a.example/x")
        self.assertIsNone(self.succeed("wget https://b.example/y"))
        self.fail_cmd("cargo run --release")
        self.assertIsNone(self.succeed("docker run -it img"))


if __name__ == "__main__":
    unittest.main()
