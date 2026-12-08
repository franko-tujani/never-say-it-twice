from __future__ import annotations

import sys
import unittest
from pathlib import Path

from tests import support
from nsitlib import secrets

ROOT = Path("/nowhere")  # no .env files: only the shapes decide


def fake(*parts: str) -> str:
    """Made-up values, joined at run time so no scanner reads this file as holding a secret."""
    return "".join(parts)


class GuardShapesTest(unittest.TestCase):
    def test_tokens_of_more_vendors(self):
        for value in (fake("sk_", "live_", "4eC39HqLyjWDarjtT1zdp7dc"),
                      fake("eyJ", "hbGciOiJIUzI1NiJ9", ".", "eyJzdWIiOiIxMjM0NTY3ODkwIn0", ".", "SflKxwRJSMeKKF2QT4fwpM"),
                      fake("AIza", "SyA-1234567890abcdefghijklmnopqrstu"),
                      fake("glpat", "-", "abcdefghij0123456789"),
                      fake("hvs", ".", "CAESIabcdefghijklmnopqrst")):
            self.assertIsNotNone(secrets.find_secret("the key is %s for staging" % value, ROOT), value[:6])

    def test_assignments_in_lowercase_json_and_yaml(self):
        for text in ('{"apiKey": "%s"}' % fake("abcd1234", "efgh5678"),
                     'password = "%s"' % fake("Tr0ub4dor3", "xyz"),
                     "db_password: %s" % fake("s3cret", "Value99"),
                     "auth_token=%s" % fake("9f8e7d6c", "5b4a3210")):
            self.assertIsNotNone(secrets.find_secret(text, ROOT), text[:14])

    def test_pointers_to_a_secret_are_not_secrets(self):
        for text in ("password: stored-in-keychain", "api_key: process.env.API_KEY", "token: see .env",
                     "The API key is in `.env` as `PAYMENT_KEY`.", "secret_key_base: <%= ENV['SECRET'] %>",
                     "SOPS_AGE_KEY_FILE=~/.config/sops/age/keys.txt", "SSH_AUTH_SOCK=/run/user/1000/gnupg/S.gpg-agent.ssh",
                     "PASSWORD_STORE_DIR=./secrets/store", "AUTH_MODE=mock", "token_ttl: 3600",
                     "said-on: 2026-12-08", "commands: [\"npm run e2e*\"]"):
            self.assertIsNone(secrets.find_secret(text, ROOT), text)

    @unittest.skipUnless(sys.platform == "darwin", "the default macOS disk ignores letter case")
    def test_instruction_files_in_another_letter_case(self):
        self.assertTrue(secrets.is_instruction_file("claude.md"))
        self.assertTrue(secrets.is_instruction_file(".claude/Rules/x.md"))


class EnvFileCopiedTest(unittest.TestCase):
    """A shell command that pours an .env file into an instruction file never names the value."""

    def setUp(self):
        self.project = support.make_project(self, {"CLAUDE.md": "# P\n", ".env": "API_KEY=%s\n" % fake("zz11", "yy22xx33")})
        self.data = support.temp_dir(self)

    def pre(self, command):
        payload = {"session_id": "s1", "hook_event_name": "PreToolUse", "tool_name": "Bash",
                   "tool_input": {"command": command}, "cwd": str(self.project)}
        code, out, err = support.run_hook("PreToolUse", payload, self.project, self.data)
        self.assertEqual(code, 0, err)
        return out

    def test_denied(self):
        for command in ("cat .env >> CLAUDE.md", "cp .env .claude/rules/env.md",
                        "grep API .env >> .claude/learned/keys.md", "cat web/.env.local > CLAUDE.md"):
            out = self.pre(command)
            self.assertIsNotNone(out, command)
            self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny", command)

    def test_allowed(self):
        for command in ("cat .env.example >> CLAUDE.md", 'echo "keys live in .env" >> CLAUDE.md',
                        "cat .env > /dev/null", "cat notes.txt >> CLAUDE.md"):
            self.assertIsNone(self.pre(command), command)


if __name__ == "__main__":
    unittest.main()
