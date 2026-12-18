"""The hook when the payload or the command is not what it expects: open, and quiet unless it broke."""
from __future__ import annotations

import unittest

from tests.support import bash, claude_dir, repo, run_hook, temp_dir, words


class TestOddInput(unittest.TestCase):
    def test_odd_payloads_are_allowed_quietly(self):  # review focus 1
        claude = claude_dir(self)
        for tool_input in (None, {}, {"command": 7}, {"command": ""}, {"command": "   "}):
            with self.subTest(tool_input):
                a = run_hook({"tool_name": "Bash", "tool_input": tool_input, "session_id": "s1"}, claude)
                self.assertEqual((a.code, a.deny, a.stderr), (0, None, ""))
        a = run_hook({"tool_name": "Bash", "session_id": "s1"}, claude)
        self.assertEqual((a.code, a.deny, a.stderr), (0, None, ""))
        gone = str(temp_dir(self) / "gone")
        for cwd in (None, gone):
            with self.subTest(cwd=cwd):
                payload = {"tool_name": "Bash", "tool_input": {"command": "git commit -m 'fix: x'"}}
                if cwd is not None:
                    payload["cwd"] = cwd
                a = run_hook(payload, claude)
                self.assertEqual((a.code, a.deny), (0, None))

    def test_a_payload_that_is_not_json_is_one_line_and_exit_1(self):
        a = run_hook({}, claude_dir(self), stdin="not json")
        self.assertEqual((a.code, a.deny), (1, None))
        self.assertEqual(len(a.stderr.splitlines()), 1)
        self.assertTrue(a.stderr.startswith("terse-voice: "), a.stderr)
        self.assertNotIn("Traceback", a.stderr)

    def test_a_command_bash_rejects_is_allowed(self):
        a = bash("git commit -m 'unterminated", repo(self), claude_dir(self))
        self.assertEqual((a.code, a.deny, a.stderr), (0, None, ""))

    def test_a_command_with_no_posting_program_is_allowed(self):
        a = bash("ls -la && make test", repo(self), claude_dir(self))
        self.assertEqual((a.code, a.deny, a.stderr), (0, None, ""))

    def test_another_tool_is_allowed(self):
        a = run_hook({"tool_name": "Read", "tool_input": {"command": 'git commit -m "fix: x" -m "%s"' % words(51)},
                      "cwd": str(repo(self))}, claude_dir(self))
        self.assertEqual((a.code, a.deny, a.stderr), (0, None, ""))


if __name__ == "__main__":
    unittest.main()
