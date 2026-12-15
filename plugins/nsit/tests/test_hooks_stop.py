from __future__ import annotations

import unittest

from tests import support

REASON = ("nsit: the person's message at the start of this turn may have stated a decision, correction or reason. "
          "If it is worth keeping, propose it now in one line (remember skill). If not, end without mentioning this.")
PROPOSAL = "Keep as a rule: 'Use pnpm' (everywhere)? yes/no"


class StopBackstopTest(unittest.TestCase):
    def setUp(self):
        self.data = support.temp_dir(self)
        self.project = support.make_project(self, {"README.md": "x\n"})
        self.env = {}

    def hook(self, event, session="s1", **fields):
        payload = {"session_id": session, "hook_event_name": event, "cwd": str(self.project), **fields}
        code, out, err = support.run_hook(event, payload, self.project, self.data, env=self.env)
        self.assertEqual(code, 0, err)
        return out

    def turn(self, prompt, tools, session="s1"):
        self.hook("UserPromptSubmit", session=session, prompt=prompt)
        for n in range(tools):
            self.hook("PreToolUse", session=session, tool_name="Bash", tool_input={"command": "ls %d" % n})

    def stop(self, message="Done.", active=False, session="s1"):
        out = self.hook("Stop", session=session, stop_hook_active=active, last_assistant_message=message)
        support.settle_proposal(self.data, session)
        return out

    def test_asks_once_after_a_long_turn_with_a_nudge_and_no_proposal(self):
        self.turn("fix the build, and never use npm here because the lockfile is pnpm", 3)
        self.assertEqual(self.stop(), {"decision": "block", "reason": REASON})
        self.assertIsNone(self.stop(active=True))
        self.assertIsNone(self.stop())

    def test_silent_cases(self):
        cases = [("fix the build, never use npm", 2, "Done.", False),            # a short turn
                 ("fix the build please", 5, "Done.", False),                     # no nudge
                 ("fix the build, never use npm", 5, PROPOSAL, False),            # it proposed
                 ("fix the build, never use npm", 5, "Done.", True)]              # already continuing
        for n, (prompt, tools, message, active) in enumerate(cases):
            session = "c%d" % n
            self.turn(prompt, tools, session=session)
            self.assertIsNone(self.stop(message, active, session=session), cases[n])

    def test_the_count_starts_again_each_turn(self):
        self.turn("never use npm", 2)
        self.stop()
        self.turn("and never use yarn either", 2)   # 4 calls in the session, 2 in this turn
        self.assertIsNone(self.stop())

    def test_the_proposal_made_after_the_question_is_noted(self):
        self.turn("fix the build, never use npm", 3)
        self.stop()
        self.stop(PROPOSAL, active=True)
        self.hook("UserPromptSubmit", prompt="yes")
        command = 'python3 "%s" keep --text \'Use pnpm\' --why \'the lockfile is pnpm\'' % support.NSIT
        out = self.hook("PreToolUse", tool_name="Bash", tool_input={"command": command})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "allow")

    def test_a_headless_run_is_not_blocked(self):
        self.env = {"CLAUDE_CODE_SESSION_ATTENDED": "0"}
        self.turn("fix the build, and never use npm here because the lockfile is pnpm", 3)
        self.assertIsNone(self.stop())

    def test_a_headless_run_still_notes_the_proposal(self):
        self.env = {"CLAUDE_CODE_SESSION_ATTENDED": "0"}
        self.turn("fix the build, never use npm", 3)
        self.stop(PROPOSAL)
        self.hook("UserPromptSubmit", prompt="yes")
        command = 'python3 "%s" keep --text \'Use pnpm\' --why \'the lockfile is pnpm\'' % support.NSIT
        out = self.hook("PreToolUse", tool_name="Bash", tool_input={"command": command})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "allow")
