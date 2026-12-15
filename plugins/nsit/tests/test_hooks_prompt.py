from __future__ import annotations

import unittest

from tests import support

NUDGE = ("nsit: this message may state a decision, correction or reason. "
         "If it does, follow the remember skill.")


class PromptNudgeTest(unittest.TestCase):
    def setUp(self) -> None:
        self.project = support.make_project(self, {"README.md": "x"})
        self.data = support.temp_dir(self)

    def prompt(self, text):
        payload = {"session_id": "s1", "cwd": str(self.project),
                   "hook_event_name": "UserPromptSubmit", "prompt": text}
        code, out, _ = support.run_hook("UserPromptSubmit", payload, self.project, self.data)
        self.assertEqual(code, 0)
        return out

    def test_nudge_hits(self):
        hits = [
            "don't touch checkout until the redesign is merged",
            "don’t touch checkout",
            "we use pnpm here",
            "Leave the billing page alone for now",
            "that's wrong, the tests run with make test",
            "use this instead",
            "from now on run make test",
        ]
        for text in hits:
            with self.subTest(text=text):
                self.assertEqual(self.prompt(text), {"hookSpecificOutput": {
                    "hookEventName": "UserPromptSubmit", "additionalContext": NUDGE}})

    def test_nudge_misses(self):
        misses = [
            "add a dark mode toggle to settings",
            "what does this function return?",
            "add a stopwatch component",
            "",
            None,
            42,
        ]
        for text in misses:
            with self.subTest(text=text):
                self.assertIsNone(self.prompt(text))


if __name__ == "__main__":
    unittest.main()
