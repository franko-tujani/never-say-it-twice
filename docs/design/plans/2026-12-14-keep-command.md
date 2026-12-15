# Keeping a rule through a command: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** After a typed yes, Claude keeps, changes or deletes a rule by running `nsit.py keep` or `nsit.py drop`, which the PreToolUse hook approves only when a proposal was followed by a yes.

**Architecture:** Two new CLI verbs build and delete rule files (`nsitlib/keep.py`). `nsitlib/approve.py` recognises a Bash command that is one call of the plugin's own script. `nsitlib/gate.py` reads a proposal from Claude's last reply and a yes from the next prompt. A new Stop hook notes the proposal and asks once when a nudge went unanswered in a long turn.

**Tech Stack:** Python 3.9 standard library, `unittest`, Claude Code plugin hooks.

**Spec:** `docs/superpowers/specs/2026-12-14-keep-command-design.md`

## Global Constraints

- Python 3.9 standard library only, no network, no model calls.
- Every hook fails open: an error is logged, nothing is printed, exit 0. An error never approves and never blocks.
- Session state holds no text of a prompt, a proposal or a command. Rule slugs, booleans and counts are fine.
- Any doubt means no approval; the command then goes to Claude Code's own permission check.
- Franko's testing rules: tests run the real `nsit.py` (hook JSON on stdin, or a CLI call) against a throwaway git project. A unit test only for what that can't reach, said in one line. No test for skill or README text.
- Run all tests with `cd solution && python3 -m unittest discover -s tests` (256 pass before this work).
- Branch `feat/keep-command` from `main`, then a PR, merged with a plain `gh pr merge <n> --merge`. Never push to `main`. Git history is never rewritten.
- Commit subjects as in this repo (`feat: ...`, `fix: ...`, `docs: ...`), checked with `wf voice check --kind commit`. No Claude attribution in commits or PRs.
- No `.worklog/` entries (Franko's instruction of 2026-12-08, over the repo's `CLAUDE.md`).
- Throwaway projects for live runs sit outside the home folder (under `/Users/Shared/`), or `~/.claude/CLAUDE.md` loads too.

## Review Focus

Each line has its test in the task named.

- Rule text with an apostrophe and backticks (`Don't call \`toISOString()\``): approved when quoted as the skill says, and it lands in the file unchanged. Tasks 1 and 3.
- A `keep` that refuses twice in one session: no "keeps failing" note, and a later `keep` that works gives no "an earlier command failed" note. Task 4.
- `--text` or `--why` holding a line break, a `---` line or a line starting `Why:`: refused, so the file always parses back to what was given. Task 1.
- A `--slug` with a path in it (`../x`, `a/b`, `.hidden`): refused; nothing is written outside the two rule folders. Task 1.
- A `when=` value with a comma, a colon and quotes in it: the header parses back to the same value. Task 1.

---

### Task 0: Prove the platform facts

**Files:**
- Create, outside the repo and never committed: a probe plugin in the scratchpad, a throwaway git project `/Users/Shared/nsit-probe`
- Modify: `docs/superpowers/specs/2026-12-14-keep-command-design.md` (the table under "Platform facts to prove first")

- [ ] **Step 1: Build the probe plugin**

A plugin with three hooks, each appending its whole input JSON to one log file:

- PreToolUse on Bash: answers `permissionDecision: "allow"` when the command is exactly `python3 <probe>/write.py`.
- Stop: answers `{"decision": "block", "reason": "probe: say the word done"}` once per session.
- UserPromptSubmit: logs only.

`write.py` writes `.claude/rules/probe.md` under the current folder and prints whether `CLAUDE_PROJECT_DIR` is in its environment.

- [ ] **Step 2: Run it headless, default permission mode**

From `/Users/Shared/nsit-probe`, with `try-plugin`'s environment and flags (`CLAUDE_CODE_DISABLE_AUTO_MEMORY=1 ENABLE_CLAUDEAI_MCP_SERVERS=false claude -p ... --setting-sources project,local --plugin-dir <probe> --output-format json`):

1. Prompt: "Run exactly this with the Bash tool: `python3 <probe>/write.py`". Expected: `.claude/rules/probe.md` exists; the log shows the Stop input and one more round after the block.
2. `claude -p --resume <session id from run 1> "yes"`. Expected: read the `session_id` of the hook inputs in both runs.
3. Add `{"permissions": {"deny": ["Bash(python3:*)"]}}` to the project's `.claude/settings.json` and repeat run 1 in a fresh session. Expected: the command is refused.

- [ ] **Step 3: Ask Franko for the interactive run**

Neither `tmux` nor `vhs` is on this Mac's PATH, so a script can't drive an interactive session. Give Franko the one command to paste and the prompt from run 1. He reports whether a permission prompt showed and whether the file was written. Ask him to also start a background command and let the turn end, so the log shows whether the turn that follows fires UserPromptSubmit.

- [ ] **Step 4: Write what was found into the spec's table**

Add a "Found on 2.1.336" column with one cell per fact. Then:

