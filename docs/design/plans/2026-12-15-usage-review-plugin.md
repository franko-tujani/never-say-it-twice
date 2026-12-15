# The usage-review plugin: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Publish `wf usage` and its skill as the Python plugin `usage-review` in this repo, make the repo
hold more than one plugin, and have the base install the plugin instead of shipping the Go command.

**Architecture:** A read-only command, `plugins/usage-review/scripts/usage.py`, reads one Claude folder
(transcripts, `settings.json`, `usage/*.jsonl`, `usage/owners.json`) and prints a table or JSON. It is a
port of the Go package `pkgs/wf/internal/usage` in the base, with two changes: every `usage/*.jsonl` file
is read, and the table of rule owners comes from a file. A skill reads the JSON and proposes changes.

**Tech stack:** Python 3.9 standard library, `unittest`. Go and nix only in the base's tasks.

**Spec:** `docs/design/specs/2026-12-15-usage-review-plugin-design.md`. Read it first.

**The Go code is the specification** for everything the spec does not change. It is in
`~/Projects/nixos-config` at commit `51a802e`: `pkgs/wf/internal/usage/{usage,transcript,report}.go`, their
tests and `testdata/`. Each task names the Go functions it ports. Read them; do not re-derive the rules.

## Global constraints

- Python 3.9 standard library only. No network call, no model call. Run the suite with `/usr/bin/python3`
  (3.9.6 on this Mac) before each commit, as well as with `python3`.
- The script only reads. It writes nothing anywhere.
- It prints no word of a prompt, a reply or a command's output: only hook keys, rule names, session ids,
  paths, line numbers, times, counts and a log record's `reason`. A `<bash-input>` line's text is never kept.
- Fixtures and docs hold no client name, no real session id and no real path. Use `s1`, `/Users/u/p/app`.
- The JSON output's field names and order are the Go report's (Task 4 lists them).
- A test runs the real `usage.py` as a command against a throwaway Claude folder. A unit test only for:
  the transcript line reader's odd shapes, `program()`, and nothing else. No test of a README, of the
  skill's wording or of a nix file.
- Commits: `feat: …`, `fix: …`, `docs: …`, `chore: …`, lower case, 72 characters at most. No
  `Co-Authored-By` line and no "Generated with" line, on commits or pull requests.
- Never push to `main` in any repo. One branch and one pull request per repo. Franko merges.
- Pull request text follows the `terse-voice` skill.

## Review focus

Inputs the spec implies and a person will meet, each pinned by a test in the task named:

1. A transcript timestamp Python 3.9 can't parse on its own (`…Z`, nine fraction digits, an offset), or
   none at all: the record still counts. Task 3.
2. `settings.json` or `owners.json` that exists but isn't the expected shape: one line on stderr naming
   the file, exit 1, no traceback. Tasks 4 and 6.
3. Bytes that aren't UTF-8 in a transcript or log line: no crash. The line is read with the bad bytes
   replaced (as the Go reader does), so a record with an odd path in it still counts. Tasks 3 and 5.
4. Output cut short by its reader (`usage.py | head -1`): no traceback. Task 5, the first task whose
   output can be longer than a pipe holds.
5. A record with an empty session: no empty entry in a row's `sessions`. Task 5.

## File map

```
plugins/usage-review/
  .claude-plugin/plugin.json
  README.md                        what it counts, the usage log format, rule owners, limits
  scripts/usage.py                 arguments, the Claude folder, exit codes
  scripts/usagelib/__init__.py     empty
  scripts/usagelib/transcript.py   one transcript file -> records; program(); parse_time()
  scripts/usagelib/usagelog.py     one usage/*.jsonl file -> log records
  scripts/usagelib/collect.py      settings, the walk, counting, owners, skills -> Report
  scripts/usagelib/report.py       Report -> JSON text, Report -> table
  skills/usage-review/SKILL.md
  tests/__init__.py                empty
  tests/support.py                 claude_dir, run_usage, usage_json, row
  tests/fixture/                   a small Claude folder (Task 3 and later)
  tests/test_cli.py  test_counts.py  test_usage_log.py  test_owners.py  test_table.py
  tests/test_transcript_shapes.py  test_program.py          the unit tests
```

Part A (Tasks 1 to 8) is this repo, on the branch `feat/usage-review-plugin`, which already holds the
spec. Part B (Tasks 9 and 10) is the base, after Part A is merged. Part C (Task 11) is `dotfiles`.

---

## Part A: this repo

### Task 1: The repo holds more than one plugin

**Files:**
- Delete: `check`, `try-plugin`
- Move: `README.md` -> `plugins/nsit/README.md`
- Create: `README.md` (the index)
- Modify: `.github/workflows/check.yml`, `CONTRIBUTING.md`, `CLAUDE.md`, `.claude-plugin/marketplace.json`,
  `plugins/nsit/scripts/nsitlib/secrets.py` (a comment)

No test: tooling and docs.

- [ ] **Step 1: CI runs each plugin's suite itself.** In `check.yml` replace `- run: ./check` with a step
  named `tests` that loops over `plugins/*/` and runs `python3 -m unittest discover -s tests` in each,
  failing on the first failure. Keep the matrix, the job name `check` and the job `all checks`.
- [ ] **Step 2: Delete `check` and `try-plugin`.**
- [ ] **Step 3: Move the README.** `git mv README.md plugins/nsit/README.md`. In it: fix relative links
  (`CONTRIBUTING.md`, `docs/design/…`, `CHANGELOG.md`, `LICENSE` are now `../../…`); drop the
  `./try-plugin` sentence under Install; drop `try-plugin` and `check` from the "In this repo" tree; in
  "Secrets", the sentence that names `./check` as the source of the token patterns lists the patterns'
  kinds without naming a script. The comment at `plugins/nsit/scripts/nsitlib/secrets.py:9` that says the
  pattern was copied from `./check` says instead that it follows the usual token shapes.
