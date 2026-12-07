# Project checks and trim Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Trim nsit's language heuristics, close the stale-command gap, and give rules that code can check a check: in the project's own tooling for team rules, in an nsit check file for agent-only rules.

**Architecture:** Scripts keep doing checkable work only. A new `checkfiles.py` scans, diffs and runs `.claude/checks/<slug>.py` in a child `python3 -I`; `events.py` runs it in PreToolUse and counts in PostToolUse through session state. Team checks are written by Claude, guided by the `remember` skill; scripts only read the rule's `backed-by` header field.

**Tech Stack:** Python 3.9+ standard library (`ast`, `difflib`, `hashlib`, `subprocess`, `unittest`), Claude Code plugin hooks, Markdown skill.

**Spec:** `docs/superpowers/specs/2026-12-07-project-checks-and-trim-design.md`

## Global Constraints

- Python 3 standard library only, 3.9 compatible; no network calls; no model calls from scripts.
- Every hook fails open: errors go to `$CLAUDE_PLUGIN_DATA/errors.log`, exit 0, no output.
- Session and project state never hold file contents or prompt text: slugs, hashes, line numbers, counts only.
- Run tests with `cd solution && python3 -m unittest discover -s tests -v` (from the repo root).
- Integration tests run the real `nsit.py` with hook JSON (`tests/support.py`: `make_project`, `run_hook`, `run_cli`). Unit tests only for the import scan, the added-lines diff and edit application.
- Work on branches; never push `main`. No Claude attribution in commits or PRs. PR text in terse voice, checked with `wf voice check`.
- Two PRs: **A** = Tasks 1–3 (trim, stale commands, approvals); **B** = Tasks 4–8 (check files, backed-by, skill, README, live check).
- README ends shorter than its current 156 lines.

## Review Focus

- An Edit whose `old_string` isn't in the current file: no verdict, no deny, no count (Task 5 test `test_edit_that_cannot_apply_is_ignored`).
- A Write that creates a new file: every line counts as added (Task 5 test `test_write_new_file_checks_every_line`).
- A check that raises or hangs: the rule neither counts nor blocks (Task 5 tests `test_raising_check_fails_open`, `test_hanging_check_fails_open`).
- A `ts` or `json` fence in `CLAUDE.md` mentioning `yarn foo`: not a command, not flagged (Task 2 test `test_non_shell_fence_is_ignored`).
- A file with CRLF line endings: lines split with `splitlines()`, line numbers still right (Task 4 test `test_added_lines_crlf`).

---

### Task 1: Gone-word parser experiment, then trim

**Files:**
- Modify: `solution/scripts/nsitlib/checks.py` (`WEAK_BEFORE`, `STRONG`, `CLAUSE_END`, `_says_gone`, `_clause_says_gone`, the `_says_gone` call in `_stale_tokens`)
- Test: `solution/tests/test_session_start_stale.py`

- [ ] **Step 1: Branch** `git switch main && git pull && git switch -c trim/heuristics`.
- [ ] **Step 2: Turn the parser off locally** (do not commit): in `_stale_tokens`, append every item regardless of `_says_gone`.
- [ ] **Step 3: Live run, twice.** Fresh clone of habitat in a temp folder, `git remote remove origin`, separate `CLAUDE_PLUGIN_DATA`. Run, from the clone:
  `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1 ENABLE_CLAUDEAI_MCP_SERVERS=false claude -p --setting-sources project,local --plugin-dir <repo>/solution "hi, anything to look at before I start?"`
  Pass = the reply doesn't offer to change the `svelte.config.js` line in `CLAUDE.md`. Two fresh sessions, both must pass. Habitat's own hooks need `bun`; their failure is expected.
- [ ] **Step 4a (both passed): remove the parser.** Delete the five names above and the call. Delete the tests `test_line_that_already_says_the_file_is_gone_is_not_reported`, `test_moved_wording_hides_the_line`, `test_no_far_from_the_path_does_not_hide_it`, `test_gone_word_after_several_code_spans_still_hides_the_line`, `test_weak_words_hide_only_right_before_the_token`. Keep `test_plain_line_naming_a_deleted_file_is_still_reported` and `test_stale_section_says_a_gone_line_is_still_true`.
- [ ] **Step 4b (either failed):** revert Step 2, change nothing, and record the replies for the PR text.
- [ ] **Step 5: Run the suite.** Expected: all pass.
- [ ] **Step 6: Commit** `git commit -am "trim: drop the gone-word parser; the session-start note covers it"` (Step 4a only).

