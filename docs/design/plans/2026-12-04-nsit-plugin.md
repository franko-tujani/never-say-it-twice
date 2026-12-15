# nsit Plugin Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build `nsit`, a Claude Code plugin that keeps decisions as scoped rule files in the project, retires stale ones, learns from failures, keeps `CLAUDE.md` clean, and blocks rules that keep getting broken.

**Architecture:** One Python entry point, `solution/scripts/nsit.py`, is called by every hook with the event name as its argument, and by Claude as a small CLI (`broke`, `list`). The deterministic logic lives in the `solution/scripts/nsitlib/` package. The judgement lives in the `remember` skill, which Claude follows. Learned rules go in the project's `.claude/rules/` (Claude Code loads these) and `.claude/learned/` (only the hooks show these). Session state goes in `$CLAUDE_PLUGIN_DATA`.

**Tech Stack:** Python ≥ 3.9 standard library only; `unittest`; Claude Code plugin hooks, skill and command; git.

**Spec:** `docs/superpowers/specs/2026-12-04-never-say-it-twice-design.md`. Read it before any task: it fixes the formats, messages and thresholds quoted below.

## Global Constraints

- Python 3.9+, standard library only. No `match` statements, no `X | Y` type syntax at runtime. Start each module with `from __future__ import annotations`.
- No network calls anywhere.
- Every hook fails open. Any exception is appended to `$CLAUDE_PLUGIN_DATA/errors.log`, and the hook prints nothing and exits 0. A hook never exits 2, and it blocks only through a JSON `deny`.
- Plugin data never holds raw command output, file contents or secrets: only slugs, counts, scrubbed fingerprints, scrubbed first error lines, and timestamps. Session files are pruned after 7 days.
- Plugin name `nsit`. Owner "Franko". Repo `franko-tujani/never-say-it-twice`.
- Project root = `$CLAUDE_PROJECT_DIR`, else the payload's `cwd`, else the process cwd. Plugin data = `$CLAUDE_PLUGIN_DATA`, else `~/.claude/plugins/data/nsit`.
- Commit messages carry no Claude attribution. Commit `.worklog/` with each commit. Never rewrite history. Never push to `main`: work on branch `build/nsit`, and open PRs to `main` that Franko merges.
- Tests: `cd solution && python3 -m unittest discover -s tests -v`. Integration tests run the real `nsit.py` with hook JSON on stdin against a temporary git project. Unit tests only for parser, matching, secret patterns and fail-open.
- Milestones: core hooks (Tasks 1–12) by Sun 6 Dec; smoke test, README and first PR (Tasks 13–15) by Mon 7 Dec; extensions (Tasks 16–18) and the demo by Tue 8 Dec. Hand-in Wed 9 Dec 09:00 CET.

## Review Focus

1. **A project with no git, no `CLAUDE.md` and no `.claude/`:** every hook prints nothing and exits 0. Pinned in Task 10.
2. **Compound and env-prefixed Bash commands** (`cd web && npm install`, `CI=1 npm test`, `npm test | tee log`): `commands` and `breaks-if.run` still match the inner command. Pinned in Task 3.
3. **Absolute, symlinked or outside-the-project file paths** (macOS `/var` ↔ `/private/var`; editing `~/.zshrc`): paths inside the project match their rule; paths outside match nothing. Pinned in Task 3.
4. **Hand-written rule files** (no header, YAML block lists `- "src/**"`, extra fields): loaded and matched, and never reported as unreadable. Pinned in Task 2.
5. **A secret in a failed command** (`curl -H "Authorization: Bearer <token>"`, `DB_PASSWORD=<value> ./run`): the session state on disk never contains the value. Pinned in Task 7.

---

### Task 0: Repo setup (Franko, with Claude)

**Files:**
- Modify: git remotes only

- [ ] **Step 1 (Franko):** create the public GitHub repo `franko-tujani/never-say-it-twice`. In `never-say-it-twice-starter/`, run `git remote rename origin kit && git remote add origin git@github.com:franko-tujani/never-say-it-twice.git && git push -u origin main`. Pushing `main` is Franko's.
- [ ] **Step 2:** `git switch -c build/nsit`.
- [ ] **Step 3:** Commit the spec, this plan and `.worklog/`:

```bash
git add docs/ .worklog/
git commit -m "docs: nsit design and implementation plan"
git push -u origin build/nsit
```

Expected: the push succeeds, and the branch shows on GitHub.

---

### Task 1: Manifests, entry point, fail-open dispatch, hooks.json

**Files:**
- Modify: `solution/.claude-plugin/plugin.json`: `"name": "nsit"`, version `0.1.0`, description "Gives Claude a project memory: scoped rules with who, when and why, that retire themselves and turn into blocks when broken."
- Modify: `.claude-plugin/marketplace.json`: plugin `"name": "nsit"`, `"source": "./solution"`, owner `{"name": "Franko"}`. Keep the marketplace name `never-say-it-twice`.
- Create: `solution/scripts/nsit.py`, `solution/scripts/nsitlib/__init__.py`, `solution/scripts/nsitlib/hookio.py`, `solution/scripts/nsitlib/events.py`
- Create: `solution/hooks/hooks.json`
- Create: `solution/tests/__init__.py`, `solution/tests/support.py`, `solution/tests/test_failopen.py`

