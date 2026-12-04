from __future__ import annotations

import unittest

from tests.support import make_project, run_hook, temp_dir


def start(case: unittest.TestCase, project) -> str:
    code, out, err = run_hook("SessionStart", {"session_id": "s1"}, project, temp_dir(case))
    case.assertEqual(code, 0)
    return out["hookSpecificOutput"]["additionalContext"]


def rule(header: str) -> str:
    return "---\n%s\n---\nKeep it.\n" % header


class SessionStartStaleTest(unittest.TestCase):
    def test_paths_match_nothing(self):
        p = make_project(self, {"src/new/a.py": "x",
                                ".claude/rules/old.md": rule('paths: ["src/old/**"]'),
                                ".claude/rules/new.md": rule('paths: ["src/new/**"]')})
        text = start(self, p)
        self.assertIn("Stale:", text)
        self.assertIn('- .claude/rules/old.md: paths "src/old/**" match no file', text)
        self.assertNotIn("new.md", text)

    def test_untracked_file_counts_for_paths(self):
        p = make_project(self, {".claude/rules/r.md": rule('paths: ["src/**"]')})
        (p / "src").mkdir()
        (p / "src" / "fresh.py").write_text("x")
        self.assertNotIn("Stale:", start(self, p))

    def test_missing_npm_script(self):
        files = {".claude/rules/r.md": rule('commands: ["npm run e2e*"]'),
                 "package.json": '{"scripts": {"test": "x"}}'}
        p = make_project(self, files)
        self.assertIn('command "npm run e2e*" names no package.json script', start(self, p))
        files["package.json"] = '{"scripts": {"test": "x", "e2e:ci": "y"}}'
        self.assertNotIn("Stale:", start(self, make_project(self, files)))

    def test_no_package_json_not_reported(self):
        p = make_project(self, {".claude/rules/r.md": rule('commands: ["npm run e2e"]')})
        self.assertNotIn("Stale:", start(self, p))

    def test_missing_make_target(self):
        files = {".claude/rules/r.md": rule('commands: ["make deploy"]'),
                 "Makefile": "build:\n\techo hi\n"}
        self.assertIn('make target "deploy" doesn\'t exist', start(self, make_project(self, files)))
        files["Makefile"] += "deploy:\n\techo go\n"
        self.assertNotIn("Stale:", start(self, make_project(self, files)))

    def test_missing_script_file(self):
        p = make_project(self, {".claude/rules/r.md": rule('commands: ["./scripts/x.sh --fast"]')})
        self.assertIn('file "./scripts/x.sh" doesn\'t exist', start(self, p))

    def test_claude_md_backticked_path(self):
        p = make_project(self, {"CLAUDE.md": "# Notes\n\nConfig lives in `src/config/app.ts`.\n"
                                             "Run `npm test` and see `README` and `https://a.b/c`.\n"
                                             "```\n`src/in/fence.ts`\n```\n"})
        text = start(self, p)
        self.assertIn("- CLAUDE.md:3: `src/config/app.ts` doesn't exist", text)
        self.assertNotIn("npm test", text)
        self.assertNotIn("README", text)
        self.assertNotIn("fence.ts", text)

    def test_prose_tokens_not_reported(self):
        p = make_project(self, {"src/a.py": "x", "CLAUDE.md": (
            "Send `application/json`, use `and/or`, call `/api/users`, see `os.path`.\n"
            "Line `src/a.py:12` and `src/a.py#L3` exist; `src/b.py:12` and `src/old/` do not.\n")})
        text = start(self, p)
        for prose in ("application/json", "and/or", "/api/users", "os.path", "src/a.py"):
            self.assertNotIn(prose, text)
        self.assertIn("CLAUDE.md:2: `src/b.py:12` doesn't exist", text)
        self.assertIn("CLAUDE.md:2: `src/old/` doesn't exist", text)

    def test_backticked_path_in_rule_body_and_existing(self):
        p = make_project(self, {"src/a.py": "x",
                                ".claude/rules/r.md": "---\nnote: 1\n---\nSee `src/a.py` and `gone/b.py`.\n"})
        text = start(self, p)
        self.assertIn(".claude/rules/r.md:4: `gone/b.py` doesn't exist", text)
        self.assertNotIn("src/a.py", text)

    def test_basename_and_nested_tail_paths_exist(self):
        p = make_project(self, {"app/src/lib.rs": "x", "app/src/services/x.rs": "x", "CLAUDE.md": (
            "Entry is `lib.rs`; sync lives in `services/x.rs` and `services/`.\n"
            "Mind `.rs` files. Gone: `services/y.rs`.\n")})
        text = start(self, p)
        for present in ("lib.rs", "services/x.rs", "`services/`", "`.rs`"):
            self.assertNotIn(present, text)
        self.assertIn("CLAUDE.md:2: `services/y.rs` doesn't exist", text)


if __name__ == "__main__":
    unittest.main()