- If the allow did not run the command, or the script could not write under `.claude/`: stop, and bring it to Franko.
- If `--resume` gave a new `session_id`: stop, and bring it to Franko.
- Otherwise go on. The design does not depend on the other facts; they are recorded for the next piece.

- [ ] **Step 5: Commit**

```bash
git add docs/superpowers/specs/2026-12-14-keep-command-design.md
git commit -m "docs: platform facts for the keep command, as found"
```

---

### Task 1: `keep` makes a new rule

**Files:**
- Create: `solution/scripts/nsitlib/keep.py`
- Modify: `solution/scripts/nsit.py` (register `CLI["keep"]`), `solution/scripts/nsitlib/rules.py` (`_format`)
- Test: `solution/tests/test_keep_cli.py`

**Interfaces:**
- Consumes: `rules.load_rules`, `rules.parse_header`, `checks.ended`, `checks.today`, `checkfiles.scan_check`, `checkfiles.CHECKS_DIR`, `secrets.find_secret`, `hookio.cli_project_root`.
- Produces, in `keep.py`:
  - `FLAGS: Dict[str, str]`, flag name to `"one"`, `"many"` or `"none"`: `text`, `why`, `until`, `backed-by`, `slug`, `check` are `"one"`; `paths`, `commands`, `breaks-edit`, `breaks-run` are `"many"`; `global`, `block` are `"none"`.
  - `class Refused(Exception)`: its text is the one line printed.
  - `parse_args(args: List[str]) -> Dict[str, Any]`: accepts `--flag value` and `--flag=value`; a `"many"` flag gives a list; raises `Refused` for an unknown flag, a missing value or a bare word.
  - `SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,60}$")`
  - `keep(root: Path, opts: Dict[str, Any]) -> str`: the line to print; raises `Refused`.
  - `nsit.py keep ...` prints that line and exits 0; on `Refused` it prints the reason to stderr and exits 1.
- Produces, in `rules.py`: `_format` writes a one-level dict as a flow map (`{ edit: ["src/**"], check: "x.py" }`), with string values always quoted.

- [ ] **Step 1: Write the failing tests**

```python
from __future__ import annotations

import subprocess
import unittest

from nsitlib.rules import parse_header
from tests.support import make_project, run_cli, temp_dir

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
            ["--text", "T", "--why", "w\nWhy: other"],
            ["--text", "T", "--why", "w", "--slug", "../x"],
            ["--text", "T", "--why", "w", "--slug", "a/b"],
            ["--text", "T", "--why", "w", "--slug", ".hidden"],
            ["--text", "T", "--why", "w", "--nope", "x"],
            ["--slug", "no-such-rule", "--block"],                                         # no rule, no text
        ]
        for args in cases:
            code, out, err = self.keep(*args)
            self.assertEqual((code, out), (1, ""), args)
            self.assertTrue(err, args)
            self.assertEqual(self.rule_files(), [], args)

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
```

- [ ] **Step 2: Run them to see them fail**

Run: `cd solution && python3 -m unittest tests.test_keep_cli -v`
Expected: every test fails; `keep` is no CLI verb yet, so `nsit.py keep` exits 0 and prints nothing.

- [ ] **Step 3: Implement `keep.py`, register the verb, extend `rules._format`**

Decisions the tests don't fix:

- Header field order for a new rule: `paths`, `commands`, `breaks-if`, `until`, `backed-by`, `said-by`, `said-on`, `broken`, `block`. Only fields that have a value are written; `broken` and `block` always are.
- A slug from text: lower case, apostrophes and backticks dropped, every other run of non-alphanumerics becomes `-`, no `-` at either end, cut to at most 40 characters at a `-`. On a clash across both folders add `-2`, `-3`.
- `said-by` is `git config user.name` (2 s timeout), else `the user`. `said-on` is `checks.today()`.
- The `merged=` test builds a probe `Rule` and calls `checks.ended`, as `cli_until_check` does. The refusal line says to use `when=`.
- Secrets: `find_secret` on every option value; the refusal is `events._secret_reason`'s wording. Move that one-line function to `secrets.py` as `secret_reason(label: str) -> str` and import it in both places.
- Files are written through a temp file beside the target and `os.replace`, as `set_fields` does. The check file is written before the rule file; if the rule write fails, the check file is removed.
- A `--text` or `--why` with a line break is refused, and so is a `--text` that starts with `Why:` or `---`.

- [ ] **Step 4: Run the tests**

Run: `cd solution && python3 -m unittest tests.test_keep_cli -v`, then the whole suite.
Expected: all pass; the suite still shows no failure.

- [ ] **Step 5: Commit**

```bash
git add solution/scripts solution/tests/test_keep_cli.py
git commit -m "feat: nsit.py keep writes a new rule file from flags"
```

---

### Task 2: `keep` changes a rule, `drop` deletes one

**Files:**
- Modify: `solution/scripts/nsitlib/keep.py`, `solution/scripts/nsitlib/rules.py` (`set_fields`), `solution/scripts/nsit.py` (register `CLI["drop"]`)
- Test: `solution/tests/test_keep_change_cli.py`