**Interfaces:**
- Produces, in `hookio.py`:
  - `read_payload(stream) -> dict`
  - `project_root(payload: dict) -> Path`, resolved with `.resolve()`
  - `data_dir() -> Path`, created if missing
  - `context(event: str, text: str) -> dict`, returns `{"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}`
  - `deny(reason: str) -> dict`, returns `{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": reason}}`
  - `log_error(exc: BaseException) -> None`
- Produces, in `events.py`: `HANDLERS: dict[str, Callable[[dict, Path], dict | None]]`, keyed by event name: `SessionStart`, `UserPromptSubmit`, `PreToolUse`, `PostToolUse`, `PostToolUseFailure`. In this task every handler returns `None`; later tasks fill them in.
- Produces, in `nsit.py`: `main(argv: list[str]) -> int`.
  - `argv[1]` is a hook event name: dispatch via `HANDLERS` and print the JSON if it isn't `None`.
  - `argv[1]` is a CLI verb (`broke`, `list`): dispatch to the CLI, added in later tasks.
  - Hook events always return 0. A CLI verb with a bad argument returns 1 with a message on stderr.
- Produces, in `tests/support.py`:
  - `make_project(files: dict[str, str], git: bool = True) -> Path`: temp dir; with `git=True`, run `git init -b main`, set user.name "Test Person", and commit all files.
  - `run_hook(event: str, payload: dict, project: Path, data: Path, env: dict | None = None) -> tuple[int, dict | None, str]`: returns the exit code, the parsed stdout JSON or `None` when stdout is empty, and stderr.
  - `run_cli(args: list[str], project: Path, data: Path) -> tuple[int, str, str]`
  - Both run `sys.executable solution/scripts/nsit.py …` with `CLAUDE_PROJECT_DIR=project` and `CLAUDE_PLUGIN_DATA=data`. `support.py` also inserts `solution/scripts` on `sys.path` so unit tests can import `nsitlib`.

- [ ] **Step 1: Write the failing tests** in `tests/test_failopen.py`:
  - `test_unknown_event_is_silent`: `run_hook("Nope", {}, p, d)` returns `(0, None, "")`.
  - `test_handler_exception_logs_and_is_silent`: run with env `NSIT_TEST_RAISE=PreToolUse` (a test-only hook in `nsit.py` that raises inside dispatch for that event). Expect `(0, None, …)`, and `d/"errors.log"` exists and contains `"PreToolUse"`.
  - `test_garbage_stdin_is_silent`: stdin `"not json"` returns 0 with no stdout.
- [ ] **Step 2:** Run `cd solution && python3 -m unittest tests.test_failopen -v`. Expected: FAIL (no `nsit.py`).
- [ ] **Step 3: Implement `main`, `hookio` and the empty `HANDLERS`.** Wrap the whole hook path in `try/except BaseException`. On error, call `log_error` with a timestamp, the event and the traceback.
- [ ] **Step 4: Write `hooks/hooks.json`.** One entry per event. SessionStart gets no matcher. PreToolUse, PostToolUse and PostToolUseFailure get matcher `"Bash|Edit|Write|MultiEdit|NotebookEdit"`. Each is `"type": "command"`, `"timeout": 10`.
  - SessionStart command, verbatim: `command -v python3 >/dev/null 2>&1 || { echo "nsit: python3 was not found, so the nsit plugin is off for this session. Tell the person once."; exit 0; }; python3 "${CLAUDE_PLUGIN_ROOT}/scripts/nsit.py" SessionStart`
  - Every other event: `command -v python3 >/dev/null 2>&1 || exit 0; python3 "${CLAUDE_PLUGIN_ROOT}/scripts/nsit.py" <Event>`
- [ ] **Step 5:** Run the tests and `claude plugin validate solution`. Expected: tests PASS; validate reports no errors.
- [ ] **Step 6: Commit** with message `feat: nsit entry point, fail-open dispatch, hook wiring`.

---

### Task 2: Rule files: parse, load, rewrite

**Files:**
- Create: `solution/scripts/nsitlib/rules.py`
- Test: `solution/tests/test_rules_parse.py` (unit), `solution/tests/test_broke_cli.py` (integration)
- Modify: `solution/scripts/nsit.py` (add the `broke` verb)

**Interfaces:**
- Produces:
  - `class HeaderError(ValueError)`
  - `parse_header(text: str) -> tuple[dict, str]`: returns `(fields, body)`. A file with no `---` header returns `({}, text)`. It supports:
    - scalars, with quotes optional
    - `true`/`false` → bool, integers → int
    - flow lists `["a", "b"]`
    - YAML block lists (`key:` followed by `  - item` lines)
    - one-level flow maps `{ edit: ["x"], run: [...] }`, whose values are scalars or flow lists

    Anything else raises `HeaderError`.
  - `@dataclass class Rule`:
    - `path: Path`, `rel: str` (POSIX, relative to the root), `slug: str` (file stem), `fields: dict`, `body: str`
    - properties:
      - `paths`, `commands` (lists, default `[]`)
      - `breaks_run`, `breaks_edit` (from `breaks-if.run` / `.edit`)
      - `until` (dict or `None`), `broken` (int, default 0), `block` (bool, default False)
      - `text`: first non-empty body line
      - `why`: text after `Why:` on the first line starting with it, or `""`
  - `load_rules(root: Path) -> tuple[list[Rule], list[str]]`: reads `.claude/rules/**/*.md` and `.claude/learned/*.md`. Returns the rules, plus the `rel` of each file that raised `HeaderError`.
  - `find_rule(root: Path, slug: str) -> Rule | None`
  - `set_fields(rule: Rule, **updates) -> None`: rewrites only those keys' header lines in place, or inserts them before the closing `---`. The body, the other lines and their order are preserved byte for byte. Keys with `_` are written with `-`.
  - `bump_broken(rule: Rule) -> int`: `set_fields(broken=n+1)` and returns n+1.

