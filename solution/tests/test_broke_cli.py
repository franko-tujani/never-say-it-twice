from __future__ import annotations

import unittest

from tests.support import make_project, run_cli, temp_dir
from nsitlib import rules


class BrokeCliTest(unittest.TestCase):
    def setUp(self):
        self.data = temp_dir(self)

    def test_broke_counts_and_proposes_block(self):
        project = make_project(self, {".claude/learned/use-pnpm.md":
                                      "---\ncommands: [\"npm *\"]\nbroken: 1\n---\nUse pnpm.\n"})
        code, out, _ = run_cli(["broke", "use-pnpm"], project, self.data)
        self.assertEqual(code, 0)
        self.assertIn("broken: 2", out)
        self.assertIn("Propose to the person turning this rule into a block", out)
        self.assertIn("broken: 2\n", (project / ".claude/learned/use-pnpm.md").read_text())

    def test_first_break_prints_only_count(self):
        project = make_project(self, {".claude/rules/a.md": "---\nbroken: 0\n---\nA\n"})
        code, out, _ = run_cli(["broke", "a"], project, self.data)
        self.assertEqual((code, out.strip()), (0, "broken: 1"))

    def test_finds_the_project_from_a_subfolder(self):
        project = make_project(self, {".claude/rules/a.md": "---\nbroken: 0\n---\nA\n", "web/src/x.ts": "x"})
        code, out, err = run_cli(["broke", "a"], project, self.data, cwd=project / "web" / "src")
        self.assertEqual((code, out.strip()), (0, "broken: 1"), err)

    def test_unknown_slug_and_missing_arg_fail(self):
        project = make_project(self, {})
        self.assertEqual(run_cli(["broke", "nope"], project, self.data)[0], 1)
        self.assertEqual(run_cli(["broke"], project, self.data)[0], 1)

    def test_block_list_header_is_not_unreadable(self):
        project = make_project(self, {".claude/rules/style.md":
                                      "---\npaths:\n  - \"src/**\"\n  - lib/**\n---\nStyle.\n"})
        found, unreadable = rules.load_rules(project)
        self.assertEqual([r.slug for r in found], ["style"])
        self.assertEqual(unreadable, [])


if __name__ == "__main__":
    unittest.main()