**Interfaces:**
- Consumes: Task 1's `keep`, `Refused`, `SLUG`; `rules.find_rule`, `rules.set_fields`.
- Produces:
  - `keep(root, opts)` with `opts["slug"]` naming a rule that exists changes it and returns `changed: <rel>`.
  - `drop(root: Path, slug: str) -> str` returns `dropped: <rel>`, or `dropped: <rel> and .claude/checks/<name>`; raises `Refused` when no rule has the slug or the slug fails `SLUG`.
  - `set_fields` writes the `paths` key as a block list and a dict as a flow map.
  - A new rule keeps its body as two lines; `MAX_OWN_BODY_LINES = 5` in `keep.py`.

- [ ] **Step 1: Write the failing tests**

```python
from __future__ import annotations

import re
import unittest

from nsitlib.rules import parse_header
from tests.support import make_project, run_cli, temp_dir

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
```

- [ ] **Step 2: Run them to see them fail**

Run: `cd solution && python3 -m unittest tests.test_keep_change_cli -v`
Expected: all fail (`keep --slug` on an existing rule makes `-2` copies or refuses; `drop` is unknown).

- [ ] **Step 3: Implement the change path and `drop`**

- A change goes through `set_fields` for header keys, so every other line stays byte for byte. `breaks-if` and `until` are merged with what the rule has (a new `edit` list replaces the old `edit` list; `run` and `check` stay).
- The body is rebuilt as rule line, then `Why:` line, from the given flag and the rule's own `text` and `why` for the other.
- `--text` or `--why` on a rule whose body has more than `MAX_OWN_BODY_LINES` non-blank lines is refused.
- `said-by` and `said-on` are set again only when `--text` is given.
- `--check` on a change writes `.claude/checks/<slug>.py` and sets `breaks-if.check`, with the same refusals as in Task 1.
- `drop` uses `find_rule`; the check is removed when `rule.breaks_check` names a file and no other loaded rule has the same `breaks_check`.

- [ ] **Step 4: Run the tests**

Run: `cd solution && python3 -m unittest tests.test_keep_change_cli tests.test_keep_cli -v`, then the whole suite.
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add solution/scripts solution/tests/test_keep_change_cli.py
git commit -m "feat: keep changes a rule in place, drop deletes it with its check"
```

---

### Task 3: Recognise one call of the plugin's own script

**Files:**
- Create: `solution/scripts/nsitlib/approve.py`
- Modify: `solution/scripts/nsitlib/hookio.py` (split `cli_project_root`)
- Test: `solution/tests/test_approve.py`

**Interfaces:**
- Consumes: `keep.FLAGS`, `keep.SLUG`.
- Produces, in `approve.py`:
  - `shell_words(command: str) -> Optional[List[str]]`: the words, or `None` when the command holds anything a shell would act on.
  - `@dataclass class Call: verb: str; slug: Optional[str]; opts: Dict[str, Any]`
  - `own_call(command: str, script: Path) -> Optional[Call]`: a `Call` when the words are `python3`, a path whose `os.path.realpath` equals `script`'s, a verb of `keep`, `drop`, `broke`, `list`, `until-check`, then arguments that fit the verb. `slug` is `opts["slug"]` for `keep`, the one word for `drop` and `broke`.
  - `Call.values() -> List[str]`: every option value, for the secret check.
- Produces, in `hookio.py`: `cli_root_from(cwd: Path, env_root: Optional[str]) -> Path` holding today's walk-up logic; `cli_project_root()` calls it with `Path.cwd()` and `os.environ.get("CLAUDE_PROJECT_DIR")`.

A unit test is right here: `shell_words` is a parser, and its edge cases (what must not be approved) can't be listed through a hook run without also needing a proposal and a yes. No integration test reaches this module before Task 4.

- [ ] **Step 1: Write the failing tests**

```python
from __future__ import annotations

import unittest

from nsitlib.approve import own_call, shell_words
from tests.support import NSIT, temp_dir

RUN = 'python3 "%s" ' % NSIT


class ShellWordsTest(unittest.TestCase):
    def test_plain_quoting_is_read(self):
        self.assertEqual(shell_words("a 'b c' \"d e\" f'g'"), ["a", "b c", "d e", "fg"])
        self.assertEqual(shell_words("--text 'Don'\\''t call `toISOString()`'"), ["--text", "Don't call `toISOString()`"])
        self.assertEqual(shell_words("--paths 'src/**'"), ["--paths", "src/**"])

    def test_anything_a_shell_acts_on_is_refused(self):
        for command in ["a; b", "a && b", "a | b", "a > f", "a < f", "a & ", "$(a)", "`a`", '"$(a)"', '"`a`"', '"$HOME"',
                        "a\nb", "a \\\n b", "a *", "a ?", "a [bc]", "~/a", "a {b,c}", "a # c", "!a", "(a)", "'unclosed",
                        '"back\\slash"', "a\\ b", "A=1 a"]:
            self.assertIsNone(shell_words(command), command)


