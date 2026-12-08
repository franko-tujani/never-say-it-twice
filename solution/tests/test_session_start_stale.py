from __future__ import annotations

import subprocess
import unittest

from tests.support import make_project, run_hook, temp_dir


def start(case: unittest.TestCase, project) -> str:
    code, out, err = run_hook("SessionStart", {"session_id": "s1"}, project, temp_dir(case))
    case.assertEqual(code, 0)
    return out["hookSpecificOutput"]["additionalContext"]


def git(project, *args: str) -> None:
    subprocess.run(["git", "-c", "commit.gpgsign=false", *args], cwd=str(project),
                   check=True, capture_output=True)


def rule(header: str) -> str:
    return "---\n%s\n---\nKeep it.\n" % header


class SessionStartStaleTest(unittest.TestCase):
    def test_paths_match_nothing(self):
        p = make_project(self, {"src/new/a.py": "x", "src/old/a.py": "x",
                                ".claude/rules/old.md": rule('paths: ["src/old/**"]'),
                                ".claude/rules/new.md": rule('paths: ["src/new/**"]')})
        git(p, "rm", "-q", "-r", "src/old")  # the files the rule was for are gone
        git(p, "commit", "-q", "-m", "drop old")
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

    def test_command_a_rule_forbids_may_not_exist(self):
        # "Run make unit, not make test": the target the rule forbids is allowed to be missing
        files = {".claude/rules/r.md": rule('commands: ["make test*"]\nbreaks-if: { run: ["make test*"] }'),
                 "Makefile": "unit:\n\techo hi\n"}
        self.assertNotIn("Stale:", start(self, make_project(self, files)))

    def test_claude_md_bun_script_removed(self):
        p = make_project(self, {"CLAUDE.md": "```bash\nbun run check   # types\n```\n",
                                "package.json": '{"scripts": {"test": "x"}}'})
        self.assertIn('CLAUDE.md:2: command "bun run check" names no package.json script', start(self, p))

    def test_claude_md_inline_npm_script_present_is_quiet(self):
        p = make_project(self, {"CLAUDE.md": "Run `npm run lint` first.\n",
                                "package.json": '{"scripts": {"lint": "x"}}'})
        self.assertNotIn("Stale:", start(self, p))

    def test_bun_builtins_and_files_are_not_scripts(self):
        p = make_project(self, {"CLAUDE.md": "`bun test`, `bun i`, `bun x tsc`, `bun run src/index.ts`, `npm run <name>`\n",
                                "package.json": '{"scripts": {}}'})
        self.assertNotIn("Stale:", start(self, p))

    def test_non_shell_fence_is_ignored(self):
        p = make_project(self, {"CLAUDE.md": "```ts\nyarn foo\n```\n", "package.json": '{"scripts": {}}'})
        self.assertNotIn("Stale:", start(self, p))

    def test_dollar_prompt_and_make_target(self):
        p = make_project(self, {"CLAUDE.md": "```\n$ make deploy\n```\n", "Makefile": "build:\n\techo\n"})
        self.assertIn("CLAUDE.md:2: make target \"deploy\" doesn't exist", start(self, p))

    def test_missing_script_file(self):
        p = make_project(self, {".claude/rules/r.md": rule('commands: ["./scripts/x.sh --fast"]')})
        self.assertIn('file "./scripts/x.sh" doesn\'t exist', start(self, p))

    def test_claude_md_backticked_path(self):
        p = make_project(self, {"src/config/app.ts": "x", "CLAUDE.md": (
            "# Notes\n\nConfig lives in `src/config/app.ts`.\n"
            "Run `npm test` and see `README` and `https://a.b/c`.\n"
            "```\n`src/in/fence.ts`\n```\n")})
        git(p, "rm", "-q", "src/config/app.ts")
        git(p, "commit", "-qm", "drop config")
        text = start(self, p)
        self.assertRegex(text, r"- CLAUDE.md:3: `src/config/app.ts` was deleted \([0-9a-f]+\)")
        self.assertNotIn("npm test", text)
        self.assertNotIn("README", text)
        self.assertNotIn("fence.ts", text)

    def test_moved_file_names_its_new_path(self):
        p = make_project(self, {"src/old.py": "x", "CLAUDE.md": "Entry is `src/old.py`.\n"})
        git(p, "mv", "src/old.py", "src/new.py")
        git(p, "commit", "-qm", "rename")
        self.assertRegex(start(self, p), r"- CLAUDE.md:1: `src/old.py` moved to `src/new.py` \([0-9a-f]+\)")

    def test_moved_twice_follows_the_chain(self):
        p = make_project(self, {"a.py": "x", "CLAUDE.md": "Entry is `a.py`.\n"})
        for old, new in (("a.py", "b.py"), ("b.py", "c.py")):
            git(p, "mv", old, new)
            git(p, "commit", "-qm", "rename")
        self.assertRegex(start(self, p), r"`a.py` moved to `c.py` \(")

    def test_moved_then_deleted_is_deleted(self):
        p = make_project(self, {"a.py": "x", "CLAUDE.md": "Entry is `a.py`.\n"})
        git(p, "mv", "a.py", "b.py")
        git(p, "commit", "-qm", "rename")
        git(p, "rm", "-q", "b.py")
        git(p, "commit", "-qm", "drop")
        self.assertRegex(start(self, p), r"`a.py` was deleted \(")

    def test_project_in_a_subfolder_of_the_repo_uses_root_relative_paths(self):
        top = make_project(self, {"pkg/app/src/old.py": "x", "pkg/app/src/keep.py": "x",
                                  "pkg/other/gone.py": "x"})
        app = top / "pkg" / "app"
        (app / "CLAUDE.md").write_text("See `src/old.py` and `gone.py` and `src/keep.py`.\n")
        git(top, "add", "-A")
        git(top, "commit", "-qm", "notes")
        git(top, "mv", "pkg/app/src/old.py", "pkg/app/src/new.py")
        git(top, "rm", "-q", "pkg/other/gone.py")
        git(top, "commit", "-qm", "changes")
        text = start(self, app)
        self.assertRegex(text, r"`src/old.py` moved to `src/new.py` \(")
        self.assertNotIn("gone.py", text)

    def test_deleted_then_added_again_is_present(self):
        p = make_project(self, {"a.py": "x", "CLAUDE.md": "Entry is `a.py`.\n"})
        git(p, "rm", "-q", "a.py")
        git(p, "commit", "-qm", "drop")
        (p / "a.py").write_text("x")
        git(p, "add", "a.py")
        git(p, "commit", "-qm", "back")
        self.assertNotIn("Stale:", start(self, p))

    def test_present_file_is_not_reported(self):
        p = make_project(self, {"src/a.py": "x", "CLAUDE.md": "Entry is `src/a.py`.\n"})
        self.assertNotIn("Stale:", start(self, p))

    def test_paths_never_in_git_are_not_reported(self):
        p = make_project(self, {"CLAUDE.md": (
            "Pattern `.svelte.js`, placeholder `db/sql/00N_name.sql`, runtime `latest.json`,\n"
            "folder `backups/`, secret `keys/keystore.properties`, and SvelteKit has no `svelte.config.js`.\n")})
        (p / "keys").mkdir()
        (p / "keys" / "keystore.properties").write_text("x")
        self.assertNotIn("Stale:", start(self, p))

    def test_ignored_file_on_disk_is_not_reported(self):
        p = make_project(self, {".gitignore": "secret.env\n", "CLAUDE.md": "Keys in `secret.env`.\n"})
        (p / "secret.env").write_text("x")
        self.assertNotIn("Stale:", start(self, p))

    def test_no_git_repo_reports_no_stale_lines(self):
        p = make_project(self, {"CLAUDE.md": "Config in `src/gone.ts`.\n"}, git=False)
        self.assertNotIn("Stale:", start(self, p))

    def test_same_token_twice_on_a_line_is_listed_once(self):
        p = make_project(self, {"a.py": "x", "CLAUDE.md": "Use `a.py` and again `a.py`.\n"})
        git(p, "rm", "-q", "a.py")
        git(p, "commit", "-qm", "drop")
        self.assertEqual(start(self, p).count("`a.py` was deleted"), 1)

    def test_prose_tokens_not_reported(self):
        p = make_project(self, {"src/a.py": "x", "src/b.py": "x", "src/old/c.py": "x", "CLAUDE.md": (
            "Send `application/json`, use `and/or`, call `/api/users`, see `os.path`.\n"
            "Line `src/a.py:12` and `src/a.py#L3` exist; `src/b.py:12` is stale.\n")})
        git(p, "rm", "-q", "src/b.py")
        git(p, "commit", "-qm", "drop")
        text = start(self, p)
        for prose in ("application/json", "and/or", "/api/users", "os.path", "src/a.py"):
            self.assertNotIn(prose, text)
        self.assertIn("CLAUDE.md:2: `src/b.py:12` was deleted", text)

    def test_backticked_path_in_rule_body_and_existing(self):
        p = make_project(self, {"src/a.py": "x", "gone/b.py": "x",
                                ".claude/rules/r.md": "---\nnote: 1\n---\nSee `src/a.py` and `gone/b.py`.\n"})
        git(p, "rm", "-q", "gone/b.py")
        git(p, "commit", "-qm", "drop")
        text = start(self, p)
        self.assertIn(".claude/rules/r.md:4: `gone/b.py` was deleted", text)
        self.assertNotIn("src/a.py", text)

    def test_basename_and_nested_tail_paths_exist(self):
        p = make_project(self, {"app/src/lib.rs": "x", "app/src/services/x.rs": "x",
                                "app/src/services/y.rs": "x", "CLAUDE.md": (
            "Entry is `lib.rs`; sync lives in `services/x.rs` and `services/`.\n"
            "Mind `.rs` files. Gone: `services/y.rs`.\n")})
        git(p, "rm", "-q", "app/src/services/y.rs")
        git(p, "commit", "-qm", "drop")
        text = start(self, p)
        for present in ("lib.rs", "services/x.rs", "`services/`", "`.rs`"):
            self.assertNotIn(present, text)
        self.assertIn("CLAUDE.md:2: `services/y.rs` was deleted", text)

    def deleted_project(self, claude_md: str, *names: str):
        p = make_project(self, {name: "x" for name in names} | {"CLAUDE.md": claude_md})
        for name in names:
            git(p, "rm", "-q", name)
        git(p, "commit", "-qm", "drop")
        return p

    def test_line_that_already_says_the_file_is_gone_is_not_reported(self):
        p = self.deleted_project("SvelteKit 3 has no `old.config.js`.\n", "old.config.js")
        self.assertNotIn("Stale:", start(self, p))

    def test_plain_line_naming_a_deleted_file_is_still_reported(self):
        p = self.deleted_project("Config lives in `old.config.js`.\n", "old.config.js")
        self.assertIn("CLAUDE.md:1: `old.config.js` was deleted", start(self, p))

    def test_moved_wording_hides_the_line(self):
        p = self.deleted_project("The helpers moved from `src/a.py`.\n", "src/a.py")
        self.assertNotIn("Stale:", start(self, p))

    def test_no_far_from_the_path_does_not_hide_it(self):
        line = "There is no doubt about it, and this long sentence goes on and on before it says see `old.config.js`.\n"
        p = self.deleted_project(line, "old.config.js")
        self.assertIn("`old.config.js` was deleted", start(self, p))

    def test_stale_section_says_a_gone_line_is_still_true(self):
        p = self.deleted_project("Config lives in `old.config.js`.\n", "old.config.js")
        self.assertIn("already says the path is gone, it is still true", start(self, p))

    def test_gone_word_after_several_code_spans_still_hides_the_line(self):
        line = ("- `adapter-static` needs pre-rendering (`src/routes/+layout.ts` sets `prerender = true`, "
                "`ssr = false`). SvelteKit 3 has no `svelte.config.js` and refuses to start if one exists.\n")
        p = self.deleted_project(line, "svelte.config.js")
        self.assertNotIn("Stale:", start(self, p))

    def test_weak_words_hide_only_right_before_the_token(self):
        for line, hidden in (("Do not edit `src/x.py`.", False), ("Use `src/x.py` for A, no exceptions.", False),
                             ("See `src/x.py`. Not relevant elsewhere.", False), ("It has no `src/x.py`.", True),
                             ("`src/x.py` was removed in the refactor.", True),
                             ("Use `src/x.py` or `src/x.py`, no `src/x.py` now.", False)):
            with self.subTest(line=line):
                text = start(self, self.deleted_project(line + "\n", "src/x.py"))
                self.assertEqual("Stale:" not in text, hidden)


if __name__ == "__main__":
    unittest.main()
