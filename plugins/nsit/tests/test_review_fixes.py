from __future__ import annotations

import os
import subprocess
import threading
import time
import unittest
from pathlib import Path

from tests import support
from nsitlib import match, rules, secrets

ROOT = Path("/project")

LEARNED = """---
commands: ["npm run e2e*"]
---
Run e2e tests headless.
Why: CI has no display.
"""
BLOCK_UNTIL = """---
breaks-if: { edit: ["src/pay/**"] }
until: { merged: "%s" }
broken: 2
block: true
---
Leave the payment code alone.
Why: it is being rewritten.
"""


def git(project, *args):
    subprocess.run(["git", "-c", "commit.gpgsign=false", *args], cwd=str(project), check=True, capture_output=True)


class HoldTest(unittest.TestCase):
    def test_a_hold_that_cannot_be_remembered_is_only_a_reminder(self):
        project = support.make_project(self, {".claude/learned/e2e.md": LEARNED})
        data = support.temp_dir(self)
        (data / "sessions").write_text("not a folder", encoding="utf-8")  # session state can't be saved
        payload = {"session_id": "s1", "hook_event_name": "PreToolUse", "tool_name": "Bash",
                   "tool_input": {"command": "npm run e2e"}, "cwd": str(project)}
        for _ in range(2):  # never a deny: a hold that can't be marked shown would repeat forever
            code, out, err = support.run_hook("PreToolUse", payload, project, data)
            self.assertEqual(code, 0, err)
            self.assertIn("Run e2e tests headless.", out["hookSpecificOutput"]["additionalContext"])


class MatchingKeepsWhatWorkedTest(unittest.TestCase):
    def test_a_glob_that_names_the_wrapper_still_matches_in_a_chain(self):
        for glob, command in [("sudo apt*", "cd /x && sudo apt install foo"),
                              ("timeout 60 npm test*", "cd app && timeout 60 npm test"),
                              ("git -C app *", "cd x && git -C app status"),
                              ("env NODE_ENV=test npm test*", "cd x && env NODE_ENV=test npm test"),
                              ("/usr/local/bin/foo*", "cd x && /usr/local/bin/foo --bar"),
                              ("time make*", "cd x && time make all"),
                              ("git *", "cd x && git --version")]:
            self.assertTrue(match.command_matches([glob], command), glob)

    def test_a_heredoc_fed_to_a_shell_is_commands(self):
        self.assertTrue(match.command_matches(["rm -rf*"], "bash <<'EOF'\nrm -rf build\nEOF"))
        self.assertTrue(match.command_matches(["rm -rf*"], "ssh host <<EOF\nrm -rf /srv/app\nEOF"))
        self.assertFalse(match.command_matches(["rm -rf*"], "cat <<EOF > notes.md\nrm -rf build\nEOF"))

    def test_two_angle_brackets_that_are_no_heredoc(self):
        self.assertTrue(match.command_matches(
            ["git push*"], 'git commit -m "use <<EOF in docs"\nls\ngit push --force'))
        self.assertTrue(match.command_matches(["git push*"], "echo $((1<<n))\ngit push"))
        self.assertTrue(match.command_matches(
            ["git push*"], 'git commit -m "$(cat <<\'EOF\'\nfix: it\'s done\nEOF\n)" && git push'))

    def test_small_unwrap_cases(self):
        self.assertEqual(match.command_segments("command -v git"), ["command -v git"])
        self.assertEqual(match.command_segments("bash build.sh -c test"), ["bash build.sh -c test"])