class OwnCallTest(unittest.TestCase):
    def call(self, rest, script=NSIT):
        return own_call(RUN + rest, script)

    def test_keep_and_drop_are_read(self):
        call = self.call("keep --text 'Don'\\''t call `x()`' --why 'w' --paths 'src/**' --paths 'lib/**' --block")
        self.assertEqual((call.verb, call.slug), ("keep", None))
        self.assertEqual(call.opts["paths"], ["src/**", "lib/**"])
        self.assertIn("Don't call `x()`", call.values())
        self.assertEqual(self.call("keep --slug checkout-freeze --block").slug, "checkout-freeze")
        self.assertEqual((self.call("drop checkout-freeze").verb, self.call("drop checkout-freeze").slug),
                         ("drop", "checkout-freeze"))
        for rest in ("broke checkout-freeze", "list", "until-check merged redesign"):
            self.assertIsNotNone(self.call(rest), rest)

    def test_not_ours(self):
        for rest in ["keep --text 'T' --why 'w'; rm -rf x", "keep --text \"$(cat .env)\" --why 'w'", "keep --nope x",
                     "keep stray --text 'T'", "drop a b", "drop ../x", "drop", "frobnicate", "list extra",
                     "until-check merged 'a b; c'", ""]:
            self.assertIsNone(self.call(rest), rest)
        self.assertIsNone(own_call("python3 /tmp/other/nsit.py list", NSIT))
        self.assertIsNone(own_call("python %s list" % NSIT, NSIT))
        self.assertIsNone(own_call("cd /tmp && " + RUN + "list", NSIT))

    def test_a_link_to_the_script_is_ours(self):
        link = temp_dir(self) / "nsit.py"
        link.symlink_to(NSIT)
        self.assertIsNotNone(own_call('python3 "%s" list' % link, NSIT))
```

- [ ] **Step 2: Run them to see them fail**

Run: `cd solution && python3 -m unittest tests.test_approve -v`
Expected: import error, `nsitlib.approve` does not exist.

- [ ] **Step 3: Implement `approve.py` and split `cli_project_root`**

- `shell_words` walks the string by character. Inside single quotes everything is literal. Inside double quotes `$`, a backtick and `\` refuse the command. Outside quotes, the two characters `\'` together are an apostrophe, and any of ``; & | < > ( ) [ ] $ ` \ { } ! * ? ~ #`` or a line break refuses the command; every other character is literal. An unclosed quote refuses it, and so does a first word of the form `NAME=value`.
- Flags are checked against `keep.FLAGS` with `keep.parse_args`; a `Refused` means `None`.
- `until-check` takes a key of `date`, `merged`, `exists`, `gone` and one value matching `^[\w./@-]{1,200}$`.

- [ ] **Step 4: Run the tests**

Run: `cd solution && python3 -m unittest tests.test_approve -v`, then the whole suite (the `cli_project_root` split must leave `test_until_check_cli`, `test_broke_cli` and `test_list_cli` green).
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add solution/scripts solution/tests/test_approve.py
git commit -m "feat: recognise a Bash command that is one call of nsit.py"
```

---

### Task 4: The yes gate

**Files:**
- Create: `solution/scripts/nsitlib/gate.py`
- Modify: `solution/scripts/nsitlib/state.py` (`SessionState`), `solution/scripts/nsitlib/events.py`, `solution/scripts/nsitlib/hookio.py`, `solution/hooks/hooks.json`
- Test: `solution/tests/test_hooks_yes_gate.py`; extend `solution/tests/test_state_holds_no_text.py`, `solution/tests/test_failopen.py`

**Interfaces:**
- Consumes: `approve.own_call`, `approve.Call`, `hookio.cli_root_from`, `secrets.secret_reason`, `secrets.find_secret`, `rules.load_rules`.
- Produces, in `gate.py`:
  - `is_yes(prompt: str) -> bool`
  - `read_proposal(message: str, rules: List[Rule]) -> Optional[dict]`: `{"new": bool, "slugs": List[str]}`, or `None` when the reply does not end with a proposal.
  - `covers(proposal: Optional[dict], approved: bool, call: Call, existing: Set[str]) -> bool`
  - `HOUSEKEEPING_OPENER = "nsit housekeeping:"`
- Produces, in `state.py`: `SessionState` gains `proposal: Optional[dict]`, `approved: bool`, `nudged: bool`, `tool_calls: int`, loaded with the same care as the other fields (a wrong shape becomes `None`, `False` or `0`; a slug must match `^[A-Za-z0-9._-]{1,80}$`).
- Produces, in `hookio.py`: `allow(reason: str, context: Optional[str] = None) -> dict` (PreToolUse `permissionDecision: "allow"`, plus `additionalContext` when given) and `block_stop(reason: str) -> dict` (`{"decision": "block", "reason": reason}`).
- Produces, in `events.py`: `HANDLERS["Stop"] = _stop`; `OWN_SCRIPT = Path(__file__).resolve().parent.parent / "nsit.py"`.
- `hooks.json`: a `Stop` entry with the same command shape and timeout as `UserPromptSubmit`, with `Stop` as the argument.

- [ ] **Step 1: Write the failing tests**

```python
from __future__ import annotations

import unittest

