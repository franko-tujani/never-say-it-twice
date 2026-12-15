from __future__ import annotations

import unittest

from tests import support


class StateHoldsNoCommandTextTest(unittest.TestCase):
    """What nsit keeps between sessions never holds a command's words or its error output."""

    def setUp(self):
        self.project = support.make_project(self, {"CLAUDE.md": "# Project\n", ".env": "API_KEY=abc123\n"})
        self.data = support.temp_dir(self)

    def fail_cmd(self, command, error="boom", session="s1"):
        payload = {"session_id": session, "hook_event_name": "PostToolUseFailure", "tool_name": "Bash",
                   "tool_input": {"command": command}, "cwd": str(self.project), "error": error}
        code, out, err = support.run_hook("PostToolUseFailure", payload, self.project, self.data)
        self.assertEqual(code, 0, err)
        return out

    def kept(self):
        return "\n".join(p.read_text(encoding="utf-8") for p in self.data.rglob("*") if p.is_file())

    def test_secret_shapes_no_pattern_knows(self):
        # made-up values in shapes the scrub patterns do not cover
        cases = [
            ("docker login -u me -p " + "Pa55" + "w0rdZZ", "Pa55" + "w0rdZZ"),
            ("./deploy.sh " + "s3cr3t" + "Positional1 --prod", "s3cr3t" + "Positional1"),
            ("vault login " + "hvs." + "CAESIabcdefghijkl", "CAESIabcdefghijkl"),
            ("my-cli --auth-token " + "abc123" + "xyz789 run", "abc123" + "xyz789"),
            ("curl -d '{\"token\":\"" + "tokIn" + "Json123\"}' https://x.example", "tokIn" + "Json123"),
            ("curl https://x.example/?sig=" + "zzSig" + "Value99", "zzSig" + "Value99"),
            ("./run.sh abc123", "abc123"),  # a .env value too short for the guard
        ]
        for i, (command, secret) in enumerate(cases):
            for session in ("a%d" % i, "b%d" % i, "c%d" % i):  # three sessions: the cross-session counter too
                self.fail_cmd(command, session=session)
                self.fail_cmd(command, session=session)
            self.assertNotIn(secret, self.kept(), command)

    def test_error_output_is_not_kept(self):
        self.fail_cmd("curl https://x.example", error="HTTP 401: invalid api key " + "Secret" + "InErrorLine1")
        self.fail_cmd("curl https://y.example", error="Error: Authorization: Bearer " + "ErrTok" + "12345678")
        kept = self.kept()
        self.assertNotIn("Secret" + "InErrorLine1", kept)
        self.assertNotIn("ErrTok" + "12345678", kept)
        self.assertNotIn("invalid api key", kept)

    def test_no_command_word_is_kept(self):
        self.fail_cmd("frobnicate --wibble wobble")
        self.fail_cmd("frobnicate --wibble wobble")
        kept = self.kept()
        for word in ("frobnicate", "wibble", "wobble"):
            self.assertNotIn(word, kept)

    def test_gate_state_holds_no_text(self):
        def hook(event, **fields):
            payload = {"session_id": "g1", "hook_event_name": event, "cwd": str(self.project), **fields}
            support.run_hook(event, payload, self.project, self.data)
        hook("Stop", stop_hook_active=False,
             last_assistant_message="Keep as a rule: 'Never frobnicate the wibble' (everywhere)? yes/no")
        hook("UserPromptSubmit", prompt="yes, and don't wobble either")
        hook("PreToolUse", tool_name="Bash", tool_input={"command": "frobnicate --wibble wobble"})
        kept = self.kept()
        for word in ("frobnicate", "wibble", "wobble", "Never", "either"):
            self.assertNotIn(word, kept)


if __name__ == "__main__":
    unittest.main()