- [ ] **Step 4: Write the root `README.md`** as an index: one paragraph on what the repo is (Claude Code
  plugins, Python standard library, no network or model calls); how to add the marketplace
  (`/plugin marketplace add franko-tujani/never-say-it-twice`); one section for `nsit` with its one-line
  description, its install line and a link to `plugins/nsit/README.md`; Contributing; Licence. The
  `usage-review` section comes in Task 8.
- [ ] **Step 5: `CONTRIBUTING.md` and `CLAUDE.md`.** Both say what holds for every plugin (standard
  library only, no network, no model calls, tests run the real script, failing test first) and what is
  nsit's alone (hooks fail open, no text in session files, the yes gate, no rule without a yes). Replace
  `./check` with: the test command per plugin, and `claude plugin validate plugins/<name>` by hand before
  a pull request. Replace `./try-plugin` with this command and its notes, taken from the deleted script's
  comments (what is loaded, what is left out, why a full path, why outside the home folder and not this
  repo):

  ```bash
  cd /path/to/a/throwaway/project
  CLAUDE_CODE_DISABLE_AUTO_MEMORY=1 ENABLE_CLAUDEAI_MCP_SERVERS=false \
    claude --setting-sources project,local --plugin-dir /full/path/to/never-say-it-twice/plugins/<name>
  ```

  CI's line reads: "CI runs every plugin's tests on every pull request, on Linux and macOS, with Python
  3.9 and 3.13."
- [ ] **Step 6: `marketplace.json`.** `metadata.description` becomes "Claude Code plugins by Franko
  Tujani: small, standard-library Python, no network calls." The `nsit` entry is unchanged.
- [ ] **Step 7: Verify.**
  Run: `cd plugins/nsit && python3 -m unittest discover -s tests` -> `OK`.
  Run: `claude plugin validate plugins/nsit` -> no errors.
  Run: `grep -rn 'try-plugin\|\./check' . --exclude-dir=.git --exclude-dir=design` -> no output.
- [ ] **Step 8: Commit.** `chore: make room for more than one plugin`

### Task 2: The command's shell

**Files:**
- Create: `plugins/usage-review/.claude-plugin/plugin.json`, `scripts/usage.py`,
  `scripts/usagelib/{__init__,collect,report}.py`, `tests/{__init__,support,test_cli}.py`

**Interfaces (produced):**
- `usage.py`: `main(argv: List[str]) -> int`. Usage line, exact:
  `usage: usage.py [--since <n>d|YYYY-MM-DD] [--sessions] [--json] [--claude-dir <path>]`
- `collect.py`: `class ReadError(Exception)`; `@dataclass Report` with `since: datetime` (aware, local),
  `hooks: List[dict]`, `skills: List[dict]`, `events: List[dict]`, `unread: dict` (`records`, `files`),
  `paths: Dict[str, str]` (session -> transcript, not printed in JSON);
  `collect(claude_dir: Path, since: datetime) -> Report`. In this task it returns an empty report.
- `report.py`: `to_json(report: Report) -> str`, `to_text(report: Report, all_sessions: bool) -> str`.
- `tests/support.py`: constants `FIXTURE` (`tests/fixture`), `USAGE_PY` (`scripts/usage.py`) and `EDIT`
  (`"PreToolUse:Edit|Write|MultiEdit|NotebookEdit wf hook pre-edit"`); `claude_dir(case, *parts: str) -> Path` (a temp folder; each named part of
  `tests/fixture/` copied in, every copied file's mtime set to now; no part means an empty folder);
  `run_usage(args: List[str], claude: Optional[Path], env: Optional[Dict[str, str]] = None) ->
  Tuple[int, str, str]` (runs `sys.executable scripts/usage.py`, adds `--claude-dir` when `claude` is
  given, removes `CLAUDE_CONFIG_DIR` from the environment unless `env` sets it);
  `usage_json(case, claude: Path, *args: str) -> dict` (asserts exit 0); `row(case, report: dict, key: str)
  -> dict` (fails when there is no such row).

- [ ] **Step 1: Write the failing tests** in `tests/test_cli.py`:

```python
SINCE = ["--since", "2026-11-30"]
USAGE = "usage: usage.py [--since <n>d|YYYY-MM-DD] [--sessions] [--json] [--claude-dir <path>]"

def test_empty_folder_gives_an_empty_report(self):
    r = usage_json(self, claude_dir(self), *SINCE)
    self.assertEqual(list(r), ["since", "hooks", "skills", "events", "unread"])
    self.assertEqual((r["hooks"], r["skills"], r["events"]), ([], [], []))
    self.assertEqual(r["unread"], {"records": 0, "files": 0})
    self.assertTrue(r["since"].startswith("2026-11-30T00:00:00"))

def test_a_folder_that_does_not_exist_is_empty_too(self):
    code, out, err = run_usage(SINCE + ["--json"], claude_dir(self) / "gone")
    self.assertEqual((code, json.loads(out)["hooks"], err), (0, [], ""))

def test_text_for_an_empty_folder(self):
    code, out, _ = run_usage(SINCE, claude_dir(self))
    self.assertEqual(code, 0)
    self.assertEqual(out.splitlines(), [
        "Usage since 2026-11-30", "",
        "hook  runs  blocks  block %  errors  cancelled  overrides  median ms  slowest ms  sessions", "",
        "skill  by Claude  by user  sessions", "",
        "unread: 0 records in 0 files"])

def test_wrong_calls_exit_64_with_the_usage_line(self):
    for args in (["--since", "30"], ["--since", "d"], ["--since", "-1d"], ["--since", "2026-13-01"],
                 ["--x"], ["extra"]):
        code, out, err = run_usage(args, claude_dir(self))
        self.assertEqual((code, out), (64, ""), args)
        self.assertIn(USAGE, err, args)

def test_the_folder_comes_from_the_environment_then_from_home(self):
    home = claude_dir(self); (home / ".claude").mkdir()
    for env in ({"CLAUDE_CONFIG_DIR": str(home / ".claude")}, {"HOME": str(home)}):
        code, out, _ = run_usage(SINCE + ["--json"], None, env=env)
        self.assertEqual((code, json.loads(out)["hooks"]), (0, []), env)
```

- [ ] **Step 2: Run** `cd plugins/usage-review && python3 -m unittest tests.test_cli -v` -> all fail
  (no `usage.py`).
- [ ] **Step 3: Implement.** `--since` (port of `ParseSince`): default `30d`; `<n>d` is n days before now;
  a date is that day's start in local time; anything else is a wrong call. Exit codes 0, 1 (`ReadError`
  or `OSError`: one line `usage.py: <message>` on stderr), 64. The folder: `--claude-dir`, else
  `$CLAUDE_CONFIG_DIR`, else `~/.claude`. JSON: `since` as RFC 3339 with the local offset, indent 2.
  The text's last line: `unread: N record(s) in N file(s)`, plural as in `plural` in `report.go`.
  `plugin.json`: name `usage-review`, version `0.1.0`, description "Counts how often your Claude Code
  hooks and skills ran, blocked, failed and were overridden, and proposes what to change.", author,
  licence `MIT-0`, repository and homepage as nsit's, keywords `hooks`, `skills`, `usage`, `transcripts`.
