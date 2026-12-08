from __future__ import annotations

import os
import time
import unittest

from tests import support
from nsitlib import checkfiles, match

BLOCK = """---
breaks-if: { edit: ["src/checkout/**"] }
broken: 2
block: true
---
Leave the checkout page alone.
Why: it is being rewritten.
"""


class HostileFilesTest(unittest.TestCase):
    """One odd file or a failing state folder must not switch the working rules off."""

    def setUp(self):
        self.project = support.make_project(self, {".claude/rules/freeze.md": BLOCK, "src/checkout/page.ts": "x"})
        self.data = support.temp_dir(self)

    def pre_edit(self, data=None):
        payload = {"session_id": "s1", "hook_event_name": "PreToolUse", "tool_name": "Edit", "cwd": str(self.project),
                   "tool_input": {"file_path": str(self.project / "src/checkout/page.ts"),
                                  "old_string": "x", "new_string": "y"}}
        code, out, err = support.run_hook("PreToolUse", payload, self.project, data or self.data)
        self.assertEqual(code, 0, err)
        return out

    def assertDenied(self, out):
        self.assertIsNotNone(out)
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_unreadable_neighbours_do_not_disable_a_block(self):
        rules = self.project / ".claude/rules"
        (rules / "folder.md").mkdir()                       # a directory named like a rule
        os.symlink("nowhere", str(rules / ".#lock.md"))     # an editor's lock file: a dangling link
        self.assertDenied(self.pre_edit())
        payload = {"session_id": "s1", "hook_event_name": "SessionStart", "source": "startup",
                   "cwd": str(self.project)}
        _, out, _ = support.run_hook("SessionStart", payload, self.project, self.data)
        note = out["hookSpecificOutput"]["additionalContext"]
        self.assertIn("folder.md", note)
        self.assertIn(".#lock.md", note)

    def test_header_spellings_a_person_would_write(self):
        path = self.project / ".claude/rules/freeze.md"
        for text in ("﻿" + BLOCK, BLOCK.replace("block: true", "block: True"),
                     BLOCK.replace("block: true", "block: yes")):
            path.write_text(text, encoding="utf-8")
            self.assertDenied(self.pre_edit())

    def test_a_block_holds_when_state_cannot_be_written(self):
        not_a_folder = self.data / "file"
        not_a_folder.write_text("x", encoding="utf-8")
        self.assertDenied(self.pre_edit(data=not_a_folder))

    def test_a_huge_command_does_not_stall_the_hook(self):
        payload = {"session_id": "s1", "hook_event_name": "PreToolUse", "tool_name": "Bash",
                   "cwd": str(self.project), "tool_input": {"command": "x=y " * 250000}}
        started = time.monotonic()
        code, _, err = support.run_hook("PreToolUse", payload, self.project, self.data)
        self.assertEqual(code, 0, err)
        self.assertLess(time.monotonic() - started, 5)


class BoundedWorkTest(unittest.TestCase):
    def test_stacked_double_stars_stay_fast(self):
        started = time.monotonic()
        self.assertFalse(match.path_matches(["**/" * 14 + "x"], "a/" * 60 + "y"))
        self.assertTrue(match.path_matches(["**/**/**/x.ts"], "a/b/x.ts"))
        self.assertLess(time.monotonic() - started, 2)

    def test_an_oversized_check_file_is_refused_unparsed(self):
        source = "import re\n" + "# padding\n" * 20000 + "def test(lines, i):\n    return True\n"
        self.assertIn("too large", checkfiles.scan_check(source) or "")


if __name__ == "__main__":
    unittest.main()
