from __future__ import annotations

import json
import unittest

from tests import support

DECISION = ("nsit: this message may state a decision, correction or reason. "
            "If it does, follow the remember skill.")


def approval(key: str) -> str:
    return ('nsit: the person has now approved "%s" twice this session. If it is the same kind of action '
            'each time, propose keeping it as a rule so they don\'t have to say it again (remember skill).' % key)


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

    def test_second_approval_nudges_once(self):
        self.assertIsNone(self.prompt("yes, open it"))
        self.assertEqual(self.prompt("yes, open it"), approval("open"))
        self.assertIsNone(self.prompt("yes, open it"))

    def test_bare_affirmations_never_count(self):
        for text in ("yes", "go ahead", "ok", "yes please"):
            with self.subTest(text=text):
                self.assertIsNone(self.prompt(text))
                self.assertIsNone(self.prompt(text))

    def test_counts_are_per_session(self):
        self.assertIsNone(self.prompt("yes, open it", "s1"))
        self.assertIsNone(self.prompt("open it", "s2"))

    def test_different_keys_do_not_add_up(self):
        self.assertIsNone(self.prompt("yes, open it"))
        self.assertIsNone(self.prompt("go ahead merge it"))

    def test_same_key_from_different_wording(self):
        self.assertIsNone(self.prompt("merge"))
        self.assertEqual(self.prompt("go ahead merge it"), approval("merge"))

    def test_key_keeps_every_action_word(self):
        self.assertIsNone(self.prompt("push and merge"))
        self.assertEqual(self.prompt("Push, and merge!"), approval("push merge"))

    def test_refusals_and_questions_do_not_count(self):
        for text in ("don't merge it", "no, do not merge it", "wait, merge it?", "merge it?",
                     "won't merge it", "can't merge it", "doesn't merge it", "didn't merge it",
                     "cannot merge it", "nope, merge it"):
            with self.subTest(text=text):
                self.prompt(text)
                self.assertNotIn("approved", self.prompt(text) or "")  # the decision nudge may still fire

    def test_plain_instructions_do_not_count(self):
        for text in ("run the tests", "update the README"):
            with self.subTest(text=text):
                self.assertIsNone(self.prompt(text))
                self.assertIsNone(self.prompt(text))

    def test_affirmed_instruction_counts_with_action_key_only(self):
        self.assertIsNone(self.prompt("yes, run the tests"))
        self.assertEqual(self.prompt("Yes, run the tests"), approval("run"))
        text = (self.data / "sessions" / "s1.json").read_text(encoding="utf-8")
        self.assertNotIn("tests", text)

    def test_long_prompt_does_not_count(self):
        long_prompt = "please merge the branch once the tests have all passed on this laptop"
        self.assertIsNone(self.prompt(long_prompt))
        self.assertIsNone(self.prompt(long_prompt))

    def test_session_file_holds_the_key_not_the_prompt(self):
        self.prompt("Yes, open it!")
        text = (self.data / "sessions" / "s1.json").read_text(encoding="utf-8")
        self.assertIn("open", json.loads(text)["approvals"])
        self.assertNotIn("Yes", text)

    def test_old_session_file_still_loads(self):
        path = self.data / "sessions" / "s1.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({"shown": ["x"], "failures": []}), encoding="utf-8")
        self.assertIsNone(self.prompt("open it"))
        self.assertEqual(self.prompt("open it"), approval("open"))

    def test_both_nudges_join_with_blank_line(self):
        self.assertIsNone(self.prompt("merge it"))
        self.assertEqual(self.prompt("from now on, merge it"), DECISION + "\n\n" + approval("merge"))


if __name__ == "__main__":
    unittest.main()