- [ ] **Step 4: Run** the suite -> `OK`. Run `claude plugin validate plugins/usage-review` -> no errors.
- [ ] **Step 5: Commit.** `feat: usage-review plugin, the command's shell`

### Task 3: Reading a transcript

**Files:**
- Create: `scripts/usagelib/transcript.py`, `tests/test_transcript_shapes.py`, `tests/test_program.py`,
  `tests/fixture/projects/-p-one/s1.jsonl`, `tests/fixture/projects/-p-one/s1/subagents/agent-a.jsonl`

Ports `transcript.go` whole.

**Interfaces (produced):**
- Kind constants, strings: `TOOL_CALL`, `HOOK_RAN`, `HOOK_ERROR`, `HOOK_CANCELLED`, `REFUSAL`,
  `STOP_BLOCK`, `STOP_SUMMARY`, `SKILL_BY_CLAUDE`, `COMMAND_BY_USER`, `SKILL_LISTING`, `PROMPT`. There is
  no kind for `<bash-input>`: such a line gives no record.
- `@dataclass Record`: `kind: str`, `session: str`, `path: str`, `line: int` (from 1), `time:
  Optional[datetime]` (aware), `event: str`, `tool: str`, `command: str`, `rule: str`, `name: str`,
  `names: List[str]`, `duration_ms: Optional[int]`.
- `read_transcript(path: Path, since: datetime) -> Tuple[List[Record], int]`: the records at or after
  `since` and the count of unread lines; `OSError` when the file can't be opened. A record with no
  readable timestamp is kept, with `time` `None`.
- `parse_time(text: str) -> Optional[datetime]`: RFC 3339 with `Z` or an offset and any number of
  fraction digits; `None` for anything else.
- `program(command: str) -> str`: port of `Program`.

- [ ] **Step 1: Add the fixture.** Copy the two files from the base's
  `pkgs/wf/internal/usage/testdata/projects/-p-one/` unchanged (22 lines and 1 line). Line 19, the
  `<bash-input>` line, stays: it must now count as nothing.
- [ ] **Step 2: Write the failing unit tests.** Unit, because the command's counts can't show which of
  these shapes was misread. `test_program.py`: the seven pairs of `TestProgram` in `transcript_test.go`,
  as a table. `test_transcript_shapes.py`, each a port of the Go test named, with the same lines and the
  same expected counts:

  | Test | From | Asserts |
  |---|---|---|
  | `test_a_two_megabyte_line` | `TestReadTranscriptLongLine` | 0 unread, 1 `TOOL_CALL` |
  | `test_shapes_that_count_as_unread` | `TestReadTranscriptUnreadableShapes` | 3 unread, the one `TOOL_CALL` |
  | `test_what_a_hook_printed_is_no_run` | `TestReadTranscriptHookOutput` | 0 unread, no records |
  | `test_a_refusal_is_read_from_its_text` | `TestReadTranscriptRefusalWithoutSource` | 1 unread, 2 `REFUSAL` (lines 1 and 2, with tool, rule, command), 1 `PROMPT` |
  | `test_what_counts_as_a_prompt` | `TestReadTranscriptPrompts` | only `PROMPT` records, lines `[1, 12]` |

  And two new ones:

```python
def test_timestamps_python_39_cannot_parse_alone(self):   # review focus 1
    stamps = ['"2026-12-01T10:00:00Z"', '"2026-12-01T10:00:00.123456789Z"',
              '"2026-12-01T11:00:00.5+01:00"', '"not a time"', None]
    path = self.write([tool_use_line(ts) for ts in stamps])      # None: no timestamp key
    recs, bad = read_transcript(path, datetime(2026, 11, 30, tzinfo=timezone.utc))
    self.assertEqual((len(recs), bad), (5, 0))
    self.assertEqual(recs[0].time, recs[2].time.replace(microsecond=0))
    self.assertIsNotNone(recs[1].time)
    self.assertEqual([r.time for r in recs[3:]], [None, None])

def test_bytes_that_are_not_utf8_do_not_stop_the_read(self):   # review focus 3
    path = self.write([b'{"type":"user","message":{"content":"caf\xe9 \xff"}}', tool_use_line(None)])
    recs, bad = read_transcript(path, datetime(2026, 11, 30, tzinfo=timezone.utc))
    self.assertEqual(([r.kind for r in recs], bad), ([PROMPT, TOOL_CALL], 0))
```

  Helpers in the test file: `self.write(lines)` writes the lines (`str` or `bytes`) to `s.jsonl` in a temp
  folder and returns its path; `tool_use_line(ts)` is the fixture's line 2 (an assistant `Bash`
  `tool_use`) with `ts` put in as the raw JSON value of `timestamp`, or with no `timestamp` key for `None`.

- [ ] **Step 3: Run** `python3 -m unittest tests.test_program tests.test_transcript_shapes -v` -> fail.
- [ ] **Step 4: Implement `transcript.py`.** Read the file as bytes, line by line; decode each line as
  UTF-8 with bad bytes replaced, and parse it as JSON; a line that is not JSON is unread. The refusal pattern, the command
  pattern, the rule pattern, the four not-a-prompt prefixes and the `hook_` attachment types are the Go
  ones, unchanged.
