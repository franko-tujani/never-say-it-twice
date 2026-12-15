from __future__ import annotations

import subprocess
import sys
import unittest

from tests.support import USAGE_PY, claude_dir, row, usage_json


class UsageLogTest(unittest.TestCase):
    def setUp(self):
        self.r = usage_json(self, claude_dir(self, "usage"), "--since", "2026-11-30")

    def test_each_check_is_a_row(self):
        got = {h["key"]: (h["runs"], h["blocks"], h["overrides"], h.get("medianMs"), h.get("slowestMs"),
                          h["sessions"]) for h in self.r["hooks"]}
        self.assertEqual(got, {
            "pre-push limits": (2, 1, 1, 100, 120, ["s1"]),
            "pre-push wf": (2, 0, 0, 100, 120, []),
            "commit-msg wf": (1, 0, 0, 40, 40, []),
            "pre-bash terse-voice": (1, 0, 1, None, None, ["s1"])})

    def test_events_point_at_the_log_line(self):
        ev = {(e["hook"], e["kind"]): e for e in self.r["events"]}
        block, off = ev["pre-push limits", "block"], ev["pre-push limits", "override"]
        self.assertTrue(block["path"].endswith("usage/git-hooks.jsonl"))
        self.assertEqual((block["line"], off["line"], off["reason"]), (1, 2, "release hotfix"))
        self.assertTrue(ev["pre-bash terse-voice", "override"]["path"].endswith("usage/terse-voice.jsonl"))
        self.assertEqual(len(self.r["events"]), 3)        # line 4 is before the window

    def test_lines_that_are_not_records_are_unread(self):
        d = claude_dir(self)
        (d / "usage").mkdir()
        (d / "usage" / "a.jsonl").write_bytes(b"\n".join([
            b"{not json", b"\xff\xfe",
            b'{"time":"2026-12-02T09:00:00Z","hook":"pre-push","session":"s","durationMs":10}',
            b'{"time":"2026-12-02T09:01:00Z","hook":"pre-push","checks":{"limits":"maybe"}}',
            b'{"time":"2026-12-02T09:01:30Z","hook":"pre-push","checks":{}}',
            b'{"time":"yesterday","hook":"pre-push","checks":{"limits":"pass"}}',
            b'{"time":"2026-12-02T09:01:40Z","hook":"","checks":{"limits":"pass"}}',
            b'{"time":"2026-12-02T09:02:00Z","hook":"pre-push","checks":{"limits":"pass"},"session":"s"}',
            b'{"time":"2026-12-02T09:03:00Z","hook":"pre-push","checks":{"limits":"pass"},"durationMs":100}',
            b'{"time":"2026-12-02T09:04:00Z","hook":"pre-push","repo":"/tmp/\xff","checks":{"limits":"pass"}}',
            b""]))
        (d / "usage" / "notes.txt").write_text("not a log")
        (d / "usage" / "old").mkdir()
        (d / "usage" / "old" / "b.jsonl").write_text("{not json\n")
        r = usage_json(self, d, "--since", "2026-11-30")
        self.assertEqual(r["unread"], {"records": 7, "files": 1})
        h = row(self, r, "pre-push limits")
        self.assertEqual((len(r["hooks"]), h["runs"], h["medianMs"], h["slowestMs"]), (1, 3, 100, 100))

    def test_a_refusal_outside_a_session_lists_no_session(self):   # review focus 5
        d = claude_dir(self)
        (d / "usage").mkdir()
        (d / "usage" / "a.jsonl").write_text(
            '{"time":"2026-12-02T09:00:00Z","hook":"pre-push","checks":{"limits":"refused"},"session":""}\n')
        r = usage_json(self, d, "--since", "2026-11-30")
        self.assertEqual(row(self, r, "pre-push limits")["sessions"], [])
        self.assertNotIn("session", r["events"][0])

    def test_an_optional_field_of_the_wrong_type_is_ignored(self):
        d = claude_dir(self)
        (d / "usage").mkdir()
        (d / "usage" / "a.jsonl").write_text("\n".join([
            '{"time":"2026-12-02T09:00:00Z","hook":"pre-push","checks":{"lint":"refused"},"session":"s1",'
            '"durationMs":"120"}',
            '{"time":"2026-12-02T09:01:00Z","hook":"pre-push","checks":{"lint":"off"},"session":7,'
            '"reason":["x"],"durationMs":12.5}',
            '{"time":"2026-12-02T09:02:00Z","hook":"pre-push","checks":{"lint":"refused"},"session":0,'
            '"reason":false,"durationMs":true}']) + "\n")
        r = usage_json(self, d, "--since", "2026-11-30")
        h = row(self, r, "pre-push lint")
        self.assertEqual((h["runs"], h["blocks"], h["overrides"], h["sessions"]), (3, 2, 1, ["s1"]))
        self.assertNotIn("medianMs", h)
        self.assertEqual(r["unread"], {"records": 0, "files": 0})
        self.assertEqual([sorted(set(e) - {"kind", "hook", "path", "line", "time"}) for e in r["events"]],
                         [["session"], [], []])

    def test_a_reader_that_stops_early_gets_no_traceback(self):   # review focus 4
        d = claude_dir(self)
        (d / "usage").mkdir()
        (d / "usage" / "a.jsonl").write_text("".join(
            '{"time":"2026-12-02T09:00:00Z","hook":"hook-%04d","checks":{"c":"pass"}}\n' % i for i in range(3000)))
        for flag, first in (("", "Usage since 2026-11-30\n"), ("--json", "{\n")):
            proc = subprocess.run(
                f'"{sys.executable}" "{USAGE_PY}" --claude-dir "{d}" --since 2026-11-30 {flag} | head -1',
                shell=True, capture_output=True, text=True)
            self.assertEqual((proc.stdout, proc.stderr), (first, ""), flag)


if __name__ == "__main__":
    unittest.main()
