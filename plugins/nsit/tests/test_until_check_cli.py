from __future__ import annotations

import subprocess
import unittest

from tests.support import make_project, run_cli, temp_dir


def git(project, *args: str) -> None:
    subprocess.run(["git", "-c", "commit.gpgsign=false", *args], cwd=str(project), check=True,
                   capture_output=True)


class UntilCheckCliTest(unittest.TestCase):
    def setUp(self):
        self.data = temp_dir(self)
        self.project = make_project(self, {"README.md": "x\n"})

    def check(self, *args: str):
        code, out, _ = run_cli(["until-check", *args], self.project, self.data)
        return code, out.strip()

    def test_branch_with_its_own_commit_is_live(self):
        git(self.project, "checkout", "-q", "-b", "redesign")
        git(self.project, "commit", "-q", "--allow-empty", "-m", "wip")
        git(self.project, "checkout", "-q", "main")
        self.assertEqual(self.check("merged", "redesign"), (0, "live"))

    def test_branch_at_main_tip_has_ended(self):
        git(self.project, "branch", "redesign")
        self.assertEqual(self.check("merged", "redesign"), (0, "ended: branch redesign is merged"))

    def test_missing_branch_has_ended(self):
        self.assertEqual(self.check("merged", "redesign"), (0, "ended: branch redesign is gone"))

    def test_bad_arguments_fail(self):
        self.assertEqual(self.check()[0], 1)
        self.assertEqual(self.check("merged")[0], 1)
        self.assertEqual(self.check("someday", "x")[0], 1)


if __name__ == "__main__":
    unittest.main()