- [ ] **Step 5: Run** the suite -> `OK`.
- [ ] **Step 6: Commit.** `feat: usage-review reads a transcript`

### Task 4: Counting hooks and skills

**Files:**
- Modify: `scripts/usagelib/collect.py`, `scripts/usagelib/report.py`
- Create: `tests/test_counts.py`, `tests/fixture/settings.json`

Ports `usage.go`: `readSettings`, `readTranscripts`, `countTranscripts`, `owner`, `find`, `blocked`
(without `ruleOwners`: Task 6), `skills`, `matches`, the sorting and the median in `Collect`. Not ported:
`namesSkipFile`, `skipHook`, the `BashInput` case.

**Interfaces:** consumes `read_transcript`, `program`, the kinds (Task 3). Produces the rows `collect`
returns and `to_json` prints, with these keys in this order:
- hook row: `key`, `runs`, `blocks`, `errors`, `cancelled`, `overrides`, `rules` (left out when empty),
  `medianMs`, `slowestMs` (left out when there is no duration), `sessions` (always a list).
- skill row: `name`, `byClaude`, `byUser`, `sessions`.
- event: `kind` (`block`, `override`, `error`, `cancelled`), `hook`, `rule`, `session` (each left out when
  empty), `path`, `line`, `time` (RFC 3339 in UTC with `Z`; `0001-01-01T00:00:00Z` for a record with no
  time, which also sorts first), `reason` (left out when empty).

- [ ] **Step 1: Add `tests/fixture/settings.json`**, the base's `testdata/settings.json` unchanged.
- [ ] **Step 2: Write the failing tests** in `test_counts.py`. `self.r` is
  `usage_json(self, claude_dir(self, "settings.json", "projects"), "--since", "2026-11-30")`.

```python
def test_rows_from_settings_and_transcripts(self):
    want = {  # key: (runs, blocks, errors, cancelled, overrides, rules, medianMs, slowestMs, sessions)
        "PreToolUse:Bash wf hook pre-bash": (3, 1, 0, 0, 0, {"task-gate": 1}, None, None, ["s1"]),
        "PreToolUse:Bash check-gh-names": (3, 0, 0, 0, 0, None, None, None, []),
        EDIT: (1, 0, 0, 0, 0, None, None, None, []),
        "PreToolUse:Read( lint": (0, 0, 0, 0, 0, None, None, None, []),
        "PreToolUse python3 pretooluse.py": (2, 0, 0, 0, 0, None, 40, 50, []),
        "SessionStart:startup|resume|clear wf hook session-start": (1, 0, 1, 0, 0, None, 16, 16, []),
        "UserPromptSubmit sonar hook claude-prompt-submit": (1, 0, 0, 1, 0, None, 60000, 60000, []),
        "Stop wf hook stop": (2, 1, 0, 0, 0, {"task-flow": 1}, 40, 41, ["s1"]),
        "PreToolUse:Bash unattributed": (0, 1, 0, 0, 0, {"terse-voice": 1}, None, None, ["s1"]),
        "PreToolUse:Edit unattributed": (0, 1, 0, 0, 0, {"task-flow": 1}, None, None, ["s1"]),
    }
    got = {h["key"]: (h["runs"], h["blocks"], h["errors"], h["cancelled"], h["overrides"], h.get("rules"),
                      h.get("medianMs"), h.get("slowestMs"), h["sessions"]) for h in self.r["hooks"]}
    self.assertEqual(got, want)

def test_rows_are_sorted_by_blocks_then_runs_then_key(self):
    keys = [(-h["blocks"], -h["runs"], h["key"]) for h in self.r["hooks"]]
    self.assertEqual(keys, sorted(keys))

def test_skills_unread_and_events(self):
    self.assertEqual(self.r["skills"], [
        {"name": "standup", "byClaude": 0, "byUser": 1, "sessions": ["s1"]},
        {"name": "terse-voice", "byClaude": 1, "byUser": 0, "sessions": ["s1"]}])
    self.assertEqual(self.r["unread"], {"records": 2, "files": 1})
    ev = self.r["events"]
    self.assertEqual([e["kind"] for e in ev].count("block"), 4)
    self.assertEqual([(e["kind"], e["line"]) for e in ev if e["kind"] in ("error", "cancelled")],
                     [("error", 11), ("cancelled", 12)])
    self.assertEqual([e["time"] for e in ev], sorted(e["time"] for e in ev))
    self.assertTrue(all(e["path"].endswith("s1.jsonl") and e["session"] == "s1" for e in ev))

def test_a_typed_shell_command_is_neither_prompt_nor_override(self):
    self.assertEqual(sum(h["overrides"] for h in self.r["hooks"]), 0)
    self.assertNotIn("terse-skip", json.dumps(self.r))
```

  Four more, each a port of the Go test named, run through the command, with the Go test's lines and
  expected numbers: `test_a_stop_hook_counts_once` (`TestCollectStopHookOnce`: row `Stop python3 stop.py`,
  2 runs, 1 error, median 63, slowest 70), `test_plugin_hooks_get_their_own_rows`
  (`TestCollectPluginHooks`: 3 rows; `PostToolUse python3 posttooluse.py` 2 runs, slowest 7;
  `PostToolUse (no command)` 1 run, 1 cancelled; the settings row 0 cancelled),
  `test_files_older_than_the_window_are_not_opened` (`TestCollectSkipsOldFiles`: set every transcript's
  mtime to 2026-11-29; no skills, unread 0/0, the pre-bash row 0 runs),
  `test_a_transcript_that_cannot_be_opened_is_unread` (`TestCollectUnopenableTranscripts`: unread 3
  records in 2 files, the pre-bash row still 3 runs; skip as root),
  `test_a_command_counts_as_a_skill_only_when_listed` (`TestSkillsWithoutListing`, as three transcripts
  for sessions a, b and c: one row, `standup`, by user 2, sessions `["a", "b"]`).

  And review focus 2:

