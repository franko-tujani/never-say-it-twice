from __future__ import annotations

import json
import unittest

from tests.support import FIXTURE, claude_dir, run_usage, usage_json


class TableTest(unittest.TestCase):
    def test_the_table_for_the_fixture(self):
        code, out, _ = run_usage(["--since", "2026-11-30"], claude_dir(self, "settings.json", "projects", "usage"))
        self.assertEqual((code, out), (0, (FIXTURE / "report.txt").read_text()))

    def test_sessions_lists_each_session_with_its_transcript(self):
        d = claude_dir(self, "settings.json", "projects", "usage")
        _, out, _ = run_usage(["--since", "2026-11-30", "--sessions"], d)
        self.assertIn("s1  " + str(d / "projects" / "-p-one" / "s1.jsonl"), out)

    def test_a_long_key_is_cut_in_the_table_only(self):
        key = "SessionStart command -v python3 || { echo " + "x" * 40 + "; }; python3 nsit.py SessionStart"
        d = claude_dir(self)
        (d / "settings.json").write_text(json.dumps({"hooks": {"SessionStart": [{"hooks": [
            {"command": key[len("SessionStart "):]}]}]}}))
        _, out, _ = run_usage(["--since", "2026-11-30"], d)
        self.assertIn(key[:59] + "…  ", out)
        self.assertNotIn(key, out)
        self.assertEqual(usage_json(self, d, "--since", "2026-11-30")["hooks"][0]["key"], key)


if __name__ == "__main__":
    unittest.main()