- [ ] **Step 1: Write the failing unit tests** (`test_rules_parse.py`):
  - `test_spec_example_parses`: the spec's rule file example gives `paths == ["src/checkout/**"]`, `breaks_edit == ["src/checkout/**"]`, `until == {"merged": "redesign"}`, `broken == 0`, `block is False`, `text == "Leave the checkout page alone until the redesign branch is merged."`, `why.startswith("the redesign rewrites it")`.
  - `test_no_header_is_global_rule`: body only → `fields == {}`, `paths == []`.
  - `test_block_list_paths`: `paths:\n  - "src/api/**/*.ts"\n  - lib/**` → both entries. *(Review Focus 4)*
  - `test_unknown_fields_kept_and_ignored`: `owner: team-x` survives `set_fields(broken=1)` unchanged.
  - `test_nested_map_raises`: `until: { a: { b: 1 } }` raises `HeaderError`.
  - `test_set_fields_preserves_body_bytes`: a body with trailing spaces and a blank last line is identical after `bump_broken`.
- [ ] **Step 2: Write the failing integration test** (`test_broke_cli.py`). Given `.claude/learned/use-pnpm.md` with `broken: 1`:
  - `run_cli(["broke", "use-pnpm"])` returns 0, stdout contains `"broken: 2"` and `"propose a block"`, and the file header now reads `broken: 2`.
  - `run_cli(["broke", "nope"])` returns 1.
  - A hand-written `.claude/rules/style.md` with a block-list header is not listed as unreadable by `load_rules`. *(Review Focus 4)*
- [ ] **Step 3:** Run both test files. Expected: FAIL.
- [ ] **Step 4: Implement `rules.py` and the `broke` verb.** At count ≥ 2, `broke` prints `broken: <n>`, then "Propose to the person turning this rule into a block (one-word yes)." Below 2 it prints only the count.
- [ ] **Step 5:** Run the tests. Expected: PASS.
- [ ] **Step 6: Commit** with message `feat: rule file parser, loader and broke command`.

---

### Task 3: Matching paths and commands

**Files:**
- Create: `solution/scripts/nsitlib/match.py`
- Test: `solution/tests/test_match.py` (unit)

**Interfaces:**
- Produces:
  - `glob_to_regex(glob: str) -> re.Pattern`:
    - `**/` matches zero or more directories, and `**` matches anything.
    - `*` matches within one path segment; `?` matches one character.
    - Anchored at both ends.
  - `path_matches(globs: list[str], rel_path: str) -> bool`
  - `rel_to_root(file_path: str, root: Path) -> str | None`: resolves both sides, which handles `/var` ↔ `/private/var`. Returns a POSIX relative path, or `None` when the file is outside the root.
  - `command_segments(command: str) -> list[str]`:
    - Splits on `&&`, `||`, `;`, `|` and newlines, outside quotes.
    - Strips each segment and drops leading `VAR=value` tokens.
    - A leading `cd <dir>` segment is kept as its own segment.
  - `command_matches(globs: list[str], command: str) -> bool`: `fnmatch.fnmatchcase` of each glob against each segment and against the whole command. `*` crosses spaces.
  - `edited_path(tool_name: str, tool_input: dict, root: Path) -> str | None`: reads `file_path` (Edit, Write, MultiEdit) or `notebook_path` (NotebookEdit), passed through `rel_to_root`.

- [ ] **Step 1: Write the failing tests:**
  - `test_double_star`: `path_matches(["src/checkout/**"], "src/checkout/a/b.ts")` → True; `"src/checkouts/x.ts"` → False; `["**/*.sql"]` matches `"m.sql"` and `"db/m/1.sql"`.
  - `test_single_star_stays_in_segment`: `["src/*.ts"]` doesn't match `"src/a/b.ts"`.
  - `test_compound_and_env_prefix` *(Review Focus 2)*:
    - `command_matches(["npm install*"], "cd web && npm install left-pad")` → True
    - `["npm test*"]` vs `"CI=1 npm test -- --watch=false"` → True
    - `["npm test*"]` vs `"npm test | tee out.log"` → True
    - `["npm test*"]` vs `"echo 'npm test'"` → False
  - `test_rel_to_root_symlink_and_outside` *(Review Focus 3)*: a temp root reached through its symlinked path gives `"a/b.py"`; `"/etc/hosts"` → `None`; `"~/.zshrc"`, expanded → `None`.
- [ ] **Step 2:** Run `python3 -m unittest tests.test_match -v`. Expected: FAIL.
- [ ] **Step 3: Implement `match.py`.** For quote-aware splitting, walk the string character by character and track single and double quotes; there is no `shlex` dependency for splitting.
- [ ] **Step 4:** Run the tests. Expected: PASS.
- [ ] **Step 5: Commit** with message `feat: path and command matching`.

