from __future__ import annotations

import unittest

from tests.support import make_project
from nsitlib import rules

SPEC_EXAMPLE = """---
paths: ["src/checkout/**"]
commands: ["npm run e2e*"]
breaks-if: { edit: ["src/checkout/**"] }
until: { merged: "redesign" }
said-by: Franko
said-on: 2026-12-04
broken: 0
block: false
---
Leave the checkout page alone until the redesign branch is merged.
Why: the redesign rewrites it; edits now mean merge conflicts.
"""


def load_one(case, text, rel=".claude/rules/r.md"):
    root = make_project(case, {rel: text}, git=False)
    return rules.find_rule(root, "r")


class ParseTest(unittest.TestCase):
    def test_spec_example_parses(self):
        rule = load_one(self, SPEC_EXAMPLE)
        self.assertEqual(rule.paths, ["src/checkout/**"])
        self.assertEqual(rule.commands, ["npm run e2e*"])
        self.assertEqual(rule.breaks_edit, ["src/checkout/**"])
        self.assertEqual(rule.breaks_run, [])
        self.assertEqual(rule.until, {"merged": "redesign"})
        self.assertEqual(rule.broken, 0)
        self.assertIs(rule.block, False)
        self.assertEqual(rule.fields["said-on"], "2026-12-04")
        self.assertEqual(rule.text, "Leave the checkout page alone until the redesign branch is merged.")
        self.assertTrue(rule.why.startswith("the redesign rewrites it"))

    def test_no_header_is_global_rule(self):
        fields, body = rules.parse_header("Use pnpm.\n")
        self.assertEqual((fields, body), ({}, "Use pnpm.\n"))
        self.assertEqual(load_one(self, "Use pnpm.\n").paths, [])

    def test_block_list_paths(self):
        rule = load_one(self, '---\npaths:\n  - "src/api/**/*.ts"\n  - lib/**\n---\nBody\n')
        self.assertEqual(rule.paths, ["src/api/**/*.ts", "lib/**"])

    def test_unindented_block_list_survives_set_fields(self):
        rule = load_one(self, '---\npaths:\n- "src/**"\n- lib/**\nbroken: 0\n---\nBody\n')
        self.assertEqual(rule.paths, ["src/**", "lib/**"])
        rules.set_fields(rule, paths=["x"])
        self.assertEqual(rule.path.read_text(), '---\npaths:\n  - "x"\nbroken: 0\n---\nBody\n')

    def test_trailing_comments_are_ignored(self):
        rule = load_one(self, '---\npaths: ["a#b"]  # why\nbroken: 1 # x\nowner: "a # b"\n---\nBody\n')
        self.assertEqual(rule.paths, ["a#b"])
        self.assertEqual(rule.broken, 1)
        self.assertEqual(rule.fields["owner"], "a # b")
        self.assertEqual(rules.bump_broken(rule), 2)

    def test_unknown_fields_kept_and_ignored(self):
        rule = load_one(self, "---\nowner: team-x\nbroken: 0\n---\nBody\n")
        rules.bump_broken(rule)
        text = rule.path.read_text()
        self.assertEqual(text, "---\nowner: team-x\nbroken: 1\n---\nBody\n")

    def test_nested_map_raises(self):
        with self.assertRaises(rules.HeaderError):
            rules.parse_header("---\nuntil: { a: { b: 1 } }\n---\nBody\n")

    def test_set_fields_preserves_body_bytes(self):
        body = "Rule with trailing spaces   \nWhy: x\t \n\n"
        rule = load_one(self, "---\nbroken: 0\n---\n" + body)
        self.assertEqual(rules.bump_broken(rule), 1)
        self.assertTrue(rule.path.read_text().endswith("---\n" + body))

    def test_set_fields_inserts_and_creates_header(self):
        rule = load_one(self, "---\npaths: [a]\n---\nBody\n")
        rules.set_fields(rule, block=True)
        self.assertEqual(rule.path.read_text(), "---\npaths: [a]\nblock: true\n---\nBody\n")
        bare = load_one(self, "Body\n", ".claude/learned/r.md")
        rules.set_fields(bare, said_by="Franko", paths=["a", "b"])
        self.assertEqual(bare.path.read_text(), '---\nsaid-by: Franko\npaths:\n  - "a"\n  - "b"\n---\nBody\n')


if __name__ == "__main__":
    unittest.main()
