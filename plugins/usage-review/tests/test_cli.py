from __future__ import annotations

import json
import unittest

from tests.support import claude_dir, run_usage, usage_json

SINCE = ["--since", "2026-11-30"]
USAGE = "usage: usage.py [--since <n>d|YYYY-MM-DD] [--sessions] [--json] [--claude-dir <path>]"


class CommandLineTest(unittest.TestCase):
    def test_empty_folder_gives_an_empty_report(self):
        r = usage_json(self, claude_dir(self), *SINCE)
        self.assertEqual(list(r), ["since", "hooks", "skills", "events", "unread"])
        self.assertEqual((r["hooks"], r["skills"], r["events"]), ([], [], []))
        self.assertEqual(r["unread"], {"records": 0, "files": 0})
        self.assertTrue(r["since"].startswith("2026-11-30T00:00:00"))

    def test_a_folder_that_does_not_exist_is_empty_too(self):
        code, out, err = run_usage(SINCE + ["--json"], claude_dir(self) / "gone")
        self.assertEqual((code, json.loads(out)["hooks"], err), (0, [], ""))

    def test_text_for_an_empty_folder(self):
        code, out, _ = run_usage(SINCE, claude_dir(self))
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines(), [
            "Usage since 2026-11-30", "",
            "hook  runs  blocks  block %  errors  cancelled  overrides  median ms  slowest ms  sessions", "",
            "skill  by Claude  by user  sessions", "",
            "unread: 0 records in 0 files"])

    def test_wrong_calls_exit_64_with_the_usage_line(self):
        for args in (["--since", "30"], ["--since", "d"], ["--since", "-1d"], ["--since", "2026-13-01"],
                     ["--x"], ["extra"]):
            code, out, err = run_usage(args, claude_dir(self))
            self.assertEqual((code, out), (64, ""), args)
            self.assertIn(USAGE, err, args)

    def test_the_folder_comes_from_the_environment_then_from_home(self):
        home = claude_dir(self)
        (home / ".claude").mkdir()
        for env in ({"CLAUDE_CONFIG_DIR": str(home / ".claude")}, {"HOME": str(home)}):
            code, out, _ = run_usage(SINCE + ["--json"], None, env=env)
            self.assertEqual((code, json.loads(out)["hooks"]), (0, []), env)


if __name__ == "__main__":
    unittest.main()