```python
def test_a_settings_file_of_the_wrong_shape_is_one_line(self):
    for text in ("[]", '{"hooks": {"PreToolUse": "x"}}', "{not json"):
        d = claude_dir(self); (d / "settings.json").write_text(text)
        code, out, err = run_usage(["--json"], d)
        self.assertEqual((code, out), (1, ""), text)
        self.assertEqual(len(err.splitlines()), 1, err)
        self.assertIn("settings.json", err)
```

- [ ] **Step 3: Run** `python3 -m unittest tests.test_counts -v` -> fail.
- [ ] **Step 4: Implement.** Walk `projects/` without following links; a `.jsonl` whose mtime is before
  `since` is not opened; one that vanished is skipped; one that can't be opened is one unread record.
  A hook matcher is tried as a whole-string regular expression and, when it doesn't compile, as literal
  text. The median of an even count is the two middle values' mean, rounded down. A block with no command
  goes to its only candidate, else to `<event>:<tool> unattributed` (Task 6 adds owners in between).
- [ ] **Step 5: Run** the suite -> `OK`.
- [ ] **Step 6: Commit.** `feat: usage-review counts hooks and skills`

### Task 5: The usage log

**Files:**
- Create: `scripts/usagelib/usagelog.py`, `tests/test_usage_log.py`,
  `tests/fixture/usage/git-hooks.jsonl`, `tests/fixture/usage/terse-voice.jsonl`
- Modify: `scripts/usagelib/collect.py`

Ports `readGitLog`, `validChecks`, `countGit`, for every `usage/*.jsonl` (not subfolders), in name order.