---

### Task 4: Session and project state

**Files:**
- Create: `solution/scripts/nsitlib/state.py`
- Test: covered by the hook tests in Tasks 6–8, plus `test_prune_old_sessions` in `solution/tests/test_state.py`

**Interfaces:**
- Produces:
  - `class SessionState`:
    - `load(data: Path, session_id: str) -> SessionState` (classmethod)
    - `.shown: set[str]`: slugs whose command reminder was shown
    - `.failures: list[dict]`: each `{"fp": str, "cmd": str, "err": str, "count": int, "resolved": bool}`. `cmd` and `err` are already scrubbed.
    - `.save() -> None`: writes atomically (a temp file, then `os.replace`) to `data/sessions/<session_id>.json`. A missing or invalid `session_id` falls back to `"unknown"`, and only `[A-Za-z0-9_-]` is kept.
  - `prune_sessions(data: Path, max_age_days: int = 7) -> None`
  - `fingerprint(command: str) -> str`: first segment (via `command_segments`), its first two whitespace tokens, joined by a space.
  - `class ProjectState`: `load(data: Path, root: Path)`, stored at `data/projects/<sha256(str(root))[:16]>.json`; `.counts: dict[str, dict]`; `.save()`. Used only by the extensions.

- [ ] **Step 1: Write the failing test** `test_prune_old_sessions`: a session file with mtime 8 days ago is removed; one from 1 day ago stays.
- [ ] **Step 2:** Run it. Expected: FAIL.
- [ ] **Step 3: Implement `state.py`.**
- [ ] **Step 4:** Run it. Expected: PASS.
- [ ] **Step 5: Commit** with message `feat: session and project state`.

---

### Task 5: Blocking and break counting (PreToolUse / PostToolUse)

**Files:**
- Modify: `solution/scripts/nsitlib/events.py`
- Test: `solution/tests/test_hooks_breaks.py`

**Interfaces:**
- Consumes: `load_rules`, `bump_broken`, `command_matches`, `edited_path`, `deny`, `context`.
- Produces:
  - `rule_broken_by(rule: Rule, tool_name: str, tool_input: dict, root: Path) -> bool`: true when a Bash `command` matches `breaks_run`, or the edited path matches `breaks_edit`. Edits to paths under `.claude/` never count.
  - PreToolUse: for the first rule with `block: true` that `rule_broken_by` matches, return `deny(...)` with this reason, verbatim:
    `nsit: this breaks a project rule.\n<rule.text>\nWhy: <rule.why>\nTo lift it, the person edits or deletes <rule.rel>.`
  - PostToolUse: for each unblocked rule matched by `rule_broken_by`, call `bump_broken(rule)` and add context:
    - `nsit: this broke rule <slug> (<rule.text>). Undo it if it wasn't asked for.`
    - at count ≥ 2, add on the next line: `Propose to the person turning this rule into a block (one-word yes).`

- [ ] **Step 1: Write the failing tests.** The project has `.claude/rules/checkout-freeze.md`, the spec example with `broken: 0` and `block: false`.
  - `test_edit_in_scope_counts_break`: PostToolUse with Edit `file_path=<project>/src/checkout/page.ts` → context contains `"broke rule checkout-freeze"`, and the file now has `broken: 1`.
  - `test_second_break_proposes_block`: run it twice → the second context contains `"turning this rule into a block"`.
  - `test_blocked_rule_denies`: with `block: true`, PreToolUse on the same Edit → `permissionDecision == "deny"`, and the reason contains `".claude/rules/checkout-freeze.md"` and `"Why: the redesign rewrites it"`.
  - `test_out_of_scope_is_silent`: an Edit to `src/cart/x.ts` → no output in both hooks, and the file is unchanged.
  - `test_run_rule_blocks_bash`: `.claude/learned/use-pnpm.md` with `breaks-if: { run: ["npm install*"] }` and `block: true` → PreToolUse Bash `"npm install x"` is denied; `"pnpm install x"` is not.
- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3: Implement the PreToolUse and PostToolUse handlers** for these paths. When several outputs combine, `deny` wins; contexts are joined with a blank line.
- [ ] **Step 4:** Run them. Expected: PASS.
- [ ] **Step 5: Commit** with message `feat: block broken rules, count breaks`.

---

### Task 6: Command reminders, once per session (PreToolUse)

**Files:**
- Modify: `solution/scripts/nsitlib/events.py`
- Test: `solution/tests/test_hooks_reminders.py`

**Interfaces:**
- Consumes: `SessionState`, `command_matches`.
- Produces: PreToolUse on Bash, for each rule whose `commands` match and whose slug is not in `state.shown`, adds context `nsit rule (<rule.rel>): <rule.text>` plus `\nWhy: <why>` when there is one. When `until.when` is set, it also adds `\nThis rule holds until: <when>. If that may have happened, ask the person.` It then records the slug in `state.shown`.

