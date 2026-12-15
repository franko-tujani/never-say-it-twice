from __future__ import annotations

import unittest
from pathlib import Path
from typing import Optional

from tests.support import EDIT, claude_dir, hook_success, refusal, row, run_usage, usage_json, write_transcript


class OwnersTest(unittest.TestCase):
    def test_owners_send_a_block_to_its_hook(self):
        r = usage_json(self, claude_dir(self, "settings.json", "projects", "usage"), "--since", "2026-11-30")
        bash, edit = row(self, r, "PreToolUse:Bash wf hook pre-bash"), row(self, r, EDIT)
        self.assertEqual((bash["blocks"], bash["rules"]), (2, {"task-gate": 1, "terse-voice": 1}))
        self.assertEqual((edit["blocks"], edit["rules"]), (1, {"task-flow": 1}))
        self.assertFalse([h["key"] for h in r["hooks"] if h["key"].endswith("unattributed")])

    def nsit_and_other(self, owners: Optional[str] = None) -> Path:
        """Two plugin hooks on PreToolUse, then a refusal that names the rule `nsit` and no command."""
        d = claude_dir(self)
        write_transcript(d, "s", [
            hook_success("PreToolUse:Edit", 'python3 "${CLAUDE_PLUGIN_ROOT}/scripts/nsit.py" PreToolUse'),
            hook_success("PreToolUse:Edit", 'python3 "${CLAUDE_PLUGIN_ROOT}/scripts/other.py"'),
            refusal("PreToolUse:Edit hook error: nsit: this path is frozen")])
        if owners is not None:
            (d / "usage").mkdir()
            (d / "usage" / "owners.json").write_text(owners)
        return d

    def test_a_rule_finds_the_hook_named_after_it(self):
        r = usage_json(self, self.nsit_and_other(), "--since", "2026-11-30")
        self.assertEqual(row(self, r, "PreToolUse python3 nsit.py PreToolUse")["blocks"], 1)

    def test_an_owners_entry_replaces_the_name(self):
        r = usage_json(self, self.nsit_and_other('{"nsit": "other.py"}'), "--since", "2026-11-30")
        self.assertEqual(row(self, r, "PreToolUse python3 other.py")["blocks"], 1)

    def test_an_owners_file_of_the_wrong_shape_is_one_line(self):   # review focus 2
        for text in ("[]", '{"nsit": 3}', "{not json"):
            code, out, err = run_usage(["--json"], self.nsit_and_other(text))
            self.assertEqual((code, out, len(err.splitlines())), (1, "", 1), text)
            self.assertIn("owners.json", err)


if __name__ == "__main__":
    unittest.main()
