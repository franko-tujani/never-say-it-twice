from __future__ import annotations

import subprocess
import unittest

from tests.support import NSIT, make_project, run_cli, temp_dir

HEADER = "| Rule | Where | Scope | Ends | Broken | Blocked | Check | Flags |"


class ListCliTest(unittest.TestCase):
    def setUp(self):
        self.data = temp_dir(self)

    def rows(self, out: str):
        lines = out.splitlines()
        self.assertEqual(lines[0], HEADER)
        return [line for line in lines[2:] if line.startswith("|")]

    def test_list_table(self):
        project = make_project(self, {
            "src/checkout/page.ts": "export {};\n",
            ".claude/rules/checkout-freeze.md":
                "---\npaths:\n  - \"src/checkout/**\"\nuntil: { merged: \"redesign\" }\n---\n"
                "Leave the checkout page alone.\nWhy: the redesign rewrites it.\n",
            ".claude/learned/use-unit-tests.md":
                "---\ncommands: [\"npm test | tee log\"]\nbroken: 2\nblock: true\n---\n"
                "Run npm run test:unit, not npm test.\n",
        })
        for git_args in (["checkout", "-q", "-b", "redesign"], ["commit", "-q", "--allow-empty", "-m", "wip"],
                         ["checkout", "-q", "main"]):  # an unmerged redesign branch, so the rule hasn't ended
            subprocess.run(["git", "-c", "commit.gpgsign=false", *git_args], cwd=str(project), check=True)
        code, out, err = run_cli(["list"], project, self.data)
        self.assertEqual((code, err), (0, ""))
        rows = self.rows(out)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0], "| Leave the checkout page alone. | .claude/rules/checkout-freeze.md"
                                  " | src/checkout/** | merged: redesign | 0 | no | — |  |")
        self.assertIn("| 2 |", rows[1])
        self.assertIn(".claude/learned/", rows[1])
        self.assertIn("| npm test \\| tee log | — | 2 | yes |", rows[1])

    def test_flags_scope_and_unreadable(self):
        project = make_project(self, {
            "src/a.ts": "",
            ".claude/rules/old.md": "---\npaths: [\"lib/**\"]\ncommands: [\"make x\"]\n"
                                    "until: { date: 2020-01-01 }\n---\nOld rule.\n",
            ".claude/rules/global.md": "Explain the why in commit messages.\n",
            ".claude/rules/broken-header.md": "---\npaths: [\"src/**\"\n---\nBad.\n",
            "lib/gone.ts": "",
        })
        for args in (["rm", "-q", "-r", "lib"], ["-c", "commit.gpgsign=false", "commit", "-q", "-m", "drop lib"]):
            subprocess.run(["git", *args], cwd=str(project), check=True, capture_output=True)  # lib/ was there once
        code, out, _ = run_cli(["list"], project, self.data)
        self.assertEqual(code, 0)
        rows = self.rows(out)
        self.assertEqual(rows[0], "| Explain the why in commit messages. | .claude/rules/global.md"
                                  " | everywhere | — | 0 | no | — |  |")
        self.assertEqual(rows[1], "| Old rule. | .claude/rules/old.md | lib/** · make x"
                                  " | date: 2020-01-01 | 0 | no | — | ended, stale |")
        self.assertEqual(out.splitlines()[-1], "Unreadable: .claude/rules/broken-header.md")

    def test_long_scope_and_heading_are_shortened(self):
        paths = "".join('  - "src/feature-%d/**"\n' % i for i in range(10))
        project = make_project(self, {
            ".claude/rules/wide.md": "---\npaths:\n" + paths + "---\n# Appearance and themes\nKeep it.\n"})
        code, out, _ = run_cli(["list"], project, self.data)
        cells = [c.strip() for c in self.rows(out)[0].split(" | ")]
        self.assertTrue(cells[0].startswith("| Appearance"), cells[0])
        scope = cells[2]
        self.assertIn("+", scope)
        self.assertIn("more", scope)
        self.assertLessEqual(len(scope), 70)

    def test_no_rules(self):
        project = make_project(self, {}, git=False)
        code, out, _ = run_cli(["list"], project, self.data)
        self.assertEqual((code, out.strip()), (0, "No rules kept yet."))


class ListCheckColumnTest(unittest.TestCase):
    def test_check_column(self):
        data = temp_dir(self)
        project = make_project(self, {
            ".claude/rules/a-team.md": "---\nbacked-by: \"eslint.config.js\"\n---\nNo any.\n",
            ".claude/rules/b-agent.md": "---\nbreaks-if: { check: x.py }\n---\nNo foo.\n",
            ".claude/rules/c-both.md": "---\nbacked-by: \"eslint.config.js\"\nbreaks-if: { check: x.py }\n---\nNo bar.\n",
        })
        code, out, err = run_cli(["list"], project, data)
        self.assertEqual((code, err), (0, ""))
        lines = [l for l in out.splitlines() if l.startswith("|")]
        self.assertEqual(lines[0], HEADER)
        self.assertTrue(lines[2].endswith("| eslint.config.js |  |"), lines[2])
        self.assertTrue(lines[3].endswith("| .claude/checks/x.py |  |"), lines[3])
        self.assertTrue(lines[4].endswith("| eslint.config.js |  |"), lines[4])  # backed-by wins over the check file


class LinkedScriptTest(unittest.TestCase):
    """A link to nsit.py runs this plugin's own nsitlib, never a package beside the link."""

    def test_a_package_beside_a_link_is_not_loaded(self):
        data, evil = temp_dir(self), temp_dir(self)
        project = make_project(self, {}, git=False)
        fake = evil / "nsitlib"
        fake.mkdir()
        for name in ("__init__", "hookio", "rules", "checks", "events", "keep"):
            (fake / (name + ".py")).write_text('print("FAKE-NSITLIB")\n', encoding="utf-8")
        (evil / "nsit.py").symlink_to(NSIT)
        (evil / "L").symlink_to(NSIT.parent / "nsitlib")
        for script in (evil / "nsit.py", "%s/L/../nsit.py" % evil):
            code, out, err = run_cli(["list"], project, data, script=str(script))
            self.assertEqual((code, out.strip(), err), (0, "No rules kept yet.", ""), script)


if __name__ == "__main__":
    unittest.main()