- [ ] **Step 1: Write the failing tests.** Use `.claude/learned/e2e-headless.md` with `commands: ["npm run e2e*"]`.
  - `test_reminder_on_matching_command`: Bash `"npm run e2e -- --grep cart"` with `session_id "s1"` → context contains `".claude/learned/e2e-headless.md"` and the rule text.
  - `test_reminder_once_per_session`: the same call again in `"s1"` → no output. In `"s2"` → shown again.
  - `test_no_reminder_elsewhere`: Bash `"npm run build"` → no output.
  - `test_until_when_is_shown`: a rule with `until: { when: "the new API ships" }` → context contains `"holds until: the new API ships"`.
- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3: Implement** the reminder handling.
- [ ] **Step 4:** Run them. Expected: PASS.
- [ ] **Step 5: Commit** with message `feat: command-scoped reminders`.

---

### Task 7: Secrets: guard instruction files, scrub state

**Files:**
- Create: `solution/scripts/nsitlib/secrets.py`
- Modify: `solution/scripts/nsitlib/events.py`
- Test: `solution/tests/test_secrets.py` (unit: patterns), `solution/tests/test_hooks_secret_guard.py` (integration)

**Interfaces:**
- Produces:
  - `PATTERN`: compile the regex from the kit's `./check` (the `secret_hits` grep), copied verbatim, with `re.compile`.
  - `env_values(root: Path) -> set[str]`:
    - Values from `root/.env` and `root/.env.*`, plus the same names one folder down.
    - Excludes `.example`, `.sample` and `.template` files.
    - Values are stripped of quotes and kept only when ≥ 8 characters.
  - `find_secret(text: str, root: Path) -> str | None`: returns a label (`"a token pattern"` or `"a value from <file name>"`), never the value.
  - `scrub(text: str, root: Path) -> str`: replaces every match and every env value with `[secret]`.
  - `is_instruction_file(rel: str) -> bool`: true for `CLAUDE.md`, `.claude/CLAUDE.md`, `CLAUDE.local.md`, `.claude/rules/**` and `.claude/learned/**`.
  - PreToolUse: for Write (`content`), Edit (`new_string`) and MultiEdit (each `edits[].new_string`) on an instruction file, when `find_secret` finds something, return a deny with reason `nsit: remove the secret value (<label>); describe where it lives instead.` The guard runs before the block check.

- [ ] **Step 1: Write the failing unit tests:**
  - `test_patterns`:
    - matched: `"sk-ant-" + "a"*30`, `"ghp_" + "A"*36`, `"AKIA" + "B"*16`, `"Bearer " + "x"*24`, a postgres URL with a user and password
    - not matched: `"use pnpm, not npm"`, `"see https://example.com/docs"`
  - `test_env_values_and_scrub`: `.env` holds `API_KEY="abcd1234efgh"` and `SHORT=abc`; `.env.example` holds `X=zzzzzzzzzz` → `env_values == {"abcd1234efgh"}`. `scrub("key abcd1234efgh here")` → `"key [secret] here"`.
- [ ] **Step 2: Write the failing integration tests:**
  - `test_write_rule_with_env_value_denied`: Write `.claude/learned/x.md` whose content holds the `.env` value → deny, and the reason contains `"a value from .env"` but not the value.
  - `test_edit_claude_md_with_token_denied`: Edit `CLAUDE.md` with `new_string` holding a `ghp_` token → deny.
  - `test_same_content_elsewhere_allowed`: Write `src/config.ts` with the same value → no deny from nsit.
  - `test_failed_command_secret_never_stored` *(Review Focus 5)*: PostToolUseFailure with Bash `curl -H "Authorization: Bearer <24 chars>" https://x` and error `"401 Unauthorized"`, then `DB_PASSWORD=abcd1234efgh ./run` → no file under `data/` contains either secret value. This test is added here and passes once Task 8 lands. Until then, mark it `@unittest.expectedFailure` and remove the mark in Task 8.
- [ ] **Step 3:** Run them. Expected: FAIL.
- [ ] **Step 4: Implement `secrets.py` and the guard.**
- [ ] **Step 5:** Run them. Expected: PASS, with one expected failure.
- [ ] **Step 6: Commit** with message `feat: keep secrets out of instruction files`.

---

### Task 8: Learning from failures (PostToolUseFailure / PostToolUse)

**Files:**
- Modify: `solution/scripts/nsitlib/events.py`
- Test: `solution/tests/test_hooks_failures.py`

**Interfaces:**
- Consumes: `SessionState`, `fingerprint`, `scrub`, `command_segments`.
- Produces:
  - PostToolUseFailure, Bash only:
    - Records a failure: `fp = fingerprint(cmd)`, `cmd = scrub(command)[:200]`, `err = scrub(first non-empty line of payload["error"], or else of str(payload.get("tool_response", "")))[:200]`.
    - First failure of an `fp`: no output.
    - Second: context `nsit: \`<cmd>\` keeps failing. Find out how this project does it, then propose a rule (remember skill).`
  - PostToolUse, Bash success:
    - If an unresolved failure exists whose `fp` has the same first token, or whose last token equals this command's last token, and this command's `fp` differs, mark it resolved and add context `nsit: earlier \`<failed cmd>\` failed and \`<this cmd, scrubbed>\` worked. If that's how this project works, propose a rule (remember skill).`
    - At most once per failure.

