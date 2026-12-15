from __future__ import annotations

import json
import os
import unittest
from datetime import datetime
from pathlib import Path

from tests.support import EDIT, claude_dir, row, run_usage, usage_json, write_transcript

SINCE = ("--since", "2026-11-30")


def write_lines(claude: Path, name: str, lines: list) -> None:
    path = claude / "projects" / "-p" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def attachment(sec: str, kind: str, hook_name: str, rest: str) -> str:
    return ('{"type":"attachment","sessionId":"s","timestamp":"2026-12-01T10:%s","attachment":{"type":"%s",'
            '"hookName":"%s","hookEvent":"%s",%s}}' % (sec, kind, hook_name, hook_name.split(":")[0], rest))


def command(name: str) -> dict:
    return {"type": "user", "message": {"role": "user", "content": "<command-name>/%s</command-name>" % name}}


def listing(*names: str) -> dict:
    return {"type": "attachment", "attachment": {"type": "skill_listing", "names": list(names)}}


class FixtureCountsTest(unittest.TestCase):
    def setUp(self):
        self.r = usage_json(self, claude_dir(self, "settings.json", "projects"), *SINCE)

    def test_rows_from_settings_and_transcripts(self):
        want = {  # key: (runs, blocks, errors, cancelled, overrides, rules, medianMs, slowestMs, sessions)
            "PreToolUse:Bash wf hook pre-bash": (3, 1, 0, 0, 0, {"task-gate": 1}, None, None, ["s1"]),
            "PreToolUse:Bash check-gh-names": (3, 0, 0, 0, 0, None, None, None, []),
            EDIT: (1, 0, 0, 0, 0, None, None, None, []),
            "PreToolUse:Read( lint": (0, 0, 0, 0, 0, None, None, None, []),
            "PreToolUse python3 pretooluse.py": (2, 0, 0, 0, 0, None, 40, 50, []),
            "SessionStart:startup|resume|clear wf hook session-start": (1, 0, 1, 0, 0, None, 16, 16, []),
            "UserPromptSubmit sonar hook claude-prompt-submit": (1, 0, 0, 1, 0, None, 60000, 60000, []),
            "Stop wf hook stop": (2, 1, 0, 0, 0, {"task-flow": 1}, 40, 41, ["s1"]),
            "PreToolUse:Bash unattributed": (0, 1, 0, 0, 0, {"terse-voice": 1}, None, None, ["s1"]),
            "PreToolUse:Edit unattributed": (0, 1, 0, 0, 0, {"task-flow": 1}, None, None, ["s1"]),
        }
        got = {h["key"]: (h["runs"], h["blocks"], h["errors"], h["cancelled"], h["overrides"], h.get("rules"),
                          h.get("medianMs"), h.get("slowestMs"), h["sessions"]) for h in self.r["hooks"]}
        self.assertEqual(got, want)

    def test_a_row_keeps_the_field_order(self):
        self.assertEqual(list(row(self, self.r, "Stop wf hook stop")), [
            "key", "runs", "blocks", "errors", "cancelled", "overrides", "rules", "medianMs", "slowestMs",
            "sessions"])
        block = [e for e in self.r["events"] if e["kind"] == "block"][0]
        self.assertEqual(list(block), ["kind", "hook", "rule", "session", "path", "line", "time"])
        self.assertEqual(block["time"], "2026-12-01T10:00:06Z")

    def test_rows_are_sorted_by_blocks_then_runs_then_key(self):
        keys = [(-h["blocks"], -h["runs"], h["key"]) for h in self.r["hooks"]]
        self.assertEqual(keys, sorted(keys))

    def test_skills_unread_and_events(self):
        self.assertEqual(self.r["skills"], [
            {"name": "standup", "byClaude": 0, "byUser": 1, "sessions": ["s1"]},
            {"name": "terse-voice", "byClaude": 1, "byUser": 0, "sessions": ["s1"]}])
        self.assertEqual(self.r["unread"], {"records": 2, "files": 1})
        ev = self.r["events"]
        self.assertEqual([e["kind"] for e in ev].count("block"), 4)
        self.assertEqual([(e["kind"], e["line"]) for e in ev if e["kind"] in ("error", "cancelled")],
                         [("error", 11), ("cancelled", 12)])
        self.assertEqual([e["time"] for e in ev], sorted(e["time"] for e in ev))
        self.assertTrue(all(e["path"].endswith("s1.jsonl") and e["session"] == "s1" for e in ev))

    def test_a_typed_shell_command_is_neither_prompt_nor_override(self):
        self.assertEqual(sum(h["overrides"] for h in self.r["hooks"]), 0)
        self.assertNotIn("terse-skip", json.dumps(self.r))


