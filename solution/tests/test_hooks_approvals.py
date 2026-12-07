from __future__ import annotations

import json
import unittest

from tests import support

DECISION = ("nsit: this message may state a decision, correction or reason. "
            "If it does, follow the remember skill.")


def nudge(prompt: str) -> str:
    return ('nsit: the person sent the same short reply twice this session ("%s"). If both times it '
            'approved the same kind of action, propose keeping that as a rule (remember skill).' % prompt)


class RepeatedApprovalTest(unittest.TestCase):
    def setUp(self) -> None:
        self.project = support.make_project(self, {"README.md": "x"})
        self.data = support.temp_dir(self)

    def prompt(self, text, session="s1"):
        payload = {"session_id": session, "cwd": str(self.project),
                   "hook_event_name": "UserPromptSubmit", "prompt": text}
        code, out, _ = support.run_hook("UserPromptSubmit", payload, self.project, self.data)
        self.assertEqual(code, 0)
        return out["hookSpecificOutput"]["additionalContext"] if out else None

    def test_second_identical_reply_nudges_once(self):
        self.assertIsNone(self.prompt("yes, open it"))
        self.assertEqual(self.prompt("yes, open it"), nudge("yes, open it"))
        self.assertIsNone(self.prompt("yes, open it"))

    def test_punctuation_and_case_do_not_matter(self):
        self.assertIsNone(self.prompt("Yes, open it!"))
        self.assertEqual(self.prompt("yes open it"), nudge("yes open it"))

    def test_one_word_never_counts(self):
        self.assertIsNone(self.prompt("yes"))
        self.assertIsNone(self.prompt("yes"))

    def test_long_prompts_and_questions_never_count(self):
        for text in ("yes please open the pull request now", "open it?"):
            with self.subTest(text=text):
                self.assertIsNone(self.prompt(text))
                self.assertIsNone(self.prompt(text))

    def test_six_words_count_seven_do_not(self):
        six = "yes please open the pull request"
        self.assertIsNone(self.prompt(six))
        self.assertEqual(self.prompt(six), nudge(six))

    def test_counts_are_per_session(self):
        self.assertIsNone(self.prompt("yes, open it", "s1"))
        self.assertIsNone(self.prompt("yes, open it", "s2"))

    def test_session_file_holds_no_prompt_text(self):
        self.prompt("yes, open it")
        self.prompt("yes, open it")
        text = (self.data / "sessions" / "s1.json").read_text(encoding="utf-8")
        self.assertNotIn("open", text)

    def test_old_session_file_still_loads(self):
        path = self.data / "sessions" / "s1.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({"shown": ["approve:open"], "failures": [], "approvals": {"open": 1}}),
                        encoding="utf-8")
        self.assertIsNone(self.prompt("open it now"))
        self.assertEqual(self.prompt("open it now"), nudge("open it now"))

    def test_both_nudges_join_with_blank_line(self):
        self.assertEqual(self.prompt("from now on, merge it"), DECISION)
        self.assertEqual(self.prompt("from now on, merge it"),
                         DECISION + "\n\n" + nudge("from now on, merge it"))


if __name__ == "__main__":
    unittest.main()