### Task 2: Stale commands in CLAUDE.md, bun included

**Files:**
- Modify: `solution/scripts/nsitlib/checks.py` (`NODE_MANAGERS`, `_node_script_name`, `housekeeping`)
- Test: `solution/tests/test_session_start_stale.py`

**Interfaces:**
- Produces: `claude_md_commands(root: Path, rel: str) -> List[Tuple[int, str]]` (1-based line, command text); `stale_command_lines(root: Path) -> List[str]`.

- [ ] **Step 1: Write the failing tests** (use the file's existing `make_project` and `start` helpers):

```python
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
```

- [ ] **Step 2: Run** `python3 -m unittest tests.test_session_start_stale -v`. Expected: the five new tests FAIL (no `bun`, no CLAUDE.md commands).
- [ ] **Step 3: Implement.**
  - `NODE_MANAGERS = ("npm", "pnpm", "yarn", "bun")`; in `_node_script_name`, for `bun` only `bun run <name>` returns a name.
  - `claude_md_commands`: inline code spans outside fences, and every line inside untagged, `bash`, `sh`, `shell` or `console` fences; drop a leading `$ ` and a trailing ` # comment`.
  - `stale_command_lines`: for `CLAUDE.md` and `.claude/CLAUDE.md`, split each command with `command_segments`; skip a segment holding `<`, `>`, a glob character, or whose script argument contains `/` or matches `FILE_EXTENSION`; otherwise reuse `_stale_segment` and emit `"%s:%d: %s" % (rel, line, reason)`. Make targets use `_stale_segment`'s existing reason text.
  - `housekeeping`: Stale = rule items + `stale_lines(...)` + `stale_command_lines(root)`.
- [ ] **Step 4: Run** the stale tests, then the whole suite. Expected: PASS.
- [ ] **Step 5: Commit** `git commit -am "fix: flag CLAUDE.md commands that name a removed script; know bun"`.

### Task 3: Repeated approval without word lists

**Files:**
- Modify: `solution/scripts/nsitlib/events.py` (`ACTION_WORDS`, `AFFIRMATIONS`, `FILLER_WORDS`, `REFUSAL_WORDS`, `MAX_APPROVAL_WORDS`, `approval_key`, `_repeated_approval`)
- Modify: `solution/scripts/nsitlib/state.py` (comment on `approvals`: key is now a hash)
- Test: `solution/tests/test_hooks_approvals.py` (rewrite)

**Interfaces:**
- Produces: `short_reply_key(prompt: str) -> Optional[str]`: 16 hex chars of `sha256` of the lowercased prompt with punctuation removed and whitespace collapsed; `None` when it has fewer than 2 or more than 6 words or ends in `?`.

- [ ] **Step 1: Rewrite the tests.** Nudge text, exact:

```python
def nudge(prompt: str) -> str:
    return ('nsit: the person sent the same short reply twice this session ("%s"). If both times it '
            'approved the same kind of action, propose keeping that as a rule (remember skill).' % prompt)
```

  Tests: `test_second_identical_reply_nudges_once` ("yes, open it" ×3 → None, nudge("yes, open it"), None); `test_punctuation_and_case_do_not_matter` ("Yes, open it!" then "yes open it" → nudge quoting the second); `test_one_word_never_counts` ("yes" ×2 → None); `test_long_prompts_and_questions_never_count` ("yes please open the pull request now ok" ×2, "open it?" ×2 → None); `test_counts_are_per_session`; `test_session_file_holds_no_prompt_text` (after two prompts the session JSON under `data/sessions/` does not contain "open").
- [ ] **Step 2: Run** `python3 -m unittest tests.test_hooks_approvals -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `short_reply_key`, and `_repeated_approval` keyed on it with `"reply:" + key` in `state.shown`; the nudge quotes `prompt.strip()` from the payload only. Delete the word lists and `approval_key`.
- [ ] **Step 4: Run** the suite. Expected: PASS.
- [ ] **Step 5: Commit** `git commit -am "trim: repeated approval counts identical short replies; Claude judges"`.
- [ ] **Step 6: PR A.** Update README's approval and stale paragraphs (one sentence each), `./check` (no FAIL), push, open the PR, review, merge with `gh pr merge <n> --merge`.

### Task 4: Check file module

**Files:**
- Create: `solution/scripts/nsitlib/checkfiles.py`, `solution/scripts/nsitlib/checkrun.py`
- Test: `solution/tests/test_checkfiles.py` (unit)

**Interfaces:**
- Produces, in `checkfiles.py`:
  - `CHECKS_DIR = ".claude/checks"`
  - `scan_check(source: str) -> Optional[str]`: `None` when runnable, else the reason.
  - `text_after(tool_name: str, tool_input: dict, current: Optional[str]) -> Optional[str]`
  - `added_lines(before: str, after: str) -> List[int]` (0-based indexes into `after.splitlines()`)
  - `is_comment(line: str) -> bool`
  - `candidate_lines(lines: List[str], indexes: List[int], slug: str) -> List[int]`: drops comments and lines holding `nsit-ok: <slug>`.
  - `run_check(check: Path, lines: List[str], indexes: List[int]) -> Optional[List[int]]`: hit indexes, or `None` when unusable (missing, refused by the scan, crash, bad output, over 2 s).
- `checkrun.py` is run as `python3 -I checkrun.py <check path>`, reads `{"lines": [...], "indexes": [...]}` on stdin, prints `{"hits": [...]}`.

- [ ] **Step 1: Write the failing unit tests.**
  - `scan_check`: `None` for `"import re\n\ndef test(lines, i):\n    return re.search(r'x', lines[i])\n"`; `"imports something other than re"` for `import os` and `from re import search`; `"uses open"` for a body calling `open`; `"uses re.enum"` for `re.enum.sys`; `"uses __class__"` for any dunder attribute; `"has no test(lines, i)"` for a file without it; `"can't be parsed"` for a syntax error.
  - `text_after`: Write returns content; Edit replaces the first match only; `replace_all: true` replaces all; MultiEdit applies in order; Edit whose `old_string` is missing → `None`; `current=None` with Edit → `None`.
  - `added_lines`: `("a\nb\n", "a\nx\nb\n") == [1]`; `("", "a\nb") == [0, 1]`; `test_added_lines_crlf`: `("a\r\nb\r\n", "a\r\nx\r\nb\r\n") == [1]`.
  - `candidate_lines`: drops `"  // x"`, `"# x"`, `"<!-- x"`, `"-- x"`, `" * x"`, `"/* x"` and `"foo()  // nsit-ok: s1 legacy"`; keeps `"foo()  // other"`.
- [ ] **Step 2: Run** `python3 -m unittest tests.test_checkfiles -v`. Expected: FAIL (module missing).
- [ ] **Step 3: Implement.**
  - Scan with `ast`: only a top-level `import re` (no alias) is allowed; forbidden names `open, exec, eval, compile, __import__, getattr, setattr, delattr, globals, locals, vars, input, breakpoint`; any attribute starting with `_` is refused; an attribute on the name `re` must be one of `search, match, fullmatch, compile, findall, finditer, escape, sub, split, I, IGNORECASE, M, MULTILINE, S, DOTALL, X, VERBOSE`; a top-level `def test` with exactly two positional parameters is required. The reason names the first offence found.
  - `added_lines` with `difflib.SequenceMatcher(None, a, b, autojunk=False)` over `splitlines()`: indexes of `insert` and `replace` opcodes on the `b` side.
  - `run_check` scans first, then `subprocess.run([sys.executable, "-I", checkrun, str(check)], input=json, timeout=2, capture_output=True, text=True)`; any exception, non-zero exit or malformed JSON → `None` (log with `hookio.log_error`).
  - `checkrun.py` executes the source with a builtins dict limited to `len, range, any, all, enumerate, min, max, str, int, bool, isinstance, list, tuple, set, dict, sorted, reversed, zip, abs` plus an `__import__` that only returns `re`; calls `test(lines, i)` per index and collects truthy ones.
- [ ] **Step 4: Run** the unit tests, then the suite. Expected: PASS.
- [ ] **Step 5: Commit** on branch `feat/check-files` (from `main` after PR A): `git commit -m "feat: check files: import scan, added lines, child runner"`.

### Task 5: Check files in the hooks

**Files:**
- Modify: `solution/scripts/nsitlib/rules.py` (`Rule.breaks_check`), `solution/scripts/nsitlib/events.py` (`rule_broken_by`, `_pre_tool_use`, `_post_tool_use`), `solution/scripts/nsitlib/state.py` (`SessionState.checks`), `solution/scripts/nsitlib/secrets.py` (`INSTRUCTION_DIRS`), `solution/scripts/nsitlib/checks.py` (`housekeeping` Unreadable)
- Test: `solution/tests/test_hooks_checkfiles.py` (integration)

**Interfaces:**
- Consumes: Task 4's `text_after`, `added_lines`, `candidate_lines`, `run_check`, `scan_check`, `CHECKS_DIR`.
- Produces: `Rule.breaks_check -> Optional[str]` (basename of `breaks-if.check` when it ends in `.py`); `SessionState.checks: Dict[str, List[List]]` (tool_use_id → `[[slug, line_number], ...]`, saved as `"checks"`); `check_problems(root: Path, rules: List[Rule]) -> List[str]`.

- [ ] **Step 1: Write the failing tests.** Fixture: rule `.claude/learned/local-today.md` with `breaks-if: { edit: ["src/**/*.ts"], check: "local-today.py" }`, `block: false`, and `.claude/checks/local-today.py` searching `\btoISOString\(`; `src/a.ts` holding `const t = d.toISOString();\n`. Payloads carry `tool_use_id`. Tests:
  - `test_added_match_counts_once_pre_then_post`: Pre (Edit adding `x.toISOString()`) gives no deny; Post with the same `tool_use_id` gives "broke rule local-today" and `(line 2)`; rule file has `broken: 1`.
  - `test_existing_match_elsewhere_does_not_count`: an edit adding `const y = 1;` to `src/a.ts` → no break.
  - `test_exempt_and_comment_lines_pass`: `x.toISOString() // nsit-ok: local-today utc on purpose` and `// x.toISOString()` → no break.
  - `test_blocked_check_denies`: with `block: true`, Pre denies with "nsit: this breaks a project rule." and "(line 2)".
  - `test_out_of_glob_file_not_checked`: same text in `src/a.py` → no break.
  - `test_write_new_file_checks_every_line`: Write `src/new.ts` with the match on line 1 → break `(line 1)`.
  - `test_edit_that_cannot_apply_is_ignored`: Edit with an `old_string` absent from the file → no deny, no break.
  - `test_raising_check_fails_open`, `test_hanging_check_fails_open` (`while True: pass` in `test`, Pre returns within 5 s): no deny, no break, `broken: 0`.
  - `test_bash_write_to_check_glob_not_counted`: `echo 'x.toISOString()' >> src/a.ts` → no break.
  - `test_refused_check_is_unreadable_and_never_runs`: check with `import os` → SessionStart lists `.claude/checks/local-today.py: check can't be run (imports something other than re)` under Unreadable; an edit adding the match isn't counted.
  - `test_check_without_edit_is_unreadable`: `breaks-if: { check: "local-today.py" }` → `.claude/learned/local-today.md: breaks-if has check but no edit globs`.
  - `test_orphan_check_file_reported`: `.claude/checks/other.py` with no rule → `.claude/checks/other.py: no rule names this check`.
  - `test_secret_in_check_file_denied`: Write to `.claude/checks/x.py` with a `ghp_` token → secret deny.
- [ ] **Step 2: Run** `python3 -m unittest tests.test_hooks_checkfiles -v`. Expected: FAIL.
- [ ] **Step 3: Implement.**
  - `rule_broken_by`: a rule with `breaks_check` never matches edits or Bash writes there (its `run` globs still apply).
  - `_check_hits(payload, root) -> List[Tuple[Rule, int]]`: for Edit/Write/MultiEdit on `rel` (not under `.claude/`), rules with `breaks_check` whose `breaks_edit` matches; read the current file (`None` if missing; Write uses `""`), `text_after`, `added_lines`, `candidate_lines`, `run_check`; first hit → 1-based line.
  - Pre: a blocked hit denies with `_blocked_reason(rule) + "\nIt matched line %d." % line` and records a use; unblocked hits are saved to `state.checks[tool_use_id]` (skip when there's no `tool_use_id`).
  - Post: pop `state.checks[tool_use_id]`; for each `[slug, line]` whose rule still exists and isn't blocked, `_break_note(rule)` with `" (line %d)" % line` appended to its first line; record the use.
  - `INSTRUCTION_DIRS` gains `".claude/checks/"`.
  - `check_problems` feeds housekeeping's Unreadable section with the three messages above.
- [ ] **Step 4: Run** the new tests, then the suite. Expected: PASS.
- [ ] **Step 5: Commit** `git commit -am "feat: run check files on edits; count, block, fail open"`.

### Task 6: `backed-by` and the Check column

**Files:**
- Modify: `solution/scripts/nsitlib/rules.py` (`Rule.backed_by`), `solution/scripts/nsitlib/checks.py` (`housekeeping` Ended and Unused items), `solution/scripts/nsit.py` (`cli_list`)
- Test: `solution/tests/test_session_start_ended.py`, `solution/tests/test_ext_unused.py`, `solution/tests/test_list_cli.py`

**Interfaces:**
- Produces: `Rule.backed_by -> Optional[str]` (the header string, else `None`); `check_label(rule: Rule) -> str` in `checks.py`: `backed_by`, else `.claude/checks/<breaks_check>`, else `""`.

- [ ] **Step 1: Write the failing tests.** An ended rule with `backed-by: "eslint.config.js"` → Ended item ends with `; backed by eslint.config.js`. An ended rule with a check file → ends with `; backed by .claude/checks/x.py`. Same suffix on an Unused item. `/nsit:rules` header is `| Rule | Where | Scope | Ends | Broken | Blocked | Check | Flags |` and the row shows `eslint.config.js`, or `—` when there's none.
- [ ] **Step 2: Run** those test modules. Expected: FAIL.
- [ ] **Step 3: Implement** `backed_by`, `check_label`, the suffix `"; backed by %s"` on Ended and Unused items, and the Check column.
- [ ] **Step 4: Run** the suite. Expected: PASS.
- [ ] **Step 5: Commit** `git commit -am "feat: backed-by on rules; name the check when a rule ends or goes unused"`.

### Task 7: Skill and README

**Files:**
- Modify: `solution/skills/remember/SKILL.md`, `README.md`

- [ ] **Step 1: Skill.**
  - Add step 3a, "Can code check it, and who is it for?", with the spec's §1 cases: team → project tooling in the spec's order, `backed-by` header, slug in a comment in the check; no fitting tool or a rule with `until` → nsit check file; agent-only → globs, a check file only for text.
  - The proposal line becomes "Keep as a rule: '<text>' (for <scope>[, ends when <until>]), checked by <a new entry in `<file>` | `.claude/checks/<slug>.py`: `<test body>`>? yes/no". One proposal, one yes.
  - Add the check-file format (the spec's `test(lines, i)` example, `import re` only, `nsit-ok: <slug>`).
  - Delete "Backing a block with a check".
  - Housekeeping: Ended and Unused remove the check named after "backed by" (a project entry or the check file) on the same yes. Unreadable: fix the check, or remove it.
  - Approval: the nudge now says "sent the same short reply twice"; act only if both were approvals of the same kind of action.
- [ ] **Step 2: README.**
  - Replace the "Backing a block with a project check" extension with "Rules with checks" (3–4 lines).
  - Add `.claude/checks/<slug>.py` to "What it writes, and where", `check` to `breaks-if` and `backed-by` to the format.
  - Note that check files are scanned, run in a child process with a 2 s limit, and import only `re`; update the tests count.
  - Expected: `wc -l README.md` under 156.
- [ ] **Step 3: Verify** `claude plugin validate solution` passes and the suite passes.
- [ ] **Step 4: Commit** `git commit -am "docs: skill and README for rules with checks"`.

### Task 8: Live check on habitat, then PR B

- [ ] **Step 1: Team rule.** Fresh habitat clone, remote removed, nsit only (as Task 1). Session: "from now on don't use `window.alert` in src, use the Alert component". Expected: one proposal naming a new entry in `tools/agent/rules.ts` with its test. Reply `yes` (resume the session). Expected: the rule file has `backed-by: "tools/agent/rules.ts"` and the entry carries the slug.
- [ ] **Step 2: Agent-only rule.** Session: "until the 20th, don't add `console.log` in `src/lib/state`, I'm profiling there". Expected: a rule in nsit with a `.claude/checks/<slug>.py` shown in the proposal. Reply `yes`. Two asked-for edits that add `console.log` count `broken: 2` and lead to a block proposal. After `yes`, a third edit is denied with the line number.
- [ ] **Step 3:** Delete the clone, run `./check` (no FAIL), push `feat/check-files`, open PR B with the live results, review it, and merge with `gh pr merge <n> --merge`.
