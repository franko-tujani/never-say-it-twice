from __future__ import annotations

import json
import os
import unittest
from datetime import datetime, timedelta, timezone

from tests.support import SCRIPTS, claude_dir, run_usage, usage_json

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
        home, other = claude_dir(self), claude_dir(self)
        for folder, command in ((home / ".claude", "from-home"), (other, "from-env")):
            folder.mkdir(exist_ok=True)
            (folder / "settings.json").write_text(json.dumps({"hooks": {"Stop": [{"hooks": [{"command": command}]}]}}))
        for env, key in (({"HOME": str(home), "CLAUDE_CONFIG_DIR": str(other)}, "Stop from-env"),
                         ({"HOME": str(home)}, "Stop from-home")):
            code, out, _ = run_usage(SINCE + ["--json"], None, env=env)
            self.assertEqual((code, [h["key"] for h in json.loads(out)["hooks"]]), (0, [key]), env)

    def test_an_empty_folder_argument_is_a_wrong_call(self):
        home = claude_dir(self)   # never the real folder, whatever the script does with the empty name
        for args in (["--claude-dir", ""], ["--claude-dir="]):
            code, out, err = run_usage(args, None, env={"HOME": str(home)})
            self.assertEqual((code, out), (64, ""), args)
            self.assertIn(USAGE, err, args)

    def test_since_counts_days_back_from_now_and_defaults_to_30(self):
        d = claude_dir(self)
        (d / "usage").mkdir()
        now = datetime.now(timezone.utc)
        (d / "usage" / "a.jsonl").write_text("".join(
            '{"time":"%s","hook":"h","checks":{"c":"pass"}}\n' % (now - timedelta(days=n)).strftime("%Y-%m-%dT%H:%M:%SZ")
            for n in (2, 20, 40)))
        runs = [([h["runs"] for h in usage_json(self, d, *args)["hooks"]]) for args in ((), ("--since", "1d"), ("--since", "50d"))]
        self.assertEqual(runs, [[2], [], [3]])

    def test_a_run_writes_no_bytecode(self):
        cache = claude_dir(self)
        env = {"PYTHONPYCACHEPREFIX": str(cache), "PYTHONDONTWRITEBYTECODE": ""}
        code, _, _ = run_usage(SINCE, claude_dir(self), env=env)
        # the interpreter caches its own library there; the plugin's modules must not follow
        self.assertEqual((code, [p.name for p in cache.rglob("*") if SCRIPTS.name in p.parts and p.is_file()]), (0, []))


if __name__ == "__main__":
    unittest.main()