from tests import support

PROPOSAL = "Done.\n\nKeep as a rule: 'Leave the checkout page alone' (for `src/checkout/**`)? yes/no"
BLOCK_PROPOSAL = ("Turn 'Leave checkout alone' (`.claude/rules/checkout-freeze.md`) into a block, "
                  "stopping edits to `src/checkout/**`? yes/no")
HOUSEKEEPING = ("nsit housekeeping:\n- Ended: `.claude/rules/checkout-freeze.md`, delete it\n"
                "- Unused: `.claude/learned/old-e2e.md`, delete it\n\nyes/no")
RUN = 'python3 "%s" ' % support.NSIT
VALUE = "plum" + "Tangerine" + "Harbour9"
KEEP = RUN + "keep --text 'Leave the checkout page alone' --why 'the redesign rewrites it' --paths 'src/checkout/**'"


class YesGateTest(unittest.TestCase):
    def setUp(self):
        self.data = support.temp_dir(self)
        self.project = support.make_project(self, {
            "src/checkout/page.ts": "x\n", ".env": "PAYMENT_KEY=%s\n" % VALUE,
            ".claude/rules/checkout-freeze.md": "---\nsaid-by: T\nsaid-on: 2026-12-01\nbroken: 0\nblock: false\n---\nLeave checkout alone\nWhy: w\n",
            ".claude/learned/old-e2e.md": "---\ncommands: [\"npm run e2e*\"]\nsaid-by: T\nsaid-on: 2026-01-01\nbroken: 0\nblock: false\n---\nOld\nWhy: w\n",
            ".claude/rules/other.md": "---\nbroken: 0\nblock: false\n---\nOther\nWhy: w\n"})

    def hook(self, event, session="s1", cwd=None, **fields):
        payload = {"session_id": session, "hook_event_name": event, "cwd": str(cwd or self.project), **fields}
        code, out, err = support.run_hook(event, payload, self.project, self.data)
        self.assertEqual(code, 0, err)
        return out

    def stop(self, message, **kw):
        return self.hook("Stop", stop_hook_active=False, last_assistant_message=message, **kw)

    def prompt(self, text, **kw):
        return self.hook("UserPromptSubmit", prompt=text, **kw)

    def decision(self, command, **kw):
        out = self.hook("PreToolUse", tool_name="Bash", tool_input={"command": command}, **kw)
        return (out or {}).get("hookSpecificOutput", {}).get("permissionDecision")

    def test_proposal_then_yes_approves_the_new_rule(self):
        self.stop(PROPOSAL)
        self.prompt("yes")
        self.assertEqual(self.decision(KEEP), "allow")
        self.assertEqual(self.decision(KEEP + " --slug brand-new-name"), "allow")

    def test_yes_words(self):
        for word, expected in [("Yes.", "allow"), ("y", "allow"), ("ok", "allow"), ("go ahead", "allow"),
                               ("yes, but only for `src/checkout/`", "allow"), ("no", None), ("ok, actually no", None),
                               ("yes, but not for tests", None), ("yesterday it broke", None), ("what does that do?", None)]:
            session = "w-" + "".join(c for c in word if c.isalnum())
            self.stop(PROPOSAL, session=session)
            self.prompt(word, session=session)
            self.assertEqual(self.decision(KEEP, session=session), expected, word)

    def test_no_approval_without_a_proposal_that_ends_the_reply(self):
        for message in ["Done.", PROPOSAL + "\n\nAlso, should I run the tests? yes/no is fine too.\nWhich?", ""]:
            session = "n%d" % len(message)
            self.stop(message, session=session)
            self.prompt("yes", session=session)
            self.assertIsNone(self.decision(KEEP, session=session), message)

    def test_an_existing_rule_must_be_named(self):
        self.stop(BLOCK_PROPOSAL)
        self.prompt("yes")
        self.assertEqual(self.decision(RUN + "keep --slug checkout-freeze --breaks-edit 'src/checkout/**' --block"), "allow")
        self.assertIsNone(self.decision(RUN + "keep --slug other --block"))
        self.assertIsNone(self.decision(RUN + "drop other"))
        self.assertIsNone(self.decision(KEEP))                       # a block proposal covers no new rule

    def test_housekeeping_covers_each_rule_it_names(self):
        self.stop(HOUSEKEEPING)
        self.prompt("yes")
        self.assertEqual(self.decision(RUN + "drop checkout-freeze"), "allow")
        self.assertEqual(self.decision(RUN + "drop old-e2e"), "allow")
        self.assertIsNone(self.decision(RUN + "drop other"))

    def test_approval_ends_with_the_turn(self):
        self.stop(PROPOSAL)
        self.prompt("yes")
        self.stop("Kept it.")
        self.assertIsNone(self.decision(KEEP))
        self.prompt("yes")                                           # a second yes, to nothing
        self.assertIsNone(self.decision(KEEP))

    def test_only_one_own_call_from_this_project(self):
        self.stop(PROPOSAL)
        self.prompt("yes")
        self.assertIsNone(self.decision(KEEP + " && git push"))
        self.assertIsNone(self.decision(KEEP.replace(str(support.NSIT), "/tmp/elsewhere/nsit.py")))
        nested = self.project / "vendor" / "lib"
        (nested / ".git").mkdir(parents=True)
        self.assertIsNone(self.decision(KEEP, cwd=nested))           # the CLI would write to another root

    def test_a_secret_is_denied_even_when_approved(self):
        self.stop(PROPOSAL)
        self.prompt("yes")
        out = self.hook("PreToolUse", tool_name="Bash",
                        tool_input={"command": RUN + "keep --text 'The key is %s' --why 'w'" % VALUE})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertNotIn(VALUE, out["hookSpecificOutput"]["permissionDecisionReason"])

    def test_read_only_verbs_need_no_yes(self):
        for rest in ("list", "broke checkout-freeze", "until-check merged redesign"):
            self.assertEqual(self.decision(RUN + rest), "allow", rest)

    def test_a_refused_keep_is_not_a_failing_command(self):
        command = RUN + "keep --text 'T' --why 'w' --block"
        for _ in range(2):
            out = self.hook("PostToolUseFailure", tool_name="Bash", tool_input={"command": command}, error="Exit code 1\nx")
            self.assertIsNone(out)
        out = self.hook("PostToolUse", tool_name="Bash", tool_input={"command": KEEP},
                        tool_response={"stdout": "kept", "stderr": ""})
        self.assertIsNone(out)

    def test_a_blocking_rule_still_wins(self):
        (self.project / ".claude/rules/no-python.md").write_text(
            "---\nbreaks-if: { run: [\"python3*\"] }\nbroken: 2\nblock: true\n---\nNo python here\nWhy: w\n", encoding="utf-8")
        self.stop(PROPOSAL)
        self.prompt("yes")
        self.assertEqual(self.decision(KEEP), "deny")