class CountsTest(unittest.TestCase):
    def test_a_stop_hook_counts_once(self):
        d = claude_dir(self)
        cmd = r'"command":"python3 \"${CLAUDE_PLUGIN_ROOT}/hooks/stop.py\""'
        write_lines(d, "s.jsonl", [
            attachment("00:01Z", "hook_success", "Stop", cmd + ',"durationMs":56'),
            '{"type":"system","sessionId":"s","timestamp":"2026-12-01T10:00:02Z","subtype":"stop_hook_summary",'
            '"hookInfos":[{%s,"durationMs":56}]}' % cmd,
            attachment("01:01Z", "hook_non_blocking_error", "Stop", cmd + ',"durationMs":70'),
            '{"type":"system","sessionId":"s","timestamp":"2026-12-01T10:01:02Z","subtype":"stop_hook_summary",'
            '"hookInfos":[{%s,"durationMs":70}]}' % cmd])
        got = row(self, usage_json(self, d, *SINCE), "Stop python3 stop.py")
        self.assertEqual((got["runs"], got["errors"], got["medianMs"], got["slowestMs"]), (2, 1, 63, 70))

    def test_plugin_hooks_get_their_own_rows(self):
        d = claude_dir(self)
        (d / "settings.json").write_text(
            '{"hooks":{"PostToolUse":[{"matcher":"Bash","hooks":[{"command":"/nix/store/abc-wf/bin/wf hook post"}]}]}}')
        cmd = r'"command":"python3 \"${CLAUDE_PLUGIN_ROOT}/hooks/posttooluse.py\""'
        write_lines(d, "s.jsonl", [
            attachment("00:01Z", "hook_success", "PostToolUse:Bash", cmd + ',"durationMs":5'),
            attachment("00:02Z", "hook_success", "PostToolUse:Read", cmd + ',"durationMs":7'),
            attachment("00:03Z", "hook_cancelled", "PostToolUse:Bash", '"toolUseID":"t1"')])
        r = usage_json(self, d, *SINCE)
        self.assertEqual(len(r["hooks"]), 3)
        plugin = row(self, r, "PostToolUse python3 posttooluse.py")
        self.assertEqual((plugin["runs"], plugin["slowestMs"]), (2, 7))
        bare = row(self, r, "PostToolUse (no command)")
        self.assertEqual((bare["runs"], bare["cancelled"]), (1, 1))
        self.assertEqual(row(self, r, "PostToolUse:Bash wf hook post")["cancelled"], 0)

    def test_files_older_than_the_window_are_not_opened(self):
        d = claude_dir(self, "settings.json", "projects")
        old = datetime(2026, 11, 29).timestamp()
        for path in (d / "projects").rglob("*.jsonl"):
            os.utime(str(path), (old, old))
        r = usage_json(self, d, *SINCE)
        self.assertEqual((r["skills"], r["unread"]), ([], {"records": 0, "files": 0}))
        self.assertEqual(row(self, r, "PreToolUse:Bash wf hook pre-bash")["runs"], 0)

    @unittest.skipIf(os.geteuid() == 0, "root opens any file")
    def test_a_transcript_that_cannot_be_opened_is_unread(self):
        d = claude_dir(self, "settings.json", "projects")
        two = d / "projects" / "-p-two"
        two.mkdir()
        os.symlink(str(two / "gone"), str(two / "vanished.jsonl"))   # vanished: skipped
        (two / "locked.jsonl").write_text("{}\n")
        (two / "locked.jsonl").chmod(0)
        r = usage_json(self, d, *SINCE)
        self.assertEqual(r["unread"], {"records": 3, "files": 2})    # the fixture's 2 in 1, and the locked file
        self.assertEqual(row(self, r, "PreToolUse:Bash wf hook pre-bash")["runs"], 3)

    def test_a_command_counts_as_a_skill_only_when_listed(self):
        # b has no listing in the window, so it takes every listing's names; "clear" is in none.
        d = claude_dir(self)
        write_transcript(d, "a", [listing("standup"), command("standup")])
        write_transcript(d, "b", [command("clear"), command("standup")])
        write_transcript(d, "c", [listing("worklog"), command("standup")])
        self.assertEqual(usage_json(self, d, *SINCE)["skills"], [
            {"name": "standup", "byClaude": 0, "byUser": 2, "sessions": ["a", "b"]}])

    def test_a_settings_file_of_the_wrong_shape_is_one_line(self):   # review focus 2
        for text in ("[]", '{"hooks": {"PreToolUse": "x"}}', "{not json"):
            d = claude_dir(self)
            (d / "settings.json").write_text(text)
            code, out, err = run_usage(["--json"], d)
            self.assertEqual((code, out), (1, ""), text)
            self.assertEqual(len(err.splitlines()), 1, err)
            self.assertIn("settings.json", err)


if __name__ == "__main__":
    unittest.main()