**Interfaces (produced):** `@dataclass LogRecord`: `time: datetime`, `hook: str`, `checks: Dict[str, str]`,
`reason: str`, `session: str`, `duration_ms: Optional[int]`, `line: int`;
`read_log(path: Path, since: datetime) -> Tuple[List[LogRecord], int]` (records at or after `since`,
unread count; `OSError` when it can't be opened, which `collect` counts as one unread record).

- [ ] **Step 1: Add the fixtures.** `git-hooks.jsonl`: the base's `testdata/usage/git-hooks.jsonl`
  unchanged (4 lines). `terse-voice.jsonl`, one line:
  `{"time":"2026-12-01T10:00:19Z","hook":"pre-bash","checks":{"terse-voice":"off"},"session":"s1"}`
- [ ] **Step 2: Write the failing tests.** `self.r` is the report for
  `claude_dir(self, "usage")`, `--since 2026-11-30`.

```python
def test_each_check_is_a_row(self):
    got = {h["key"]: (h["runs"], h["blocks"], h["overrides"], h.get("medianMs"), h.get("slowestMs"),
                      h["sessions"]) for h in self.r["hooks"]}
    self.assertEqual(got, {
        "pre-push limits": (2, 1, 1, 100, 120, ["s1"]),
        "pre-push wf": (2, 0, 0, 100, 120, []),
        "commit-msg wf": (1, 0, 0, 40, 40, []),
        "pre-bash terse-voice": (1, 0, 1, None, None, ["s1"])})

def test_events_point_at_the_log_line(self):
    ev = {(e["hook"], e["kind"]): e for e in self.r["events"]}
    block, off = ev["pre-push limits", "block"], ev["pre-push limits", "override"]
    self.assertTrue(block["path"].endswith("usage/git-hooks.jsonl"))
    self.assertEqual((block["line"], off["line"], off["reason"]), (1, 2, "release hotfix"))
    self.assertTrue(ev["pre-bash terse-voice", "override"]["path"].endswith("usage/terse-voice.jsonl"))
    self.assertEqual(len(self.r["events"]), 3)        # line 4 is before the window

def test_lines_that_are_not_records_are_unread(self):
    d = claude_dir(self); (d / "usage").mkdir()
    (d / "usage" / "a.jsonl").write_bytes(b"\n".join([
        b"{not json", b"\xff\xfe",
        b'{"time":"2026-12-02T09:00:00Z","hook":"pre-push","session":"s","durationMs":10}',
        b'{"time":"2026-12-02T09:01:00Z","hook":"pre-push","checks":{"limits":"maybe"}}',
        b'{"time":"2026-12-02T09:01:30Z","hook":"pre-push","checks":{}}',
        b'{"time":"yesterday","hook":"pre-push","checks":{"limits":"pass"}}',
        b'{"time":"2026-12-02T09:01:40Z","hook":"","checks":{"limits":"pass"}}',
        b'{"time":"2026-12-02T09:02:00Z","hook":"pre-push","checks":{"limits":"pass"},"session":"s"}',
        b'{"time":"2026-12-02T09:03:00Z","hook":"pre-push","checks":{"limits":"pass"},"durationMs":100}',
        b'{"time":"2026-12-02T09:04:00Z","hook":"pre-push","repo":"/tmp/\xff","checks":{"limits":"pass"}}',
        b""]))
    (d / "usage" / "notes.txt").write_text("not a log")
    (d / "usage" / "old").mkdir(); (d / "usage" / "old" / "b.jsonl").write_text("{not json\n")
    r = usage_json(self, d, "--since", "2026-11-30")
    self.assertEqual(r["unread"], {"records": 7, "files": 1})
    h = row(self, r, "pre-push limits")
    self.assertEqual((len(r["hooks"]), h["runs"], h["medianMs"], h["slowestMs"]), (1, 3, 100, 100))

def test_a_refusal_outside_a_session_lists_no_session(self):   # review focus 5
    d = claude_dir(self); (d / "usage").mkdir()
    (d / "usage" / "a.jsonl").write_text(
        '{"time":"2026-12-02T09:00:00Z","hook":"pre-push","checks":{"limits":"refused"},"session":""}\n')
    r = usage_json(self, d, "--since", "2026-11-30")
    self.assertEqual(row(self, r, "pre-push limits")["sessions"], [])
    self.assertNotIn("session", r["events"][0])

def test_a_reader_that_stops_early_gets_no_traceback(self):   # review focus 4
    d = claude_dir(self); (d / "usage").mkdir()
    (d / "usage" / "a.jsonl").write_text("".join(
        '{"time":"2026-12-02T09:00:00Z","hook":"hook-%04d","checks":{"c":"pass"}}\n' % i for i in range(3000)))
    proc = subprocess.run(f'"{sys.executable}" "{USAGE_PY}" --claude-dir "{d}" --since 2026-11-30 | head -1',
                          shell=True, capture_output=True, text=True)
    self.assertEqual((proc.stdout, proc.stderr), ("Usage since 2026-11-30\n", ""))
```

- [ ] **Step 3: Run** `python3 -m unittest tests.test_usage_log -v` -> fail.
- [ ] **Step 4: Implement.** Row key `<hook> <check>`. Every record is a run of each of its checks;
  `refused` is a block and a `block` event; `off` is an override and an `override` event with the
  record's `reason`; a record's `durationMs` counts for each of its checks. Lines are decoded as in
  Task 3. Unread: not JSON, not an object, no readable `time`, an empty or missing `hook`, no checks, or
  an outcome other than `pass`, `refused`, `off`. `usage.py` ends quietly, with no output on stderr, when
  its reader closes the pipe.
- [ ] **Step 5: Run** the suite -> `OK`.
- [ ] **Step 6: Commit.** `feat: usage-review reads the usage log`

### Task 6: Rule owners

**Files:**
- Modify: `scripts/usagelib/collect.py`
- Create: `tests/test_owners.py`, `tests/fixture/usage/owners.json`

Replaces `ruleOwners` in `blocked`.

- [ ] **Step 1: Add `tests/fixture/usage/owners.json`:**
  `{"task-gate": "wf ", "task-flow": "wf ", "terse-voice": "wf "}`
- [ ] **Step 2: Write the failing tests.**

```python
def test_owners_send_a_block_to_its_hook(self):
    r = usage_json(self, claude_dir(self, "settings.json", "projects", "usage"), "--since", "2026-11-30")
    bash, edit = row(self, r, "PreToolUse:Bash wf hook pre-bash"), row(self, r, EDIT)
    self.assertEqual((bash["blocks"], bash["rules"]), (2, {"task-gate": 1, "terse-voice": 1}))
    self.assertEqual((edit["blocks"], edit["rules"]), (1, {"task-flow": 1}))
    self.assertFalse([h["key"] for h in r["hooks"] if h["key"].endswith("unattributed")])

def nsit_and_other(self, owners=None) -> dict:
    """Two plugin hooks on PreToolUse, then a refusal that names the rule `nsit` and no command."""
    d = claude_dir(self)
    write_transcript(d, "s", [
        hook_success("PreToolUse:Edit", 'python3 "${CLAUDE_PLUGIN_ROOT}/scripts/nsit.py" PreToolUse'),
        hook_success("PreToolUse:Edit", 'python3 "${CLAUDE_PLUGIN_ROOT}/scripts/other.py"'),
        refusal("PreToolUse:Edit hook error: nsit: this path is frozen")])
    if owners is not None:
        (d / "usage").mkdir(); (d / "usage" / "owners.json").write_text(owners)
    return d

def test_a_rule_finds_the_hook_named_after_it(self):
    r = usage_json(self, self.nsit_and_other(), "--since", "2026-11-30")
    self.assertEqual(row(self, r, "PreToolUse python3 nsit.py PreToolUse")["blocks"], 1)

def test_an_owners_entry_replaces_the_name(self):
    r = usage_json(self, self.nsit_and_other('{"nsit": "other.py"}'), "--since", "2026-11-30")
    self.assertEqual(row(self, r, "PreToolUse python3 other.py")["blocks"], 1)

def test_an_owners_file_of_the_wrong_shape_is_one_line(self):   # review focus 2
    for text in ("[]", '{"nsit": 3}', "{not json"):
        code, out, err = run_usage(["--json"], self.nsit_and_other(text))
        self.assertEqual((code, out, len(err.splitlines())), (1, "", 1), text)
        self.assertIn("owners.json", err)
```

  `write_transcript(claude, session, lines)` (writes `projects/-p/<session>.jsonl`, giving line n the
  session and the timestamp `2026-12-01T10:00:0<n>Z`), `hook_success(hook_name, command)` and
  `refusal(text)` go in `tests/support.py`: the last two build the shapes of the fixture's lines 9 and 7.
- [ ] **Step 3: Run** `python3 -m unittest tests.test_owners -v` -> fail.
- [ ] **Step 4: Implement** in the port of `blocked`, for a block with a rule and no command: the text to
  look for is `owners[rule]` when the file has the rule, else the rule itself; the candidates whose
  program contains it are the owned ones; exactly one owned hook gets the block; else the only candidate;
  else `unattributed`. `owners.json` is read once, at the start of every run, and must be a JSON object of string to string,
  else `ReadError`.
- [ ] **Step 5: Run** the suite -> `OK`. Check that `test_counts.py` still passes unchanged: it runs
  without `usage/`.
- [ ] **Step 6: Commit.** `feat: usage-review finds a block's hook by its rule`

### Task 7: The table

**Files:**
- Modify: `scripts/usagelib/report.py`
- Create: `tests/test_table.py`, `tests/fixture/report.txt`

Ports `report.go`'s `Text`, `cut`, `msCell`, `sessionsCell`, `sessionLines`.

- [ ] **Step 1: Add `tests/fixture/report.txt`:** the base's `testdata/report.txt` with two changes. On
  the first row (`PreToolUse:Bash wf hook pre-bash`) the overrides cell is `0`. After the row
  `commit-msg wf` comes a row `pre-bash terse-voice`: runs `1`, blocks `0`, block % `0.0`, errors `0`,
  cancelled `0`, overrides `1`, no durations, sessions `s1`, its cells under the same columns as every
  other row.
- [ ] **Step 2: Write the failing tests.** The folder is the whole fixture.

```python
def test_the_table_for_the_fixture(self):
    code, out, _ = run_usage(["--since", "2026-11-30"], claude_dir(self, "settings.json", "projects", "usage"))
    self.assertEqual((code, out), (0, (FIXTURE / "report.txt").read_text()))

def test_sessions_lists_each_session_with_its_transcript(self):
    d = claude_dir(self, "settings.json", "projects", "usage")
    _, out, _ = run_usage(["--since", "2026-11-30", "--sessions"], d)
    self.assertIn("s1  " + str(d / "projects" / "-p-one" / "s1.jsonl"), out)

def test_a_long_key_is_cut_in_the_table_only(self):
    key = "SessionStart command -v python3 || { echo " + "x" * 40 + "; }; python3 nsit.py SessionStart"
    d = claude_dir(self)
    (d / "settings.json").write_text(json.dumps({"hooks": {"SessionStart": [{"hooks": [
        {"command": key[len("SessionStart "):]}]}]}}))
    _, out, _ = run_usage(["--since", "2026-11-30"], d)
    self.assertIn(key[:59] + "…  ", out)
    self.assertNotIn(key, out)
    self.assertEqual(usage_json(self, d, "--since", "2026-11-30")["hooks"][0]["key"], key)
```

- [ ] **Step 3: Run** `python3 -m unittest tests.test_table -v` -> fail.
- [ ] **Step 4: Implement.** Each table is aligned on its own: a column is as wide as its widest cell
  plus two spaces, the last column is not padded, and trailing spaces are trimmed from every line. A
  rule's line has `  <rule>:` in the hook column and its count in the blocks column. Block % has one
  decimal and is empty when runs is 0. The sessions cell shows the first 8 characters of up to five
  sessions, then `+N`; with `--sessions` it is empty and each session follows on its own line under the
  sessions column, as `<session>  <transcript>`. A session's transcript is its own `<session>.jsonl`
  when one was read, else any file that held its records.
- [ ] **Step 5: Run** the suite with `python3` and `/usr/bin/python3` -> `OK` both.
- [ ] **Step 6: Commit.** `feat: usage-review prints its table`

### Task 8: The skill, the docs, the pull request

**Files:**
- Create: `plugins/usage-review/skills/usage-review/SKILL.md`, `plugins/usage-review/README.md`
- Modify: `README.md`, `.claude-plugin/marketplace.json`, `CHANGELOG.md`

No test: docs.

- [ ] **Step 1: The skill.** Copy `~/Projects/nixos-config/home/global/claude-code/skills/usage-review/SKILL.md`
  and make the spec's four changes ("The skill"). Step 1's command is
  `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/usage.py" --json --since 30d`. Step 3's git-log paragraph
  becomes: an event whose `path` is under `usage/` is a usage-log record, not a transcript; read that one
  line (small JSON: time, hook, checks, reason, session); when its `session` is set, find that session's
  transcript and look around the record's time.
- [ ] **Step 2: `plugins/usage-review/README.md`:** what it is; install; the command and its flags; what
  a run, a block, an error, a cancellation and an override are (from the base's `pkgs/wf/README.md`,
  "Usage", minus the skip file); the usage log's format (the spec's table, with a three-line shell example
  of a git hook appending a record); rule owners (start a refusal with `<rule>: `; name the rule after
  the hook or list it in `usage/owners.json`); limits (only the user's `settings.json` is read, not a
  project's; a plugin hook's key is its whole command); "it only reads, makes no network calls".