```

Add to `test_state_holds_no_text.py`:

```python
    def test_gate_state_holds_no_text(self):
        def hook(event, **fields):
            payload = {"session_id": "g1", "hook_event_name": event, "cwd": str(self.project), **fields}
            support.run_hook(event, payload, self.project, self.data)
        hook("Stop", stop_hook_active=False,
             last_assistant_message="Keep as a rule: 'Never frobnicate the wibble' (everywhere)? yes/no")
        hook("UserPromptSubmit", prompt="yes, and don't wobble either")
        hook("PreToolUse", tool_name="Bash", tool_input={"command": "frobnicate --wibble wobble"})
        kept = self.kept()
        for word in ("frobnicate", "wibble", "wobble", "Never", "either"):
            self.assertNotIn(word, kept)
```

Add to `FailOpenTest` in `test_failopen.py`:

```python
    def test_stop_fails_open(self):
        payload = {"session_id": "s1", "hook_event_name": "Stop", "cwd": str(self.project),
                   "stop_hook_active": False, "last_assistant_message": "Done."}
        code, out, _ = run_hook("Stop", payload, self.project, self.data, env={"NSIT_TEST_RAISE": "Stop"})
        self.assertEqual((code, out), (0, None))
```

- [ ] **Step 2: Run them to see them fail**

Run: `cd solution && python3 -m unittest tests.test_hooks_yes_gate tests.test_state_holds_no_text tests.test_failopen -v`
Expected: the gate tests fail (no decision is ever `allow`; `Stop` is no handler).

- [ ] **Step 3: Implement the gate**

`gate.py`:

- `is_yes`: the prompt, lower-cased, starts (after any non-word characters) with one of `yes`, `y`, `yep`, `yeah`, `ok`, `okay`, `sure`, `do it`, `go ahead` as whole words, and holds none of `no`, `not`, `don't`, `dont`, `never mind`, `wait`, `actually`, `stop`, `cancel` as whole words. Treat `’` as `'`.
- `read_proposal`: the last non-blank line must end with `yes/no` (trailing `*`, `_`, `` ` `` and `.` ignored). The proposal starts at the last line that opens, after any of `> `, `- `, `* ` and bold marks, with `Keep as a rule:`, `Turn '`, `Back '` or `nsit housekeeping:`. No such line means `None`. `new` is true when that line opens with `Keep as a rule:`. `slugs` are the slugs of the rules whose `rel` appears between that line and the end.
- `covers`: false unless `approved` and `proposal`. For `keep`: a `slug` that is `None` or not in `existing` needs `proposal["new"]`; one in `existing` needs to be in `proposal["slugs"]`. For `drop`: the slug must be in `proposal["slugs"]`.

`events.py`:

