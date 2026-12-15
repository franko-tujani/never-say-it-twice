from __future__ import annotations

import re
import unittest

from tests.support import make_project, run_cli, temp_dir
from nsitlib.rules import parse_header

HAND_WRITTEN = "---\npaths:\n  - \"docs/**\"\n---\n# Docs\n\n" + "".join("- point %d\n" % n for n in range(6))


class KeepChangeAndDropTest(unittest.TestCase):
    def setUp(self):
        self.data = temp_dir(self)
        self.project = make_project(self, {".claude/rules/team/docs.md": HAND_WRITTEN})
        self.cli("keep", "--text", "Leave checkout alone", "--why", "the redesign rewrites it",
                 "--paths", "src/checkout/**", "--slug", "checkout-freeze")
        self.rel = ".claude/rules/checkout-freeze.md"

    def cli(self, *args):
        code, out, err = run_cli(list(args), self.project, self.data)
        return code, out.strip(), err.strip()

    def read(self, rel):
        return (self.project / rel).read_text(encoding="utf-8")

    def test_block_changes_only_its_lines(self):
        before = self.read(self.rel)
        code, out, _ = self.cli("keep", "--slug", "checkout-freeze", "--breaks-edit", "src/checkout/**", "--block")
        self.assertEqual((code, out), (0, "changed: " + self.rel))
        after = self.read(self.rel)
        fields, body = parse_header(after)
        self.assertEqual((fields["block"], fields["breaks-if"]), (True, {"edit": ["src/checkout/**"]}))
        changed = [l for l in after.splitlines() if l not in before.splitlines()]
        self.assertEqual(sorted(changed), ["block: true", 'breaks-if: { edit: ["src/checkout/**"] }'])
        self.assertEqual(body, parse_header(before)[1])

    def test_new_paths_stay_a_block_list(self):
        self.cli("keep", "--slug", "checkout-freeze", "--paths", "src/checkout/**", "--paths", "src/cart/**")
        self.assertIn('paths:\n  - "src/checkout/**"\n  - "src/cart/**"\n', self.read(self.rel))

    def test_text_replaces_the_body_and_renews_the_stamp(self):
        text = re.sub(r"said-on: \S+", "said-on: 2020-01-01", self.read(self.rel))
        (self.project / self.rel).write_text(text, encoding="utf-8")
        self.cli("keep", "--slug", "checkout-freeze", "--why", "new reason")
        fields, body = parse_header(self.read(self.rel))
        self.assertEqual(str(fields["said-on"]), "2020-01-01")       # --why alone keeps the stamp
        self.assertEqual(body, "Leave checkout alone\nWhy: new reason\n")
        self.cli("keep", "--slug", "checkout-freeze", "--text", "Leave checkout and cart alone")
        fields, body = parse_header(self.read(self.rel))
        self.assertNotEqual(str(fields["said-on"]), "2020-01-01")
        self.assertEqual(body, "Leave checkout and cart alone\nWhy: new reason\n")
        self.assertRegex(self.read(self.rel), r"\nsaid-by: Test Person\nsaid-on: \d{4}-\d{2}-\d{2}\n")  # unquoted, as made

    def test_a_body_with_more_than_the_rule_and_its_why_is_not_replaced(self):
        text = self.read(self.rel).replace("Why: the redesign rewrites it\n", "Why: the redesign rewrites it\n\nAlso cart.\n")
        (self.project / self.rel).write_bytes(text.encode("utf-8"))
        for flag, value in (("--why", "new reason"), ("--text", "Leave it")):
            code, out, err = self.cli("keep", "--slug", "checkout-freeze", flag, value)
            self.assertEqual((code, out), (1, ""), flag)
            self.assertTrue(err, flag)
            self.assertEqual((self.project / self.rel).read_bytes(), text.encode("utf-8"), flag)

    def test_until_replaces_the_end_condition(self):
        self.cli("keep", "--slug", "checkout-freeze", "--until", "when=the client signs off")
        code, out, _ = self.cli("keep", "--slug", "checkout-freeze", "--until", "date=2099-01-01")
        self.assertEqual((code, out), (0, "changed: " + self.rel))
        self.assertEqual(parse_header(self.read(self.rel))[0]["until"], {"date": "2099-01-01"})

    def test_global_on_an_existing_rule_is_refused(self):
        before = self.read(self.rel)
        for args in (["--global"], ["--global", "--why", "new reason"]):
            code, out, err = self.cli("keep", "--slug", "checkout-freeze", *args)
            self.assertEqual((code, out), (1, ""), args)
            self.assertTrue(err, args)
            self.assertEqual(self.read(self.rel), before, args)

    def test_an_empty_value_changes_nothing(self):
        before = self.read(self.rel)
        for flag in ("--paths=", "--text=", "--why=", "--breaks-edit=", "--until=", "--backed-by="):
            code, out, err = self.cli("keep", "--slug", "checkout-freeze", flag)
            self.assertEqual((code, out), (1, ""), flag)
            self.assertTrue(err, flag)
            self.assertEqual(self.read(self.rel), before, flag)

    def test_hand_written_body_is_not_replaced(self):
        code, _, err = self.cli("keep", "--slug", "docs", "--text", "Short")
        self.assertEqual(code, 1)
        self.assertTrue(err)
        self.assertEqual(self.read(".claude/rules/team/docs.md"), HAND_WRITTEN)

    def test_header_of_a_rule_in_a_subfolder_can_change(self):
        code, out, _ = self.cli("keep", "--slug", "docs", "--until", "date=2099-01-01")
        self.assertEqual((code, out), (0, "changed: .claude/rules/team/docs.md"))

    def test_drop_removes_rule_and_its_check(self):
        self.cli("keep", "--text", "No console.log", "--why", "w", "--breaks-edit", "src/**",
                 "--check", 'return "console.log(" in lines[i]', "--slug", "no-console-log")
        code, out, _ = self.cli("drop", "no-console-log")
        self.assertEqual((code, out), (0, "dropped: .claude/rules/no-console-log.md and .claude/checks/no-console-log.py"))
        self.assertFalse((self.project / ".claude/rules/no-console-log.md").exists())
        self.assertFalse((self.project / ".claude/checks/no-console-log.py").exists())

    def test_drop_keeps_a_check_another_rule_names(self):
        self.cli("keep", "--text", "A", "--why", "w", "--breaks-edit", "src/**", "--check", "return False", "--slug", "a")
        other = self.read(".claude/rules/a.md").replace("A\n", "B\n")
        (self.project / ".claude/rules/b.md").write_text(other, encoding="utf-8")
        _, out, _ = self.cli("drop", "a")
        self.assertEqual(out, "dropped: .claude/rules/a.md")
        self.assertTrue((self.project / ".claude/checks/a.py").exists())

    def test_drop_refuses_what_it_cannot_find(self):
        for slug in ("no-such-rule", "../checkout-freeze", ""):
            self.assertEqual(self.cli("drop", slug)[0], 1, slug)
        self.assertTrue((self.project / self.rel).exists())

    def test_check_of_its_own_can_be_replaced(self):
        self.cli("keep", "--text", "A", "--why", "w", "--breaks-edit", "src/**", "--check", "return False", "--slug", "a")
        code, out, _ = self.cli("keep", "--slug", "a", "--check", "return True")
        self.assertEqual((code, out), (0, "changed: .claude/rules/a.md"))
        self.assertEqual(self.read(".claude/checks/a.py"), "import re\n\n\ndef test(lines, i):\n    return True\n")
        self.assertEqual(parse_header(self.read(".claude/rules/a.md"))[0]["breaks-if"],
                         {"edit": ["src/**"], "check": "a.py"})

    def test_check_another_rule_names_or_an_orphan_is_not_replaced(self):
        self.cli("keep", "--text", "A", "--why", "w", "--breaks-edit", "src/**", "--check", "return False", "--slug", "a")
        (self.project / ".claude/rules/b.md").write_text(self.read(".claude/rules/a.md").replace("A\n", "B\n"), encoding="utf-8")
        (self.project / ".claude/checks/checkout-freeze.py").write_text("# orphan\n", encoding="utf-8")
        for slug in ("a", "checkout-freeze"):
            before = self.read(".claude/checks/%s.py" % slug)
            code, _, err = self.cli("keep", "--slug", slug, "--breaks-edit", "src/**", "--check", "return True")
            self.assertEqual(code, 1, slug)
            self.assertTrue(err, slug)
            self.assertEqual(self.read(".claude/checks/%s.py" % slug), before, slug)