- [ ] **Step 3: Root `README.md`** gets the `usage-review` section; `marketplace.json` gets the entry
  (`source` `./plugins/usage-review`, the description from `plugin.json`); `CHANGELOG.md` gets
  `## usage-review 0.1.0, <date>` with three lines (the command, the usage log, the skill) and a line
  under nsit's next entry that `check` and `try-plugin` are gone.
- [ ] **Step 4: Validate.** `claude plugin validate plugins/usage-review` -> no errors.
- [ ] **Step 5: Compare with the Go command on real data.** Read-only; nothing is written to `~/.claude`.

  ```bash
  t=$(mktemp -d) && mkdir "$t/usage" && ln -s ~/.claude/projects ~/.claude/settings.json "$t/" \
    && ln -s ~/.claude/usage/git-hooks.jsonl "$t/usage/" \
    && echo '{"task-gate": "wf ", "task-flow": "wf ", "terse-voice": "wf "}' > "$t/usage/owners.json"
  python3 plugins/usage-review/scripts/usage.py --claude-dir "$t" --since 7d --json > "$t/py.json"
  wf usage --since 7d --json > "$t/go.json"
  ```

  Compare `hooks` and `skills` of the two (`jq -S '.hooks'`). Expected differences only: paths start with
  `$t`; skip-file overrides on the `wf hook pre-bash` row are gone; a block with the rule `nsit` may move
  from an `unattributed` row to nsit's own; counts may differ by the seconds between the two runs. Any other difference is a bug: fix it with a test first. Put the comparison's
  result in the pull request.
- [ ] **Step 6: Try the skill in a real session**, from a throwaway project outside the home folder, with
  the command from `CONTRIBUTING.md`: ask "which of my hooks should I change?" and check that Claude runs
  `usage.py` through `${CLAUDE_PLUGIN_ROOT}` and reads records by `path:line`.
- [ ] **Step 7: Commit** (`feat: usage-review skill and docs`), push the branch, open the pull request.
  Stop here until Franko merges it.

---

## Part B: the base (`~/Projects/nixos-config`), after Part A is merged

Branch `feat/usage-review-plugin`. Read the base's `CLAUDE.md` first: no client names, alejandra, its
commit style. Go runs through the dev shell: `nix develop .#wf -c bash -c 'cd pkgs/wf && go test ./...'`.

### Task 9: `wf` writes the skip record and loses `usage`

**Files:**
- Modify: `pkgs/wf/internal/voice/skip.go`, `pkgs/wf/internal/hook/voice.go`,
  `pkgs/wf/internal/cli/ticket.go`, `pkgs/wf/cmd/wf/main.go`, `pkgs/wf/cmd/wf/main_test.go`,
  `pkgs/wf/README.md`, `pkgs/wf/internal/hook/voice_test.go`, `pkgs/wf/internal/cli/cli_test.go`
- Delete: `pkgs/wf/internal/usage/`