class GuardPrecisionTest(unittest.TestCase):
    def test_ordinary_lines_are_not_secrets(self):
        for text in ('breaks-if: { run: ["npm run token:rotate2*"] }', 'commands: ["npm run auth:token:refresh2"]',
                     "token: expires30d", "tokenUrl: https://auth.example.com/oauth2/token",
                     "secretName: my-app-secret-v2", "password: min-length-12-chars",
                     "secret: s3://bucket-name2/key", "Why: passwords:   reset-v2-flow is manual"):
            self.assertIsNone(secrets.find_secret(text, Path("/nowhere")), text)

    def test_a_long_hyphenated_line_is_scanned_quickly(self):
        started = time.monotonic()
        secrets.find_secret("-token" * 800, Path("/nowhere"))
        secrets.find_secret("my-token-name-" * 357, Path("/nowhere"))
        self.assertLess(time.monotonic() - started, 2)

    def test_env_is_a_source_only_for_a_command_that_reads_it(self):
        project = support.make_project(self, {"CLAUDE.md": "# P\n", ".env": "A=1\n"})
        data = support.temp_dir(self)

        def pre(command):
            payload = {"session_id": "s1", "hook_event_name": "PreToolUse", "tool_name": "Bash",
                       "tool_input": {"command": command}, "cwd": str(project)}
            return support.run_hook("PreToolUse", payload, project, data)[1]
        self.assertIsNone(pre("cat >> CLAUDE.md <<'EOF'\n## Setup\ncp .env.example .env\nEOF"))
        self.assertIsNone(pre("echo Copy .env.example to .env >> CLAUDE.md"))
        self.assertIsNotNone(pre("cat .env | tee -a CLAUDE.md"))


class RuleRewriteTest(unittest.TestCase):
    def test_parallel_bumps_never_tear_the_file(self):
        project = support.make_project(self, {".claude/rules/r.md": BLOCK_UNTIL % "x"})
        path = project / ".claude/rules/r.md"

        def bump():
            for _ in range(5):
                rule = rules.find_rule(project, "r")
                if rule is not None:
                    rules.bump_broken(rule)
        threads = [threading.Thread(target=bump) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        text = path.read_text(encoding="utf-8")
        self.assertIn('breaks-if: { edit: ["src/pay/**"] }', text)
        self.assertIn("Leave the payment code alone.", text)
        self.assertEqual([p.name for p in path.parent.iterdir()], ["r.md"])  # no temp file left behind

    def test_a_symlinked_rule_file_stays_a_link(self):
        project = support.make_project(self, {"shared/r.md": BLOCK_UNTIL % "x"})
        os.makedirs(str(project / ".claude/rules"))
        os.symlink(str(project / "shared/r.md"), str(project / ".claude/rules/r.md"))
        rules.bump_broken(rules.find_rule(project, "r"))
        self.assertTrue((project / ".claude/rules/r.md").is_symlink())
        self.assertIn("broken: 3", (project / "shared/r.md").read_text(encoding="utf-8"))


class MergedForSureTest(unittest.TestCase):
    """Enforcement stops only when the merge is certain; a branch that is missing or has no work yet
    leaves the rule blocking (session start still lists it)."""

    def setUp(self):
        self.project = support.make_project(self, {".claude/rules/pay.md": BLOCK_UNTIL % "feat/pay-v2",
                                                   "src/pay/a.py": "x\n"})
        self.data = support.temp_dir(self)

    def denied(self):
        payload = {"session_id": "s1", "hook_event_name": "PreToolUse", "tool_name": "Edit",
                   "cwd": str(self.project), "tool_input": {"file_path": str(self.project / "src/pay/a.py"),
                                                              "old_string": "x", "new_string": "y"}}
        out = support.run_hook("PreToolUse", payload, self.project, self.data)[1]
        return bool(out) and out["hookSpecificOutput"].get("permissionDecision") == "deny"

    def test_missing_fresh_and_merged(self):
        self.assertTrue(self.denied())                       # no such branch: not a merge
        git(self.project, "branch", "feat/pay-v2")
        self.assertTrue(self.denied())                       # a branch with no work of its own yet
        git(self.project, "checkout", "-q", "feat/pay-v2")
        (self.project / "src/pay/b.py").write_text("new\n")
        git(self.project, "add", "-A")
        git(self.project, "commit", "-q", "-m", "pay v2")
        git(self.project, "checkout", "-q", "main")
        self.assertTrue(self.denied())                       # work not merged
        git(self.project, "merge", "-q", "--no-ff", "feat/pay-v2", "-m", "merge pay v2")
        self.assertFalse(self.denied())                      # merged: the rule is over


if __name__ == "__main__":
    unittest.main()
