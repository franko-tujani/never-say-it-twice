from __future__ import annotations

import time
import unittest

from tests.support import make_project, run_hook, temp_dir


def start(case: unittest.TestCase, project) -> str:
    code, out, err = run_hook("SessionStart", {"session_id": "s1"}, project, temp_dir(case))
    case.assertEqual(code, 0)
    return out["hookSpecificOutput"]["additionalContext"] if out else ""


class SessionStartCleanTest(unittest.TestCase):
    def test_near_duplicate_reported(self):
        p = make_project(self, {
            "CLAUDE.md": "# Notes\n\n- Use pnpm, not npm, for installing packages.\n",
            ".claude/rules/pm.md": "---\npaths: [\"*\"]\n---\n\nUse pnpm not npm for installing packages\n"})
        text = start(self, p)
        self.assertIn("Duplicates:", text)
        self.assertIn("- CLAUDE.md:3 ≈ .claude/rules/pm.md:5", text)

    def test_different_lines_not_reported(self):
        p = make_project(self, {
            "CLAUDE.md": "- Use pnpm, not npm, for installing packages.\n",
            ".claude/rules/db.md": "---\npaths: [\"*\"]\n---\nMigrations are generated, never hand edited.\n"})
        self.assertNotIn("Duplicates:", start(self, p))

    def test_same_rule_and_fenced_lines_skipped(self):
        p = make_project(self, {
            "CLAUDE.md": "```\nrun the whole suite before pushing\n```\nrun the whole suite before pushing\n"})
        self.assertNotIn("Duplicates:", start(self, p))

    def test_long_claude_md(self):
        p = make_project(self, {"CLAUDE.md": "".join("line %d\n" % i for i in range(201))})
        text = start(self, p)
        self.assertIn("Long:", text)
        self.assertIn("- CLAUDE.md: CLAUDE.md has 201 lines (over 200); "
                      "propose moving scoped parts into rule files", text)

    def test_session_start_is_fast_on_a_big_project(self):
        files = {"src/d%d/e%d/f%d.py" % (i % 20, i % 7, i): "x" for i in range(2000)}
        for n in range(30):
            header = ('paths: ["src/d%d/**"]' % n) if n % 2 else ('commands: ["make t%d"]' % n)
            files[".claude/rules/r%d.md" % n] = "---\n%s\n---\nRule number %d says something.\n" % (header, n)
        p = make_project(self, files)
        data = temp_dir(self)
        began = time.monotonic()
        code, out, err = run_hook("SessionStart", {"session_id": "s1"}, p, data)
        elapsed = time.monotonic() - began
        print("SessionStart on 2000 files, 30 rules: %.3f s" % elapsed)
        self.assertEqual(code, 0)
        self.assertLess(elapsed, 1.0)


if __name__ == "__main__":
    unittest.main()