**Interfaces (produced):** in `skip.go`,
`func LogSkip(transcripts, hook, session string, now time.Time) error`: appends one line
`{"time": <RFC 3339, UTC>, "hook": <hook>, "checks": {"terse-voice": "off"}, "session": <session>}` to
`<folder of transcripts>/usage/terse-voice.jsonl`, making the folder; an empty `transcripts` writes
nothing and returns nil.

- [ ] **Step 1: Extend the two tests that already cover a skipped post** (covered by integration, no new
  unit test): `TestSkipFileIsOneUse` in `internal/hook/voice_test.go`, and the ticket test around
  `cli_test.go:471`. Give each config a `Transcripts` folder in a temp dir; after the post that the skip
  file lets through, assert `usage/terse-voice.jsonl` beside it has exactly one line whose `hook` is
  `pre-bash` (hook test) or `ticket` (ticket test), whose `checks` is `{"terse-voice": "off"}`, and whose
  `session` is the payload's `session_id` (hook test). After the next, refused, post: still one line.
- [ ] **Step 2: Run** `go test ./internal/hook ./internal/cli` -> the two tests fail.
- [ ] **Step 3: Implement.** `voiceAnswer` and the ticket command call `LogSkip` when `SkipOnce` returned
  true, and ignore its error: a record that can't be written never stops the post. The hook name is the
  hook's event as wf names it (`pre-bash`, `pre-mcp`); the ticket command's is `ticket`, with the session
  from `CLAUDE_CODE_SESSION_ID`.
- [ ] **Step 4: Remove `usage`.** Delete `internal/usage/`; in `main.go` the import, `usageLine`,
  `usageCommand` and its dispatch; in `main_test.go` `TestUsageWrongCall` and `TestUsageJSON`; in
  `README.md` the `usage` entry of the package list, the whole "### Usage" section, and a line under
  "Upkeep and voice commands" that a used skip file is recorded in `~/.claude/usage/terse-voice.jsonl`
  for the `usage-review` plugin.
- [ ] **Step 5: Run** `go test ./...` in the dev shell -> pass. Run `nix build .#wf` -> builds.
- [ ] **Step 6: Commit.** `feat: wf records a used skip file, usage moves to a plugin`

### Task 10: nix installs the plugin

**Files:**
- Modify: `home/global/claude-code/default.nix`, `home/global/workflow/default.nix`,
  `home/global/workflow/skills.nix`, `CLAUDE.md`, `README.md`
- Delete: `home/global/claude-code/skills/usage-review/`

No test step: the base's rule for nix.

- [ ] **Step 1: `home/global/claude-code/default.nix`.** Beside the superpowers line:

  ```nix
  enabledPlugins."usage-review@never-say-it-twice" = true;
  enabledPlugins."nsit@never-say-it-twice" = true;
  extraKnownMarketplaces.never-say-it-twice.source = {
    source = "github";
    repo = "franko-tujani/never-say-it-twice";
  };
  ```

  The comment on `cleanupPeriodDays` names the `usage-review` plugin instead of `wf usage`. The header
  comment's sentence on `enabledPlugins` already covers a GitHub marketplace.
- [ ] **Step 2: `home/global/workflow/skills.nix`:** drop the `usage-review` line. Delete the skill's
  folder.
- [ ] **Step 3: `home/global/workflow/default.nix`,** inside `config = lib.mkIf cfg.enable`:

  ```nix
  # Which hook a refusal belongs to when it names no command, for the usage-review plugin.
  home.file.".claude/usage/owners.json".text = builtins.toJSON {
    task-gate = "wf ";
    task-flow = "wf ";
    terse-voice = "wf ";
  };
  ```

- [ ] **Step 4: Docs.** `CLAUDE.md:87` and `README.md:248` list the shared skills: drop `usage-review`
  there and say in one sentence that it and nsit come as plugins from `franko-tujani/never-say-it-twice`.
- [ ] **Step 5: Verify.** `nix fmt -- .`; `nix flake check --no-build`; and from `~/Projects/dotfiles`:
  `nix eval --raw .#darwinConfigurations.normandy.config.system.build.toplevel.drvPath --override-input nixos-config ~/Projects/nixos-config`
  -> prints a store path.
- [ ] **Step 6: Commit** (`feat: usage-review and nsit come as plugins`), push, open the pull request.
  After Franko merges it and the bump lands, he switches (`build-switch` needs his terminal). Then check:
  `claude plugin list` names both plugins; `~/.claude/usage/owners.json` exists; `wf usage` is an unknown
  subcommand; in a session, "review my hooks" runs the plugin's skill.

---

## Part C: `~/Projects/dotfiles`

### Task 11: The roadmap

**Files:** Modify `docs/roadmap.md`. No test.

- [ ] **Step 1:** Add a section after 2k, "2l. The workflow moves to public plugins: usage-review", with
  its date and four lines: the plan (plugins in `franko-tujani/never-say-it-twice`, in Python, one per
  job, the Go `wf` deleted at the end); what this step did (`wf usage` and its skill became the
  `usage-review` plugin; nsit is on for every Mac); what is next (`terse-voice`, then `wf`); figma stays
  private.
- [ ] **Step 2:** Strike the open follow-up "`nsit` on every Mac …".
- [ ] **Step 3:** Decisions table, dated 2026-12-15, one row each: the workflow is published as separate
  plugins, not one, so each can be tried alone; it moves from Go to Python so nothing has to be built
  (this reverses 2026-11-25's choice of Go for `wf`; the bash reader is decided with `terse-voice`);
  hooks report what a transcript doesn't show through `~/.claude/usage/*.jsonl`, and `usage-review` knows
  no skip file; the figma skills are not published, because Figma's Acceptable Use Policy of 2026-12-07
  forbids scripted access and evading rate limits.
- [ ] **Step 4:** Commit (`docs: the workflow moves to public plugins`), push a branch, open the pull
  request.
- [ ] **Step 5: Tell Franko** what is left for the laptop: in the work repo,
  `grep -rn 'wf usage\|usage-review' .` and fix what it finds; that repo isn't cloned on this Mac.
