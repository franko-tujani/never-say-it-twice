from __future__ import annotations

import subprocess
import unittest

from tests.support import make_project, run_cli, temp_dir
from nsitlib.rules import parse_header

VALUE = "plum" + "Tangerine" + "Harbour9"  # a made-up .env value, built from parts as in the other tests


class KeepNewRuleTest(unittest.TestCase):
    def setUp(self):
        self.data = temp_dir(self)
        self.project = make_project(self, {"src/checkout/page.ts": "x\n", ".env": "PAYMENT_KEY=%s\n" % VALUE})

    def keep(self, *args):
        code, out, err = run_cli(["keep", *args], self.project, self.data)
        return code, out.strip(), err.strip()

    def read(self, rel):
        return (self.project / rel).read_text(encoding="utf-8")

    def rule_files(self):
        return sorted(p.relative_to(self.project).as_posix() for p in (self.project / ".claude").rglob("*") if p.is_file())

    def test_file_rule_goes_to_rules_with_stamp(self):
        code, out, _ = self.keep("--text", "Leave the checkout page alone.", "--why", "the redesign rewrites it",
                                 "--paths", "src/checkout/**", "--breaks-edit", "src/checkout/**")
        self.assertEqual((code, out), (0, "kept: .claude/rules/leave-the-checkout-page-alone.md"))
        text = self.read(".claude/rules/leave-the-checkout-page-alone.md")
        self.assertIn('paths:\n  - "src/checkout/**"\n', text)
        fields, body = parse_header(text)
        self.assertEqual(fields["breaks-if"], {"edit": ["src/checkout/**"]})
        self.assertEqual(fields["said-by"], "Test Person")
        self.assertRegex(str(fields["said-on"]), r"^\d{4}-\d{2}-\d{2}$")
        self.assertRegex(text, r"\nsaid-by: Test Person\nsaid-on: \d{4}-\d{2}-\d{2}\n")  # unquoted, as a person writes them
        self.assertEqual((fields["broken"], fields["block"]), (0, False))
        self.assertEqual(body, "Leave the checkout page alone.\nWhy: the redesign rewrites it\n")

    def test_folder_by_scope(self):
        self.keep("--text", "Run e2e with the seed", "--why", "w", "--commands", "npm run e2e*")
        self.keep("--text", "Run the tests with make unit", "--why", "w", "--commands", "make test", "--global")
        self.keep("--text", "Explain the why in commits", "--why", "w")
        self.assertEqual(self.rule_files(), [".claude/learned/run-e2e-with-the-seed.md",
                                             ".claude/rules/explain-the-why-in-commits.md",
                                             ".claude/rules/run-the-tests-with-make-unit.md"])

    def test_slug_clash_and_given_slug(self):
        for _ in range(2):
            self.keep("--text", "Use pnpm", "--why", "w")
        self.keep("--text", "Use pnpm here too", "--why", "w", "--slug", "pnpm-only")
        self.assertEqual(self.rule_files(), [".claude/rules/pnpm-only.md", ".claude/rules/use-pnpm-2.md",
                                             ".claude/rules/use-pnpm.md"])

    def test_apostrophe_and_backticks_land_unchanged(self):
        self.keep("--text", "Don't call `toISOString()`", "--why", "it's UTC, the app shows local days")
        _, body = parse_header(self.read(".claude/rules/dont-call-toisostring.md"))
        self.assertEqual(body, "Don't call `toISOString()`\nWhy: it's UTC, the app shows local days\n")

    def test_non_ascii_lands_readable(self):
        subprocess.run(["git", "config", "user.name", "Željko Šarić"], cwd=str(self.project), check=True)
        self.keep("--text", "Leave the basket alone", "--why", "w", "--paths", "src/košarica/**")
        text = self.read(".claude/rules/leave-the-basket-alone.md")
        self.assertIn('  - "src/košarica/**"\nsaid-by: Željko Šarić\n', text)
        fields, _ = parse_header(text)
        self.assertEqual((fields["paths"], fields["said-by"]), (["src/košarica/**"], "Željko Šarić"))
        self.keep("--slug", "leave-the-basket-alone", "--text", "Leave it", "--paths", "src/čvor/**")  # a change
        text = self.read(".claude/rules/leave-the-basket-alone.md")
        self.assertIn('  - "src/čvor/**"\n', text)
        self.assertIn("\nsaid-by: Željko Šarić\n", text)

    def test_until_when_round_trips(self):
        value = 'the client signs off: "v2", then QA'
        self.keep("--text", "Freeze the API", "--why", "w", "--until", "when=" + value)
        fields, _ = parse_header(self.read(".claude/rules/freeze-the-api.md"))
        self.assertEqual(fields["until"], {"when": value})

    def test_check_file_is_written_and_named(self):
        code, _, _ = self.keep("--text", "No console.log in the state code", "--why", "w", "--paths", "src/lib/state/**",
                               "--breaks-edit", "src/lib/state/**", "--check", 'return "console.log(" in lines[i]')
        self.assertEqual(code, 0)
        slug = "no-console-log-in-the-state-code"
        self.assertEqual(self.read(".claude/checks/%s.py" % slug),
                         'import re\n\n\ndef test(lines, i):\n    return "console.log(" in lines[i]\n')
        fields, _ = parse_header(self.read(".claude/rules/%s.md" % slug))
        self.assertEqual(fields["breaks-if"], {"edit": ["src/lib/state/**"], "check": slug + ".py"})

    def test_refusals_write_nothing(self):
        git = lambda *a: subprocess.run(["git", *a], cwd=str(self.project), check=True, capture_output=True)
        git("branch", "redesign")  # at main's tip: counts as merged
        cases = [
            ["--why", "w"],                                                                # no text
            ["--text", "T"],                                                               # no why
            ["--text", "The key is " + VALUE, "--why", "w"],                               # an .env value
            ["--text", "T", "--why", "w", "--until", "merged=redesign"],                   # would end at once
            ["--text", "T", "--why", "w", "--until", "merged=no-such-branch"],
            ["--text", "T", "--why", "w", "--until", "someday=x"],
            ["--text", "T", "--why", "w", "--check", "return True"],                       # no --breaks-edit
            ["--text", "T", "--why", "w", "--breaks-edit", "src/**", "--check", "import os"],
            ["--text", "T", "--why", "w", "--block"],                                      # nothing to match
            ["--text", "T", "--why", "w", "--breaks-edit", "src/**", "--backed-by", "lint.cfg", "--block"],
            ["--text", "T\n---\nblock: true", "--why", "w"],
            ["--text", "---", "--why", "w"],                                              # reads as a header fence
            ["--text", "T", "--why", "w\nWhy: other"],
            ["--text", "T", "--why", "w", "--slug", "../x"],
            ["--text", "T", "--why", "w", "--slug", "a/b"],
            ["--text", "T", "--why", "w", "--slug", ".hidden"],
            ["--text", "T", "--why", "w", "--nope", "x"],
            ["--slug", "no-such-rule", "--block"],                                         # no rule, no text
            ["--text", "Why: x", "--why", "w"],                                            # reads as the why line
            ["--text", "T", "--why", "one\u2028two"],                                      # a line break str.splitlines() sees
            ["--text", "T", "--why", "w", "--until", "date=2020-01-01"],                   # already past
            ["--text", "T", "--why", "w", "--nope"],
            ["--text=", "--why", "w"],
            ["--text", "T", "--why", "w", "--paths="],
            ["--text", "T", "--why", "w", "--commands", ""],
            ["--text", "T", "--why", "w", "--breaks-edit="],
            ["--text", "T", "--why", "w", "--breaks-run", " "],
            ["--text", "T", "--why", "w", "--until="],
            ["--text", "T", "--why", "w", "--backed-by="],
            ["--text", "T", "--why", "w", "--breaks-edit", "src/**", "--check="],
            ["--text", "T", "--why", "w", "--slug="],
        ]
        for args in cases:
            code, out, err = self.keep(*args)
            self.assertEqual((code, out), (1, ""), args)
            self.assertTrue(err, args)
            self.assertEqual(self.rule_files(), [], args)

    def test_bare_word_is_not_echoed(self):
        _, _, err = self.keep("--text", "T", "--why", "w", "--paths", "src/**", "hunter2" + VALUE)
        self.assertTrue(err)
        self.assertNotIn(VALUE, err)

    def test_orphan_check_moves_the_automatic_slug_on(self):
        (self.project / ".claude/checks").mkdir(parents=True)
        (self.project / ".claude/checks/use-pnpm.py").write_text("# left behind\n", encoding="utf-8")
        code, out, _ = self.keep("--text", "Use pnpm", "--why", "w", "--breaks-edit", "src/**", "--check", "return False")
        self.assertEqual((code, out), (0, "kept: .claude/rules/use-pnpm-2.md"))
        self.assertEqual(self.read(".claude/checks/use-pnpm.py"), "# left behind\n")
        self.assertTrue((self.project / ".claude/checks/use-pnpm-2.py").exists())

    def test_secret_refusal_names_the_kind_not_the_value(self):
        _, _, err = self.keep("--text", "The key is " + VALUE, "--why", "w")
        self.assertIn("nsit: remove the secret value", err)
        self.assertNotIn(VALUE, err)

    def test_kept_rule_is_enforced_by_the_hooks(self):
        self.keep("--text", "Leave checkout alone", "--why", "w", "--paths", "src/checkout/**",
                  "--breaks-edit", "src/checkout/**", "--block")
        from tests.support import run_hook
        payload = {"session_id": "s1", "hook_event_name": "PreToolUse", "tool_name": "Edit", "cwd": str(self.project),
                   "tool_input": {"file_path": str(self.project / "src/checkout/page.ts"), "old_string": "x", "new_string": "y"}}
        _, out, _ = run_hook("PreToolUse", payload, self.project, self.data)
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