- [ ] **Step 1: Write the failing tests:**
  - `test_first_failure_silent_second_nudges`: two failures of `"npm test"` → the first prints nothing; the second's context contains `"keeps failing"`.
  - `test_fixed_after_failure`: failure `"npm test"`, then success `"npm run test:unit"` → context contains ``"earlier `npm test` failed"`` and `"npm run test:unit"`. A second success → no output.
  - `test_unrelated_success_silent`: failure `"npm test"`, then success `"git status"` → no output.
  - Remove `@expectedFailure` from `test_failed_command_secret_never_stored` (Task 7).
- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3: Implement** the failure handling.
- [ ] **Step 4:** Run all the tests. Expected: PASS, with no expected failures left.
- [ ] **Step 5: Commit** with message `feat: learn from failed then fixed commands`.

---

### Task 9: Decision nudge (UserPromptSubmit)

**Files:**
- Modify: `solution/scripts/nsitlib/events.py`
- Test: `solution/tests/test_hooks_prompt.py`

**Interfaces:**
- Produces:
  - `DECISION_WORDS`, compiled case-insensitive with word boundaries. It covers "don't", "dont", "do not", "never", "always", "instead", "stop", "wrong", "we use", "from now on", "until", "because", "remember", "leave … alone" (as `leave\b.{0,40}\balone`) and "not anymore".
  - UserPromptSubmit on a hit adds context, verbatim: `nsit: this message may state a decision, correction or reason. If it does, follow the remember skill.` On no hit, no output.

- [ ] **Step 1: Write the failing tests** `test_nudge_hits` and `test_nudge_misses`:
  - hits:
    - `"don't touch checkout until the redesign is merged"`
    - `"we use pnpm here"`
    - `"Leave the billing page alone for now"`
    - `"that's wrong, the tests run with make test"`
  - misses:
    - `"add a dark mode toggle to settings"`
    - `"what does this function return?"`
- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3: Implement** the nudge.
- [ ] **Step 4:** Run them. Expected: PASS.
- [ ] **Step 5: Commit** with message `feat: nudge on decisions and corrections`.

---

### Task 10: Session start: ended rules and the housekeeping note

**Files:**
- Create: `solution/scripts/nsitlib/checks.py`
- Modify: `solution/scripts/nsitlib/events.py`
- Test: `solution/tests/test_session_start_ended.py`

**Interfaces:**
- Produces:
  - `default_branch(root: Path) -> str | None`: the target of `refs/remotes/origin/HEAD`, else `main`, else `master`, else `None`. Runs `git` via `subprocess` with a 2 s timeout, and returns `None` on any error.
  - `ended(rule: Rule, root: Path, today: date) -> str | None`: the reason the rule ended, or `None`.
    - `date`: today ≥ the date.
    - `merged`: `git merge-base --is-ancestor <branch> <default>` succeeds, or `git for-each-ref` finds no `refs/heads/<b>` and no `refs/remotes/*/<b>`.
    - `exists`: the path exists. `gone`: the path doesn't.
    - `when`: always `None`.
  - `housekeeping(root: Path, today: date) -> str | None`: builds the note.
    - Starts with `nsit housekeeping. Bring these to the person as one proposal early in this session; change nothing without a yes:`
    - Then sections `Ended:`, `Stale:`, `Duplicates:`, `Long:` and `Unreadable:`, each item as `- <rel>: <reason>`. Only non-empty sections appear.
    - Returns `None` when every section is empty.
  - SessionStart:
    - calls `prune_sessions`
    - context = (`housekeeping` + blank line, if any) + `nsit is on: when the person states a decision, correction or reason worth keeping, follow the remember skill. /nsit:rules lists what is kept.`
    - Stale, Duplicates, Long and Unreadable are filled in Tasks 11–12; this task wires Ended and Unreadable.
  - `today` comes from `date.today()`, overridable by env `NSIT_TODAY` (ISO date) for tests.

- [ ] **Step 1: Write the failing tests:**
  - `test_date_ended`: `until: { date: 2026-12-05 }` with `NSIT_TODAY=2026-12-06` → context contains `"Ended:"` and the rule's rel.
  - `test_merged_branch_ended`: create branch `redesign` with a commit, merge it into `main` → ended. Before the merge → not ended.
  - `test_deleted_branch_ended`: create `redesign`, delete it without merging → ended.
  - `test_gone_and_exists`: covers both.
  - `test_unreadable_reported`: a rule with a nested map → `"Unreadable:"` and its rel.
  - `test_empty_project_silent_except_intro` *(Review Focus 1)*: with `make_project({}, git=False)`, every hook event with a plausible payload exits 0. SessionStart's context is exactly the one-line intro, and every other event prints nothing.
- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3: Implement** the ended checks and the note.
- [ ] **Step 4:** Run them. Expected: PASS.
- [ ] **Step 5: Commit** with message `feat: session start housekeeping: ended rules`.

---

### Task 11: Session start: stale rules and lines

**Files:**
- Modify: `solution/scripts/nsitlib/checks.py`
- Test: `solution/tests/test_session_start_stale.py`