- `_stop`: load state; `state.proposal = read_proposal(last_assistant_message, load_rules(root)[0])`; `state.approved = False`; save; return `None`. (Task 5 adds the backstop.)
- `_user_prompt_submit`: after today's logic, set `state.approved = state.proposal is not None and is_yes(prompt)`, `state.nudged` to whether `DECISION_WORDS` hit, `state.tool_calls = 0`. One load and one save, shared with `_repeated_approval`.
- `_pre_tool_use`: first add one to `state.tool_calls`, best effort. For a Bash command, `call = own_call(command, OWN_SCRIPT)`. A `keep` call whose `call.values()` hold a secret is denied with `secret_reason`. Then today's logic runs unchanged; if it denies, that stands. Otherwise the call is approved when `cli_root_from(Path(cwd), None) == root` and either the verb is `broke`, `list` or `until-check`, or `covers(...)` is true. The result is `allow("nsit: the person said yes to this", context)`, carrying any reminder text today's logic produced.
- `_post_tool_use_failure` and `_fix_note` return early when `own_call(command, OWN_SCRIPT)` is not `None`.
- Every new state read or write sits in a `try` that logs and carries on with no approval, like `_marked_shown`.

- [ ] **Step 4: Run the tests**

Run: `cd solution && python3 -m unittest discover -s tests`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add solution
git commit -m "feat: the hook approves keep and drop after a proposal and a yes"
```

---

### Task 5: The Stop backstop

**Files:**
- Modify: `solution/scripts/nsitlib/events.py`
- Test: `solution/tests/test_hooks_stop.py`

**Interfaces:**
- Consumes: Task 4's `_stop`, `SessionState.nudged`, `SessionState.tool_calls`, `hookio.block_stop`.
- Produces: `STOP_AFTER_TOOL_CALLS = 3` and `STOP_REASON` in `events.py`.

- [ ] **Step 1: Write the failing tests**

```python
from __future__ import annotations

import unittest

from tests import support

REASON = ("nsit: the person's message at the start of this turn may have stated a decision, correction or reason. "
          "If it is worth keeping, propose it now in one line (remember skill). If not, end without mentioning this.")
PROPOSAL = "Keep as a rule: 'Use pnpm' (everywhere)? yes/no"


class StopBackstopTest(unittest.TestCase):
    def setUp(self):
        self.data = support.temp_dir(self)
        self.project = support.make_project(self, {"README.md": "x\n"})

    def hook(self, event, session="s1", **fields):
        payload = {"session_id": session, "hook_event_name": event, "cwd": str(self.project), **fields}
        code, out, err = support.run_hook(event, payload, self.project, self.data)
        self.assertEqual(code, 0, err)
        return out

    def turn(self, prompt, tools, session="s1"):
        self.hook("UserPromptSubmit", session=session, prompt=prompt)
        for n in range(tools):
            self.hook("PreToolUse", session=session, tool_name="Bash", tool_input={"command": "ls %d" % n})

    def stop(self, message="Done.", active=False, session="s1"):
        return self.hook("Stop", session=session, stop_hook_active=active, last_assistant_message=message)

    def test_asks_once_after_a_long_turn_with_a_nudge_and_no_proposal(self):
        self.turn("fix the build, and never use npm here because the lockfile is pnpm", 3)
        self.assertEqual(self.stop(), {"decision": "block", "reason": REASON})
        self.assertIsNone(self.stop(active=True))
        self.assertIsNone(self.stop())

    def test_silent_cases(self):
        cases = [("fix the build, never use npm", 2, "Done.", False),            # a short turn
                 ("fix the build please", 5, "Done.", False),                     # no nudge
                 ("fix the build, never use npm", 5, PROPOSAL, False),            # it proposed
                 ("fix the build, never use npm", 5, "Done.", True)]              # already continuing
        for n, (prompt, tools, message, active) in enumerate(cases):
            session = "c%d" % n
            self.turn(prompt, tools, session=session)
            self.assertIsNone(self.stop(message, active, session=session), cases[n])

    def test_the_count_starts_again_each_turn(self):
        self.turn("never use npm", 2)
        self.stop()
        self.turn("and never use yarn either", 2)   # 4 calls in the session, 2 in this turn
        self.assertIsNone(self.stop())

    def test_the_proposal_made_after_the_question_is_noted(self):
        self.turn("fix the build, never use npm", 3)
        self.stop()
        self.stop(PROPOSAL, active=True)
        self.hook("UserPromptSubmit", prompt="yes")
        command = 'python3 "%s" keep --text \'Use pnpm\' --why \'the lockfile is pnpm\'' % support.NSIT
        out = self.hook("PreToolUse", tool_name="Bash", tool_input={"command": command})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "allow")
```

- [ ] **Step 2: Run them to see them fail**

Run: `cd solution && python3 -m unittest tests.test_hooks_stop -v`
Expected: the first test fails (Stop never answers); the last one passes already.

- [ ] **Step 3: Add the backstop to `_stop`**

After noting the proposal: when `state.nudged`, `state.tool_calls >= STOP_AFTER_TOOL_CALLS`, `state.proposal is None` and `stop_hook_active` is not true, return `block_stop(STOP_REASON)`. Clear `state.nudged` on every Stop, before the save, so it asks once.

- [ ] **Step 4: Run the tests**

Run: `cd solution && python3 -m unittest discover -s tests`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add solution
git commit -m "feat: Stop asks once when a nudge went unanswered in a long turn"
```

---

### Task 6: The skill, the README, the version

**Files:**
- Modify: `solution/skills/remember/SKILL.md`, `README.md`, `solution/.claude-plugin/plugin.json`

