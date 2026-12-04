from __future__ import annotations

import random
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

    def test_fenced_and_heading_lines_not_candidates(self):
        p = make_project(self, {
            "CLAUDE.md": "```\nUse pnpm not npm for installing packages\n```\n"
                         "# Use pnpm not npm for installing packages\n",
            ".claude/rules/pm.md": "---\npaths: [\"*\"]\n---\nUse pnpm not npm for installing packages\n"})
        self.assertNotIn("Duplicates:", start(self, p))

    def test_html_comments_and_table_rows_not_candidates(self):
        p = make_project(self, {"CLAUDE.md": "<!-- DO NOT EDIT below this line -->\n"
                                             "| Command | What it does here |\n"
                                             "Some prose in between.\n"
                                             "<!-- DO NOT EDIT below this line -->\n"
                                             "| Command | What it does here |\n"})
        self.assertNotIn("Duplicates:", start(self, p))

    def test_long_claude_md(self):
        p = make_project(self, {"CLAUDE.md": "".join("line %d\n" % i for i in range(201))})
        text = start(self, p)
        self.assertIn("Long:", text)
        self.assertIn("- CLAUDE.md: CLAUDE.md has 201 lines (over 200); "
                      "propose moving scoped parts into rule files", text)

    def test_session_start_is_fast_on_a_big_project(self):
        words = "alpha beta gamma delta epsilon zeta eta theta iota kappa lambda sigma omega".split()
        rng = random.Random(7)

        def sentence() -> str:
            return " ".join(rng.choice(words) + str(rng.randrange(1000)) for _ in range(rng.randrange(3, 10)))

        files = {"src/d%d/e%d/f%d.py" % (i % 20, i % 7, i): "x" for i in range(2000)}
        files["CLAUDE.md"] = "".join("- %s\n" % sentence().ljust(20, "x") for _ in range(400))
        for n in range(30):
            header = ('paths: ["src/d%d/**"]' % n) if n % 2 else ('commands: ["make t%d"]' % n)
            files[".claude/rules/r%d.md" % n] = "---\n%s\n---\n%s\n" % (header, sentence().ljust(20, "x"))
        p = make_project(self, files)
        began = time.monotonic()
        code, out, err = run_hook("SessionStart", {"session_id": "s1"}, p, temp_dir(self))
        elapsed = time.monotonic() - began
        self.assertEqual(code, 0)
        self.assertLess(elapsed, 1.0, "SessionStart took %.3f s" % elapsed)


if __name__ == "__main__":
    unittest.main()
