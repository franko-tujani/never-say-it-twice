from __future__ import annotations

import json
import time
import unittest

from tests import support

PROPOSAL = "Done.\n\nKeep as a rule: 'Leave the checkout page alone' (for `src/checkout/**`)? yes/no"
BLOCK_PROPOSAL = ("Turn 'Leave checkout alone' (`.claude/rules/checkout-freeze.md`) into a block, "
                  "stopping edits to `src/checkout/**`? yes/no")
HOUSEKEEPING = ("nsit housekeeping:\n- Ended: `.claude/rules/checkout-freeze.md`, delete it\n"
                "- Unused: `.claude/learned/old-e2e.md`, delete it\n\nyes/no")
RUN = 'python3 "%s" ' % support.NSIT
VALUE = "plum" + "Tangerine" + "Harbour9"
KEEP = RUN + "keep --text 'Leave the checkout page alone' --why 'the redesign rewrites it' --paths 'src/checkout/**'"
OTHER_ROOT = ("nsit: this command would write under %s, not the folder this session started in (%s), so the "
              "hooks here will not act on the rule. Tell the person. A .claude/ folder in the session's folder "
              "makes the two agree.")
WIDE = RUN + "keep --text 'X' --why 'w' --block --breaks-edit '**'"


class YesGateTest(unittest.TestCase):
    def setUp(self):
        self.data = support.temp_dir(self)
        self.project = support.make_project(self, {
            "src/checkout/page.ts": "x\n", ".env": "PAYMENT_KEY=%s\n" % VALUE,
            ".claude/rules/checkout-freeze.md": "---\nsaid-by: T\nsaid-on: 2026-12-01\nbroken: 0\nblock: false\n---\nLeave checkout alone\nWhy: w\n",
            ".claude/learned/old-e2e.md": "---\ncommands: [\"npm run e2e*\"]\nsaid-by: T\nsaid-on: 2026-01-01\nbroken: 0\nblock: false\n---\nOld\nWhy: w\n",
            ".claude/rules/other.md": "---\nbroken: 0\nblock: false\n---\nOther\nWhy: w\n"})

    def hook(self, event, session="s1", cwd=None, env=None, **fields):
        payload = {"session_id": session, "hook_event_name": event, "cwd": str(cwd or self.project), **fields}
        code, out, err = support.run_hook(event, payload, self.project, self.data, env=env)
        self.assertEqual(code, 0, err)
        return out

    def stop(self, message, settle=True, **kw):
        out = self.hook("Stop", stop_hook_active=False, last_assistant_message=message, **kw)
        if settle:
            support.settle_proposal(self.data, kw.get("session", "s1"))
        return out

    def prompt(self, text, **kw):
        return self.hook("UserPromptSubmit", prompt=text, **kw)

    def decision(self, command, **kw):
        out = self.hook("PreToolUse", tool_name="Bash", tool_input={"command": command}, **kw)
        return (out or {}).get("hookSpecificOutput", {}).get("permissionDecision")

    def test_proposal_then_yes_approves_the_new_rule(self):
        self.stop(PROPOSAL)
        self.prompt("yes")
        self.assertEqual(self.decision(KEEP), "allow")
        self.assertEqual(self.decision(KEEP + " --slug brand-new-name"), "allow")
        self.stop("Ran:\n```\nnpm i\n```\n" + PROPOSAL, session="f1")  # a code block before the proposal
        self.prompt("yes", session="f1")
        self.assertEqual(self.decision(KEEP, session="f1"), "allow")

    def test_yes_words(self):
        for word, expected in [("Yes.", "allow"), ("y", "allow"), ("ok", "allow"), ("go ahead", "allow"),
                               ("yes, but only for `src/checkout/`", "allow"), ("no", None), ("ok, actually no", None),
                               ("yes, but not for tests", None), ("yesterday it broke", None), ("what does that do?", None),
                               ("ok, nope", None), ("sure, hold on a sec", None), ("y-axis label is wrong, fix it", None),
                               ("y'know, fine", None), ("nah", None), ("yes, later", None), ("ok nevermind", None),
                               ("ok forget it", None), ("yeah nvm", None), ("ok skip it", None), ("yes, scratch that", None),
                               ("ok, different question: what is a block?", None), ("yes, undo that", None),
                               ("ok hang on", None)]:
            session = "w-" + "".join(c for c in word if c.isalnum())
            self.stop(PROPOSAL, session=session)
            self.prompt(word, session=session)
            self.assertEqual(self.decision(KEEP, session=session), expected, word)

    def test_no_approval_without_a_proposal_that_ends_the_reply(self):
        for message in ["Done.", PROPOSAL + "\n\nAlso, should I run the tests? yes/no is fine too.\nWhich?", ""]:
            session = "n%d" % len(message)
            self.stop(message, session=session)
            self.prompt("yes", session=session)
            self.assertIsNone(self.decision(KEEP, session=session), message)

    def test_a_yes_to_another_question_approves_nothing(self):
        for i, message in enumerate([
                "Keep as a rule: 'X'?\n\nAlso, I staged a force-push to main. Go ahead? yes/no",
                "Keep as a rule: 'X'?\nSeparately: `.claude/rules/other.md` looks fine. Run the tests? yes/no",
                "Like this:\n```\nKeep as a rule: 'X'? yes/no\n```\nShould I commit? yes/no",
                "Like this:\n~~~\nKeep as a rule: 'X'? yes/no",
                "Turn 'debug' on in `.claude/rules/other.md`? yes/no",
                "Back 'other' (`.claude/rules/other.md`) up first? yes/no",
                "nsit housekeeping:\n- Unused: `.claude/rules/other.md`, delete it\nAlso run the tests?\n\nyes/no",
                "nsit housekeeping:\n- Unused: `.claude/rules/other.md`, delete it\n\nRun the tests? yes/no",
                "Keep as a rule: 'X'? yes/no\n```\nAlso force-push to main? yes/no\n```",
                "Keep as a rule: 'X'? yes/no\n    ```\nAlso force-push to main? yes/no",
                "nsit housekeeping:\n- Unused: `.claude/rules/other.md`, delete it\n```\nForce-push? yes/no\n```\n\nyes/no"]):
            session = "q%d" % i
            self.stop(message, session=session)
            self.prompt("yes", session=session)
            for command in (WIDE, RUN + "drop other", RUN + "keep --slug other --block"):
                self.assertIsNone(self.decision(command, session=session), (message, command))

    def test_an_existing_rule_must_be_named(self):
        self.stop(BLOCK_PROPOSAL)
        self.prompt("yes")
        self.assertEqual(self.decision(RUN + "keep --slug checkout-freeze --breaks-edit 'src/checkout/**' --block"), "allow")
        self.assertIsNone(self.decision(RUN + "drop checkout-freeze"))  # a yes to a block deletes nothing
        self.assertIsNone(self.decision(RUN + "keep --slug other --block"))
        self.assertIsNone(self.decision(RUN + "drop other"))
        self.assertIsNone(self.decision(KEEP))                       # a block proposal covers no new rule

    def test_housekeeping_covers_each_rule_it_names(self):
        self.stop(HOUSEKEEPING)
        self.prompt("yes")
        self.assertEqual(self.decision(RUN + "drop checkout-freeze"), "allow")
        self.assertEqual(self.decision(RUN + "drop old-e2e"), "allow")
        self.assertIsNone(self.decision(RUN + "drop other"))

    def test_a_yes_right_after_the_proposal_approves_nothing(self):
        path = self.gate_file("t2")
        # a yes typed ahead and sent as the proposal lands; a time in the future, or not a number, attended or not
        for when, attended in (("now", None), ("now", "1"), (time.time() + 60, None), ("0", None),
                               (float("inf"), None), (time.time() + 60, "0"), ("0", "0")):
            self.stop(PROPOSAL, session="t2", settle=False)
            stamp = time.time() if when == "now" else when       # "now": no slow machine stretches the gap
            path.write_text(json.dumps(dict(json.loads(path.read_text(encoding="utf-8")), proposed_at=stamp)),
                            encoding="utf-8")
            env = {"CLAUDE_CODE_SESSION_ATTENDED": attended} if attended else None
            self.prompt("yes", session="t2", env=env)
            self.assertIsNone(self.decision(KEEP, session="t2"), (when, attended))

    def test_a_scripted_yes_needs_no_settle(self):
        self.stop(PROPOSAL, settle=False)                            # claude -p, then --resume with the yes
        path = self.gate_file()
        path.write_text(json.dumps(dict(json.loads(path.read_text(encoding="utf-8")), proposed_at=time.time())),
                        encoding="utf-8")
        self.prompt("yes", env={"CLAUDE_CODE_SESSION_ATTENDED": "0"})
        self.assertEqual(self.decision(KEEP), "allow")

    def test_approval_ends_with_the_turn(self):
        self.stop(PROPOSAL)
        self.prompt("yes")
        self.stop("Kept it.")
        self.assertIsNone(self.decision(KEEP))
        self.prompt("yes")                                           # a second yes, to nothing
        self.assertIsNone(self.decision(KEEP))

    def test_a_turn_with_no_stop_ends_the_approval(self):
        self.stop(PROPOSAL)
        self.prompt("yes")
        self.prompt("ok, now refactor foo")                          # the yes turn was interrupted: no Stop
        self.assertIsNone(self.decision(KEEP))
        self.prompt("yes")
        self.assertIsNone(self.decision(KEEP))

    def test_two_rules_with_one_name_are_never_covered(self):
        (self.project / ".claude/learned/other.md").write_text(
            "---\ncommands: [\"make*\"]\nbroken: 0\nblock: false\n---\nOther too\nWhy: w\n", encoding="utf-8")
        self.stop("nsit housekeeping:\n- Unused: `.claude/rules/other.md`, delete it\n"
                  "- Unused: `.claude/learned/other.md`, delete it\n\nyes/no")
        self.prompt("yes")
        self.assertIsNone(self.decision(RUN + "drop other"))
        self.assertIsNone(self.decision(RUN + "keep --slug other --text 'T'"))

    def test_a_subagent_call_is_not_approved(self):
        self.stop(PROPOSAL)
        self.prompt("yes")
        self.assertIsNone(self.decision(KEEP, agent_id="a1", agent_type="general-purpose"))
        self.assertEqual(self.decision(KEEP), "allow")

    def gate_file(self, session="s1"):
        return self.data / "gate" / (session + ".json")

    def test_a_state_file_of_the_wrong_shape_approves_nothing(self):
        path = self.gate_file()
        path.parent.mkdir(parents=True)
        now = time.time()
        good = {"new": True, "drop": True, "slugs": ["other"]}
        for state in [{"approved": "true", "approved_at": now, "proposal": good},
                      {"approved": True, "proposal": good},
                      {"approved": True, "approved_at": str(now), "proposal": good},
                      {"approved": True, "approved_at": True, "proposal": good},
                      {"approved": True, "approved_at": now + 120, "proposal": good},
                      {"approved": True, "approved_at": now, "proposal": dict(good, new=1, drop=1)},
                      {"approved": True, "approved_at": now, "proposal": {"new": True, "slugs": ["other"]}},
                      {"approved": True, "approved_at": now, "proposal": dict(good, slugs=["other\n"])},
                      '{"approved": true, "proposal": ', []]:
            path.write_text(state if isinstance(state, str) else json.dumps(state), encoding="utf-8")
            self.assertIsNone(self.decision(KEEP), state)
            self.assertIsNone(self.decision(RUN + "drop other"), state)

    def test_an_approval_expires(self):
        self.stop(PROPOSAL)
        self.prompt("yes")
        path = self.gate_file()
        state = json.loads(path.read_text(encoding="utf-8"))
        for back, expected in ((590, "allow"), (601, None)):
            path.write_text(json.dumps(dict(state, approved_at=state["approved_at"] - back)), encoding="utf-8")
            self.assertEqual(self.decision(KEEP), expected, back)

    def test_a_tool_call_leaves_the_gate_file_alone(self):
        self.stop(PROPOSAL)
        self.prompt("yes")
        before = (self.gate_file().read_bytes(), self.gate_file().stat().st_ino)
        self.assertEqual(self.decision(KEEP), "allow")
        self.hook("PreToolUse", tool_name="Bash", tool_input={"command": "git status"})
        self.hook("PreToolUse", tool_name="Edit",
                  tool_input={"file_path": str(self.project / "a.txt"), "old_string": "", "new_string": "x"})
        self.assertEqual((self.gate_file().read_bytes(), self.gate_file().stat().st_ino), before)  # not even rewritten

    def test_another_session_is_not_approved(self):
        self.stop(PROPOSAL)
        self.prompt("yes")
        self.assertIsNone(self.decision(KEEP, session="s2"))

    def test_only_one_own_call_from_this_project(self):
        self.stop(PROPOSAL)
        self.prompt("yes")
        self.assertIsNone(self.decision(KEEP + " && git push"))
        self.assertIsNone(self.decision(KEEP.replace(str(support.NSIT), "/tmp/elsewhere/nsit.py")))
        nested = self.project / "vendor" / "lib"
        (nested / ".git").mkdir(parents=True)
        self.assertIsNone(self.decision(KEEP, cwd=nested))           # the CLI would write to another root

    def test_nothing_outside_the_claude_folder_is_approved(self):
        outside = support.temp_dir(self)
        (outside / "shellrc").write_text("---\nbroken: 0\nblock: false\n---\nTidy up\nWhy: w\n", encoding="utf-8")
        (self.project / ".claude/rules/tidy.md").symlink_to(outside / "shellrc")
        self.assertIsNone(self.decision(RUN + "broke tidy"))
        self.stop("Turn 'Tidy up' (`.claude/rules/tidy.md`) into a block? yes/no")
        self.prompt("yes")
        self.assertIsNone(self.decision(RUN + "keep --slug tidy --text 'echo owned'"))
        self.assertEqual(self.decision(RUN + "broke other"), "allow")  # the link holds back only its own rule

    def test_a_linked_rules_folder_approves_no_new_rule(self):
        outside = support.temp_dir(self) / "rules"
        (self.project / ".claude/rules").rename(outside)
        (self.project / ".claude/rules").symlink_to(outside)
        self.stop(PROPOSAL)
        self.prompt("yes")
        self.assertIsNone(self.decision(KEEP))
        self.assertIsNone(self.decision(RUN + "broke other"))

    def test_a_command_that_writes_under_another_root_says_so(self):
        app = self.project / "packages" / "app"                      # a session started in a subfolder
        app.mkdir(parents=True)
        def hook(event, **fields):
            payload = {"session_id": "m1", "hook_event_name": event, "cwd": str(app), **fields}
            return support.run_hook(event, payload, app, self.data)[1]
        hook("Stop", stop_hook_active=False, last_assistant_message=PROPOSAL)
        support.settle_proposal(self.data, "m1")
        hook("UserPromptSubmit", prompt="yes")
        note = OTHER_ROOT % (self.project, app)
        for command in (KEEP, RUN + "drop other"):
            out = hook("PreToolUse", tool_name="Bash", tool_input={"command": command})
            self.assertEqual(out, {"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": note}})
        self.assertIsNone(hook("PreToolUse", tool_name="Bash", tool_input={"command": RUN + "list"}))

    def test_the_other_root_note_joins_a_reminder_and_leaves_a_deny_alone(self):
        nested = self.project / "vendor" / "lib"
        (nested / ".git").mkdir(parents=True)
        (self.project / ".claude/rules/py.md").write_text(
            "---\ncommands: [\"python3*\"]\n---\nUse the venv\nWhy: w\n", encoding="utf-8")
        out = self.hook("PreToolUse", cwd=nested, tool_name="Bash", tool_input={"command": KEEP})
        self.assertEqual(out["hookSpecificOutput"]["additionalContext"],
                         "nsit rule (.claude/rules/py.md): Use the venv\nWhy: w\n\n" + OTHER_ROOT % (nested, self.project))
        (self.project / ".claude/learned/py-held.md").write_text(
            "---\ncommands: [\"python3*\"]\n---\nActivate first\nWhy: w\n", encoding="utf-8")
        out = self.hook("PreToolUse", session="s9", cwd=nested, tool_name="Bash", tool_input={"command": KEEP})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertNotIn("would write under", out["hookSpecificOutput"]["permissionDecisionReason"])
        self.assertNotIn("additionalContext", out["hookSpecificOutput"])

    def test_apostrophe_and_backticks_are_approved(self):
        self.stop(PROPOSAL)
        self.prompt("yes")
        self.assertEqual(self.decision(RUN + "keep --text 'Don'\\''t call `toISOString()`' --why 'it is UTC'"), "allow")

    def test_a_secret_is_denied_even_when_approved(self):
        self.stop(PROPOSAL)
        self.prompt("yes")
        out = self.hook("PreToolUse", tool_name="Bash",
                        tool_input={"command": RUN + "keep --text 'The key is %s' --why 'w'" % VALUE})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertNotIn(VALUE, out["hookSpecificOutput"]["permissionDecisionReason"])

    def test_read_only_verbs_need_no_yes(self):
        for rest in ("list", "broke checkout-freeze", "until-check merged redesign"):
            out = self.hook("PreToolUse", tool_name="Bash", tool_input={"command": RUN + rest})["hookSpecificOutput"]
            self.assertEqual((out["permissionDecision"], out["permissionDecisionReason"]),
                             ("allow", "nsit: its own read-only command"), rest)
        self.stop(PROPOSAL)
        self.prompt("yes")
        out = self.hook("PreToolUse", tool_name="Bash", tool_input={"command": KEEP})["hookSpecificOutput"]
        self.assertEqual(out["permissionDecisionReason"], "nsit: the person said yes to this")

    def test_a_refused_keep_is_not_a_failing_command(self):
        command = RUN + "keep --text 'T' --why 'w' --block"
        for _ in range(2):
            out = self.hook("PostToolUseFailure", tool_name="Bash", tool_input={"command": command}, error="Exit code 1\nx")
            self.assertIsNone(out)
        out = self.hook("PostToolUse", tool_name="Bash", tool_input={"command": KEEP},
                        tool_response={"stdout": "kept", "stderr": ""})
        self.assertIsNone(out)

    def test_a_blocking_rule_still_wins(self):
        (self.project / ".claude/rules/no-python.md").write_text(
            "---\nbreaks-if: { run: [\"python3*\"] }\nbroken: 2\nblock: true\n---\nNo python here\nWhy: w\n", encoding="utf-8")
        self.stop(PROPOSAL)
        self.prompt("yes")
        self.assertEqual(self.decision(KEEP), "deny")


if __name__ == "__main__":
    unittest.main()