**Interfaces:**
- Produces:
  - `stale_rule(rule: Rule, root: Path) -> list[str]`:
    - each `paths` glob that matches no file in `git ls-files`, or in a file walk outside git, skipping `.git` and `node_modules`
    - each `commands` / `breaks_run` entry whose segment is `npm|pnpm|yarn run <name>` or `npm|pnpm|yarn <name>` (for `test`, `start` and `build`), where no `package.json` script matches `<name>` (fnmatch)
    - each `make <target>` with no such target in `Makefile` (`^([A-Za-z0-9_.-]+):`)
    - each segment starting with `./<path>`, `bash <path>` or `python3 <path>` where that file is missing
  - `stale_lines(root: Path) -> list[str]`: for `CLAUDE.md`, `.claude/CLAUDE.md` and every rule body:
    - each backticked token that contains `/` or ends in a file extension
    - and has no spaces, no glob characters and no `://`
    - and exists neither under the root nor relative to the file's folder

    Each item is reported as `<file>:<line no>: \`<token>\` doesn't exist`.

- [ ] **Step 1: Write the failing tests:**
  - `test_paths_match_nothing`: `paths: ["src/old/**"]` with no such files → `"Stale:"` contains `"src/old/**"`.
  - `test_missing_npm_script`: `commands: ["npm run e2e*"]`, with `package.json` scripts `{"test": "x"}` → stale. Adding `"e2e:ci"` → not stale.
  - `test_missing_make_target`: stale when the target is missing.
  - `test_claude_md_backticked_path`: `CLAUDE.md` line 3 says ``Config lives in `src/config/app.ts`.`` with no such file → `"CLAUDE.md:3"`. ``Run `npm test` `` → not reported.
- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3: Implement** the stale checks.
- [ ] **Step 4:** Run them. Expected: PASS.
- [ ] **Step 5: Commit** with message `feat: session start housekeeping: stale rules and lines`.

---

### Task 12: Session start: duplicates and length

**Files:**
- Modify: `solution/scripts/nsitlib/checks.py`
- Test: `solution/tests/test_session_start_clean.py`

**Interfaces:**
- Produces:
  - `duplicates(root: Path, rules: list[Rule]) -> list[str]`:
    - Candidates: every bullet or sentence line of at least 20 characters in `CLAUDE.md` and `.claude/CLAUDE.md`, and each rule's `text`.
    - Normalise them: lowercase, punctuation stripped, whitespace collapsed.
    - A pair is reported when `difflib.SequenceMatcher(None, a, b).ratio() >= 0.85`, as `<file a>:<line> ≈ <file b>:<line>`.
    - At most 10 pairs.
  - `long_claude_md(root: Path) -> str | None`: `"CLAUDE.md has <n> lines (over 200); propose moving scoped parts into rule files"` when n > 200.

- [ ] **Step 1: Write the failing tests:**
  - `test_near_duplicate_reported`:
    - `CLAUDE.md`: `- Use pnpm, not npm, for installing packages.`
    - rule text: `Use pnpm not npm for installing packages`
    - → `"Duplicates:"`
  - `test_different_lines_not_reported`
  - `test_long_claude_md`: 201 lines → `"Long:"`.
- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3: Implement** the duplicate and length checks.
- [ ] **Step 4:** Run them, plus a timing check: SessionStart on a project with 2,000 files and 30 rules finishes in under 1 s (`time` in the test, assert < 1.0).
- [ ] **Step 5: Commit** with message `feat: session start housekeeping: duplicates and length`.

---

### Task 13: `/nsit:rules`, the `remember` skill, and a real-Claude smoke test

**Files:**
- Modify: `solution/scripts/nsit.py` (the `list` verb)
- Create: `solution/commands/rules.md`, `solution/skills/remember/SKILL.md`
- Test: `solution/tests/test_list_cli.py`

**Interfaces:**
- Produces:
  - `nsit.py list` prints a Markdown table: `| Rule | Where | Scope | Ends | Broken | Blocked | Flags |`. There is one row per rule:
    - **Where:** the rel
    - **Scope:** `paths` / `commands` joined, or `everywhere`
    - **Ends:** `until`, rendered as `merged: redesign`, or `—`
    - **Flags:** `ended` and `stale`, from `checks`
  - With no rules it prints `No rules kept yet.`
  - `commands/rules.md`:
    - frontmatter: `description: List the rules nsit keeps for this project` and `allowed-tools: Bash(python3:*)`
    - body: `` !`python3 "${CLAUDE_PLUGIN_ROOT}/scripts/nsit.py" list` ``, then "Show this table as it is, then one line saying where the files live."
  - `skills/remember/SKILL.md`:
    - frontmatter `name: remember`
    - `description`: "Use when the person states a decision, a correction, a reason why something is done a certain way, or a temporary constraint worth keeping for later sessions, or when an nsit hook message points at a failure or a broken rule."
    - body: the spec's six steps, the rule file format and the folder rule, verbatim from the spec sections "Rule file format", "When a learned thing goes into `CLAUDE.md` instead" and "The `remember` skill". It also covers:
      - `said-by` comes from `git config user.name`
      - `merged:` only for a branch that exists now
      - the proposal line format
      - at most one rule proposal per reply
      - never a secret

