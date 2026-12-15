from __future__ import annotations

import unittest

from tests.support import make_project
from tests.test_session_start_stale import git, rule, start


class HealthyProjectsStayQuietTest(unittest.TestCase):
    """Session start on a healthy project says nothing: each of these was a false alarm once."""

    def test_scripts_of_a_subfolder_or_workspace(self):
        claude = "\n".join([
            "# App", "- Dev server: `cd web && npm run dev`", "- Tests: `cd web && npm test`",
            "- All packages: `pnpm run -r build` and `pnpm -r build`", "- One package: `yarn workspace web dev`",
            "- Housekeeping: `pnpm outdated`, `pnpm audit`, `yarn info react`, `pnpm store prune`",
            "- API: `npm start -w api`", "- Or just `npm start` (npm falls back to `node server.js`)", ""])
        p = make_project(self, {
            "CLAUDE.md": claude,
            "package.json": '{"workspaces": ["web", "api"], "scripts": {"lint": "x"}}',
            "web/package.json": '{"scripts": {"dev": "x", "test": "x", "build": "x"}}',
            "api/package.json": '{"scripts": {"start": "x", "build": "x"}}'})
        self.assertNotIn("Stale:", start(self, p))

    def test_a_rule_command_that_runs_in_a_subfolder(self):
        p = make_project(self, {"backend/manage.py": "x",
                                ".claude/learned/migrate.md": rule('commands: ["cd backend && python3 manage.py migrate*"]')})
        self.assertNotIn("Stale:", start(self, p))

    def test_a_script_no_package_has_is_still_stale(self):
        p = make_project(self, {"CLAUDE.md": "- E2E: `cd web && npm run e2e`\n",
                                "package.json": '{"scripts": {"lint": "x"}}',
                                "web/package.json": '{"scripts": {"dev": "x"}}'})
        self.assertIn('command "npm run e2e" names no package.json script', start(self, p))

    def test_make_flags_shared_lines_and_other_makefiles(self):
        claude = "\n".join([
            "# Service", "- `make fmt` formats", "- `make -j 4 test` runs the suite", "- `make -k lint` keeps going",
            "- `make -C sub deploy` ships", "- `make release VERSION=1.2` tags", "- `cd backend && make migrate`", ""])
        p = make_project(self, {
            "CLAUDE.md": claude,
            "Makefile": "include mk/common.mk\n\nlint fmt:\n\t@true\n\ntest:\n\t@true\n",
            "mk/common.mk": "release:\n\t@true\n",
            "sub/Makefile": "deploy:\n\t@true\n",
            "backend/Makefile": "migrate:\n\t@true\n"})
        self.assertNotIn("Stale:", start(self, p))

    def test_a_missing_make_target_is_still_stale(self):
        p = make_project(self, {"CLAUDE.md": "- `make -j 4 seed` loads data\n", "Makefile": "test:\n\t@true\n"})
        self.assertIn('make target "seed" doesn\'t exist', start(self, p))

    def test_a_rule_for_a_path_that_never_existed(self):
        p = make_project(self, {"src/a.py": "x",
                                ".claude/rules/legacy.md": rule('paths: ["legacy/**"]'),
                                ".claude/rules/home.md": rule('paths:\n  - "~/.config/fish/**"\n  - "/nix/store/**"')})
        self.assertNotIn("Stale:", start(self, p))

    def test_lines_that_say_the_file_is_not_there_yet(self):
        p = make_project(self, {"CLAUDE.md": "# Config\n", "deploy/secrets.yaml": "x"})
        git(p, "rm", "-q", "deploy/secrets.yaml")
        git(p, "commit", "-q", "-m", "drop secrets file")
        (p / "CLAUDE.md").write_text(
            "# Config\n- Secrets: none yet; `deploy/secrets.yaml` comes back with the first secret.\n")
        self.assertNotIn("Stale:", start(self, p))

    def test_parallel_lines_are_not_duplicates(self):
        claude = "\n".join([
            "# Rules", "- Run unit tests with `pnpm test:unit` before pushing.",
            "- Run e2e tests with `pnpm test:e2e` before pushing.",
            "- Never edit files under generated/ by hand.", "- Never edit files under vendored/ by hand.", ""])
        self.assertNotIn("Duplicates:", start(self, make_project(self, {"CLAUDE.md": claude})))

    def test_a_line_said_twice_is_still_a_duplicate(self):
        claude = "# Rules\n- Use bun, not npm or pnpm, for everything.\n\n## More\n- Use bun, not npm or pnpm for everything\n"
        self.assertIn("Duplicates:", start(self, make_project(self, {"CLAUDE.md": claude})))


class MovedFoldersAndSquashMergesTest(unittest.TestCase):
    def test_a_moved_folder_is_stale_with_its_new_place(self):
        p = make_project(self, {"CLAUDE.md": "# App\n- Components live in `src/components/`.\n",
                                "src/components/Button.tsx": "x", "src/components/Card.tsx": "y"})
        git(p, "mv", "src/components", "src/ui")
        git(p, "commit", "-q", "-m", "components are ui")
        text = start(self, p)
        self.assertIn("CLAUDE.md:2: `src/components/` moved to `src/ui/`", text)

    def test_a_deleted_folder_is_stale(self):
        p = make_project(self, {"CLAUDE.md": "# App\n- Old jobs are in `jobs/legacy/`.\n", "jobs/legacy/a.py": "x"})
        git(p, "rm", "-q", "-r", "jobs/legacy")
        git(p, "commit", "-q", "-m", "drop legacy jobs")
        self.assertIn("CLAUDE.md:2: `jobs/legacy/` was deleted", start(self, p))

    def test_a_squash_merged_branch_ends_its_rule(self):
        p = make_project(self, {"src/a.py": "x\n",
                                ".claude/rules/freeze.md": rule('until: { merged: "redesign" }')})
        git(p, "checkout", "-q", "-b", "redesign")
        (p / "src/a.py").write_text("y\n")
        (p / "src/b.py").write_text("new\n")
        git(p, "add", "-A")
        git(p, "commit", "-q", "-m", "redesign 1")
        (p / "src/a.py").write_text("z\n")
        git(p, "commit", "-q", "-am", "redesign 2")
        git(p, "checkout", "-q", "main")
        self.assertNotIn("Ended:", start(self, p))
        git(p, "merge", "-q", "--squash", "redesign")
        git(p, "commit", "-q", "-m", "redesign (squashed)")
        self.assertIn("branch redesign is merged", start(self, p))

    def test_stale_rule_paths_need_files_that_once_matched(self):
        p = make_project(self, {"src/old/a.py": "x", "src/new/a.py": "x",
                                ".claude/rules/old.md": rule('paths: ["src/old/**"]')})
        self.assertNotIn("Stale:", start(self, p))
        git(p, "rm", "-q", "-r", "src/old")
        git(p, "commit", "-q", "-m", "drop old")
        self.assertIn('- .claude/rules/old.md: paths "src/old/**" match no file', start(self, p))


if __name__ == "__main__":
    unittest.main()
