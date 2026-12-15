from __future__ import annotations

import unittest

from tests import support

VALUE = "abcd" + "1234efgh"
TOKEN = "ghp_" + "A" * 36


class SecretGuardTest(unittest.TestCase):
    def setUp(self):
        self.project = support.make_project(self, {".env": "API_KEY=%s\n" % VALUE, "CLAUDE.md": "# Project\n"})
        self.data = support.temp_dir(self)

    def hook(self, event, tool, tool_input, extra=None):
        payload = {"session_id": "s1", "hook_event_name": event, "tool_name": tool,
                   "tool_input": tool_input, "cwd": str(self.project)}
        payload.update(extra or {})
        code, out, err = support.run_hook(event, payload, self.project, self.data)
        self.assertEqual(code, 0, err)
        return out

    def pre(self, tool, tool_input):
        return self.hook("PreToolUse", tool, tool_input)

    def assert_denied(self, out, label):
        decision = out["hookSpecificOutput"]
        self.assertEqual(decision["permissionDecision"], "deny")
        reason = decision["permissionDecisionReason"]
        self.assertIn(label, reason)
        self.assertNotIn(VALUE, reason)
        self.assertNotIn(TOKEN, reason)

    def test_write_rule_with_env_value_denied(self):
        out = self.pre("Write", {"file_path": str(self.project / ".claude/learned/x.md"),
                                 "content": "The key is %s.\n" % VALUE})
        self.assert_denied(out, "a value from .env")

    def test_edit_claude_md_with_token_denied(self):
        out = self.pre("Edit", {"file_path": str(self.project / "CLAUDE.md"),
                                "old_string": "# Project", "new_string": "token " + TOKEN})
        self.assert_denied(out, "a token pattern")

    def test_multiedit_checks_each_edit(self):
        out = self.pre("MultiEdit", {"file_path": str(self.project / "CLAUDE.md"), "edits": [
            {"old_string": "a", "new_string": "fine"},
            {"old_string": "b", "new_string": "token " + TOKEN}]})
        self.assert_denied(out, "a token pattern")

    def test_rule_naming_a_variable_allowed(self):
        out = self.pre("Write", {"file_path": str(self.project / ".claude/rules/db.md"),
                                 "content": "Set DB_PASSWORD in .env.\n"})
        self.assertIsNone(out)

    def test_same_content_elsewhere_allowed(self):
        out = self.pre("Write", {"file_path": str(self.project / "src/config.ts"), "content": VALUE})
        self.assertIsNone(out)

    def test_bash_append_secret_to_claude_md_denied(self):
        out = self.pre("Bash", {"command": 'echo "key is %s" >> CLAUDE.md' % VALUE})
        self.assert_denied(out, "a value from .env")

    def test_bash_append_plain_text_to_claude_md_allowed(self):
        out = self.pre("Bash", {"command": 'echo "use make unit" >> CLAUDE.md'})
        self.assertIsNone(out)

    def test_bash_secret_elsewhere_not_guarded(self):
        self.assertIsNone(self.pre("Bash", {"command": 'echo "%s" > src/config.txt' % VALUE}))
        self.assertIsNone(self.pre("Bash", {"command": 'echo "%s" > /tmp/x' % VALUE}))
        self.assertIsNone(self.pre("Bash", {"command": 'echo "%s"' % VALUE}))

    def test_failed_command_secret_never_stored(self):
        bearer = "x" * 24
        password = "abcd" + "1234efgh"
        self.hook("PostToolUseFailure", "Bash",
                  {"command": 'curl -H "Authorization: Bearer %s" https://x' % bearer},
                  {"error": "401 Unauthorized"})
        self.hook("PostToolUseFailure", "Bash",
                  {"command": "DB_PASSWORD=%s ./run" % password}, {"error": "boom"})
        files = [p for p in self.data.rglob("*") if p.is_file()]
        self.assertTrue((self.data / "sessions" / "s1.json").is_file(), "no session file stored")
        for path in files:
            text = path.read_text(encoding="utf-8")
            self.assertNotIn(bearer, text)
            self.assertNotIn(password, text)

    def test_curl_credentials_and_commented_env_value_never_stored(self):
        commented = "zyxw" + "9876vuts"
        (self.project / ".env").write_text("API_KEY=%s\nSTRIPE_KEY=%s  # live key\n" % (VALUE, commented),
                                           encoding="utf-8")
        user_password = "pa55" + "word42"
        header_key = "k3y" + "v4lue99"
        ssh_password = "ssh" + "pa55wd"
        body_value = "b0dy" + "v4lue7"
        commands = [
            "curl -u admin:%s https://x" % user_password,
            'curl -H "X-Api-Key: %s" https://x' % header_key,
            "sshpass -p %s ssh host" % ssh_password,
            "gh secret set FOO --body %s" % body_value,
            "./pay --amount 1 %s" % commented,
        ]
        for command in commands:
            self.hook("PostToolUseFailure", "Bash", {"command": command},
                      {"error": "rejected %s" % commented})
        session = (self.data / "sessions" / "s1.json").read_text(encoding="utf-8")
        self.assertNotIn("rejected", session)  # no error output is kept at all
        for path in [p for p in self.data.rglob("*") if p.is_file()]:
            text = path.read_text(encoding="utf-8")
            for secret in (user_password, header_key, ssh_password, body_value, commented):
                self.assertNotIn(secret, text)


if __name__ == "__main__":
    unittest.main()