- [ ] **Step 1: Write the failing test** `test_list_table`: two rules (one with `paths`, one in `learned` with `commands` and `broken: 2`) → two rows; the second row has `| 2 |` and `.claude/learned/`.
- [ ] **Step 2:** Run it. Expected: FAIL.
- [ ] **Step 3: Implement `list`**, then write `rules.md` and `SKILL.md`.
- [ ] **Step 4:** Run all the tests. Expected: PASS.
- [ ] **Step 5: Smoke test with real Claude** (Franko runs it; Claude prepares the scratch project).
  1. Make the project: `git init` a scratch project outside this repo, with a `package.json` (scripts `test`, `test:unit`), a `CLAUDE.md` that mentions a missing `` `src/old.ts` ``, and `src/checkout/page.ts`.
  2. Run `./try-plugin <scratch>`.
  3. Check each of these:
     - (a) The first reply proposes housekeeping for `src/old.ts`.
     - (b) "leave src/checkout alone until the redesign branch is merged" gets a one-line proposal. On "yes", `.claude/rules/…md` appears with the right header.
     - (c) Asking for an edit in `src/checkout/` loads the rule, and the edit counts a break. A second edit leads to a block proposal; on "yes", a third edit is denied with the lift-it message.
     - (d) `/nsit:rules` shows the table.
     - (e) `npm test` failing, then `npm run test:unit` working, gets a rule proposal.
  4. Fix any field name or output shape the docs got wrong, add a regression test for it, and rerun.
- [ ] **Step 6: Commit** with message `feat: rules command and remember skill`.

---

### Task 14: README and hand-in check

**Files:**
- Modify: `README.md` (replace the challenge brief; the brief stays in git history)

- [ ] **Step 1: Write the README:**
  - **What nsit does:** the six jobs, one line each.
  - **Install:** `/plugin marketplace add franko-tujani/never-say-it-twice`, then `/plugin install nsit@never-say-it-twice`, plus the one-step form from the spec. It needs `python3` ≥ 3.9.
  - **What it writes where:** the spec's table, verbatim.
  - **The rule file format:** the example from the spec.
  - **Hooks and what each does.**
  - **No network calls.**
  - **Secrets:** how they're kept out.
  - **How to lift a block.**
  - **Running the tests.**
  - **Link to the design doc.**
  - **Demo video link:** left as a placeholder until Task 15.
- [ ] **Step 2:** Run `./check`. Expected: no FAIL lines. A WARN only for uncommitted `.worklog` entries, which the commit fixes.
- [ ] **Step 3: Commit, push and open the PR** to `main` (`gh pr create --base main`), body without attribution. Franko merges with `gh pr merge <n> --merge` (no squash: the history is kept).

---

### Task 15: Demo (Franko records; Claude prepares)

- [ ] **Step 1:** Franko picks the demo project (his own, no client code). Claude adapts the spec's four-beat demo to it and writes a shot list in `docs/demo.md`: each beat, what to type, and what should appear.
- [ ] **Step 2:** Do a dry run through `./try-plugin`. Any beat that doesn't play becomes a bug fix with a test, on the branch.
- [ ] **Step 3:** Franko records (3 minutes or less), uploads it, and the README link is filled in. Commit, PR, then Franko merges.

---

### Task 16 (extension 1): A command that keeps failing, across sessions

**Files:** `events.py`, `state.py`; test: `solution/tests/test_ext_repeat_failures.py`

**Interfaces:**
- PostToolUseFailure also increments `ProjectState.counts["fail:<fp>"]["n"]`.
- When it reaches 3 across sessions, with no rule whose `commands` match the fingerprint, add context: `nsit: \`<fp>\` has failed in <n> sessions. Find out how the project does it, then propose a rule (remember skill).` This is shown once per session.

- [ ] **Step 1:** Write the failing test: three sessions with the same failing `fp` → the third session's context contains `"has failed in 3 sessions"`. When a rule matches, nothing is added.
- [ ] **Step 2:** Run the test. Expected: FAIL.
- [ ] **Step 3:** Implement it.
- [ ] **Step 4:** Run the test. Expected: PASS.
- [ ] **Step 5:** Commit with message `feat: repeated failures across sessions`.

### Task 17 (extension 2): Retire rules that never matter

**Files:** `events.py`, `checks.py`, `hooks/hooks.json` (add `InstructionsLoaded`); test: `solution/tests/test_ext_unused.py`

**Interfaces:**
- On `InstructionsLoaded` for a `.claude/rules/` file, or a command reminder shown, `ProjectState.counts["hit:<slug>"]` records the last-hit session number.
- SessionStart increments `counts["sessions"]`.
- `housekeeping` adds an `Unused:` section listing rules with no hit in the last 20 sessions that are at least 14 days old (by `said-on`).
- Read the `InstructionsLoaded` payload field for the file path in the hooks docs first, and pin it in the test.

- [ ] **Step 1:** Write the failing test.
- [ ] **Step 2:** Run the test. Expected: FAIL.
- [ ] **Step 3:** Implement it.
- [ ] **Step 4:** Run the test. Expected: PASS.
- [ ] **Step 5:** Commit with message `feat: propose retiring unused rules`.

### Task 18 (extension 3): Back a blocked rule with a real check

**Files:** `skills/remember/SKILL.md` only.

When the person accepts a block, and the project has a linter or test runner that can express the rule (an ESLint `no-restricted-imports`, a pre-commit grep, a test), the skill also proposes adding that check, as a separate one-line proposal. No script change. It's verified by hand in the Task 15 dry run.

- [ ] **Step 1:** Edit the skill.
- [ ] **Step 2:** Do a dry run on the demo project.
- [ ] **Step 3:** Commit with message `feat: back blocked rules with project checks`.

Extensions go to `main` in one PR after Task 15, so the scored branch always holds a working plugin.