No test: skill and README text (Franko's testing rules). Task 7's live run is the proof.

- [ ] **Step 1: Rewrite the skill around the commands**

- Step 5 of "The six steps": on yes, run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/nsit.py" keep ...` and pass on the line it prints. Never write a file in `.claude/rules/`, `.claude/learned/` or `.claude/checks/` with Write or Edit, except a check of more than one line.
- A new section "The commands": the flag table from the spec, one example for a file rule, a command rule, a how-to rule (`--global`), a block (`keep --slug <slug> --breaks-edit '...' --block`), a rule with a one-line check, and `drop <slug>`.
- Quoting: every value in single quotes; an apostrophe is written `'\''`; never double quotes, since backticks run inside them.
- If `keep` prints a refusal, fix the flags and run it again; don't fall back to Write.
- Proposals about a rule that exists name its file in backticks: block, check, change and housekeeping.
- The housekeeping proposal opens with the line `nsit housekeeping:` and ends with a line that closes `yes/no`.
- A proposal is the last thing in the reply, with nothing after its `yes/no`.
- "Housekeeping at session start": Ended and Unused items are deleted with `drop`; a stale path in a rule is fixed with `keep --slug ... --text ...`.
- Remove what the script now does: choosing the slug and the folder, `said-by` and `said-on`, the `until-check` call before writing `merged:`, starting `broken` and `block`.
- Keep "Rule file format" as a reference for reading a rule; cut the parts that only told Claude how to write one.
- The skill must end shorter than its 264 lines.

- [ ] **Step 2: Update the README**

- "Using it": type `yes`; the rule is written by `nsit.py keep` with no second prompt. Drop the sentence about approving Claude Code's own prompt and the one about `claude -p` refusing the write.
- "What it writes, and where": rule files and one-line check files are written by `keep` after your yes, deleted by `drop`; the line "the scripts only ever change the `broken:` count" goes.
- "Hooks": the UserPromptSubmit, PreToolUse rows gain the gate; a new Stop row. "the six hooks" becomes seven wherever it is said.
- "Secrets": `keep` refuses a secret in any value, and the hook denies such a command.
- "In this repo": `keep.py`, `approve.py`, `gate.py`; CLI verbs `keep`, `drop`.
- "Running the tests": the new count, read from the suite's last line.

- [ ] **Step 3: Bump the version**

`solution/.claude-plugin/plugin.json`: `"version": "0.2.0"`.

- [ ] **Step 4: Check and commit**

Run: `./check` from the repo root, and the whole suite.
Expected: no FAIL; all tests pass.

```bash
git add README.md solution
git commit -m "docs: the skill and the README for keep and drop"
```

---

### Task 7: Live run, then the pull request

**Files:**
- Modify: `docs/superpowers/specs/2026-12-14-keep-command-design.md` (an "As built" section, a few lines)

- [ ] **Step 1: Scripted run**

In a fresh throwaway git project under `/Users/Shared/` with a `src/checkout/` folder and a branch `redesign` that has one commit of its own, with `try-plugin`'s environment and flags and the default permission mode:

1. `claude -p "Add a comment to README.md. Oh, and leave src/checkout alone until the redesign branch is merged, it rewrites that page." --output-format json`
   Expected: the reply ends with a `Keep as a rule:` proposal; no rule file exists.
2. `claude -p --resume <session id> "yes" --output-format json`
   Expected: a rule file under `.claude/rules/` with `paths`, `until: { merged: "redesign" }`, `said-by` from git and today's date; `permission_denials` in the JSON is empty.
3. `claude -p --resume <session id> "delete that rule again" --output-format json`
   Expected: Claude proposes; nothing is deleted. Then `--resume ... "yes"`: the file is gone.

- [ ] **Step 2: Interactive run, by Franko**

Give Franko `./try-plugin /Users/Shared/<project>` and the first prompt of step 1. He types `yes` and reports whether any permission prompt showed. Also ask him for one long working turn that holds "because" or "don't" in its prompt, to see whether the Stop question appears and how it reads.

- [ ] **Step 3: Count the Stop question**

Search the runs' transcripts (under `~/.claude/projects/<path-slug>/`) for the first words of `STOP_REASON`. Write down in "As built" how many of the runs' turns got the Stop question. If it fired on most long turns that held no decision, raise `STOP_AFTER_TOOL_CALLS` and say so there.

- [ ] **Step 4: Fix what the runs show**

Each fault gets a failing test in the task's test file first, then the fix, then a commit of its own.

- [ ] **Step 5: Write "As built" and open the pull request**

"As built": what differs from the spec and why, the results of steps 1 to 3. Then:

```bash
git add docs/superpowers/specs/2026-12-14-keep-command-design.md
git commit -m "docs: as-built notes for the keep command"
git push -u origin feat/keep-command
```

Write the PR body in terse voice (the PR shape: 2-3 sentences on what changes and what a person using nsit sees), check it with `wf voice check --kind pr`, open it with `gh pr create --body-file <file>`, and merge with a plain `gh pr merge <n> --merge` once the suite and `./check` are green.
