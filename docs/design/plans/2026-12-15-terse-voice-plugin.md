# The terse-voice plugin: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Publish the terse-voice skill, check and Bash hook as the Python plugin `terse-voice` in this
repo, and have the base install the plugin instead of shipping the Go hook, `wf voice check` and the skill.

**Architecture:** One script, `plugins/terse-voice/scripts/terse-voice.py` (a shim over `voicelib/cli.py`),
with two commands: `hook`
(a `PreToolUse` payload on stdin) and `check` (a draft on stdin). The hook guards the skip file, parses a
Bash command with the vendored Parable parser, walks the tree into calls, reads the text each posting
command posts, checks it and refuses or allows. The check is a port of Go's `voice.Check`; the reader is a
small walker written for this.

**Tech stack:** Python 3.9 standard library and one vendored file (`scripts/vendor/parable.py`),
`unittest`. Go and nix only in the base's task.

**Spec:** `docs/design/specs/2026-12-15-terse-voice-plugin-design.md`. Read it first; this plan does not
repeat its rules, it says where each one is built and which test pins it.

**The Go code is the specification** for everything the spec does not change. It is in
`~/Projects/nixos-config` at commit `3a606ad`: `pkgs/wf/internal/voice/{check,extract,skip}.go`,
`internal/hook/voice.go`, `internal/shell/{parse,words,wrappers}.go`, `internal/config/config.go`
(`ParseOrigin`, `Project`), `internal/hook/prebash.go` (`repoInScope`, `splitRepo`), and their tests. Each
task names the Go functions and tests it ports. Read them; do not re-derive the rules.

## Global constraints

- Python 3.9 standard library only, apart from `scripts/vendor/parable.py`. No model call. The one network
  use is Task 1's download of two files. Run the suite with `/usr/bin/python3` (3.9.6 on this Mac) before
  each commit.
- `vendor/parable.py` is never edited. It is imported only in `voicelib/reader.py`, inside the function
  that parses, so a command with no posting program never loads it.
- Nothing the plugin writes holds a word of a post, a draft or a command. It writes one file,
  `usage/terse-voice.jsonl`.
- A failure of the plugin itself never refuses a tool call: one line on stderr starting `terse-voice: `,
  exit 1, no traceback.
- Every refusal starts with `terse-voice: ` and is answered as nsit's `deny()` does
  (`plugins/nsit/scripts/nsitlib/hookio.py`): exit 0, and on stdout
  `{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "<reason>"}}`.
- Messages are Go's, word for word, where Go has one. `<path>` is the skip file's absolute path.
- Fixtures and docs hold no client name, no real path and no real ticket key. Use `gitlab.example.com`,
  `team/app`, `PROJ-1`, `#101`, `/Users/u/p/app`.
- A test runs the real `terse-voice.py` as a command, with `CLAUDE_CONFIG_DIR` and `HOME` pointing at
  throwaway folders and `cwd` in a throwaway git repository. Unit tests only for: the word unquoter,
  `parse_origin`, and an exception inside the parser. No test of a README, the skill's wording, the
  vendored file or a nix file.
- Commits: `feat: …`, `fix: …`, `docs: …`, `chore: …`, lower case, 72 characters at most, a body of 50
  words at most. No `Co-Authored-By` line and no "Generated with" line, on commits or pull requests.
- Never push to `main` in any repo. One branch (`feat/terse-voice-plugin`) and one pull request per repo.
  Franko merges.
- Pull request text follows the terse-voice skill.

## Review focus

Inputs the spec implies and a person will meet, each pinned by a test in the task named:

1. A payload that is not what the hook expects: no `tool_input`, a `command` that is not a string, an
   empty command, no `cwd`, a `cwd` that no longer exists. Allowed, exit 0, nothing printed. Task 3.
2. A message file that is not UTF-8 (`git commit -F notes.txt` with Latin-1 bytes): read with the bad
   bytes replaced and checked, no traceback. Task 4.
3. `terse-voice.json` that is JSON but the wrong shape (`rules` an object, a rule with no `match`, a
   `commitSubject` of `"conventional"`): one line naming the file, the defaults still check. Task 2 for
   `check`, Task 5 for the hook.
4. A posting command where there is no repository, no origin, or no `git` on `PATH`: the defaults, no
   traceback, no wait beyond the 2 seconds. Task 5.
5. A skip file that cannot be deleted (it is a directory), and a `usage` path that cannot be written (it
   is a file): the first refuses as if there were no skip file, the second still allows. Task 6.

## File map

```
plugins/terse-voice/
  .claude-plugin/plugin.json
  README.md
  hooks/hooks.json
  scripts/terse-voice.py           puts scripts/ on sys.path and calls cli.main; nothing else
  scripts/voicelib/__init__.py     empty
  scripts/voicelib/cli.py          the two commands, exit codes, the catch-all for situation 1
  scripts/voicelib/check.py        Rule, PRTemplate, check(): the port of check.go
  scripts/voicelib/config.py       the Claude folder, terse-voice.json, origin and -R lookup
  scripts/voicelib/words.py        one Parable word -> (text, exact); heredoc bodies
  scripts/voicelib/reader.py       a command -> calls (argv, exact, dir, stdin)
  scripts/voicelib/posts.py        the posting table; a call -> posts or an error
  scripts/voicelib/skip.py         the skip file, its guard, the usage record
  scripts/voicelib/hook.py         the hook's steps in order
  scripts/vendor/parable.py        vendored, unmodified
  scripts/vendor/LICENSE           Parable's
  scripts/vendor/README.md         source, commit, checksums, how to update
  skills/terse-voice/SKILL.md
  tests/support.py
  tests/test_*.py
```

Parable's tree, as tried on the pinned file (`parse(source) -> list` of top-level nodes, one per line or
statement; it raises `ParseError` or `MatchedPairError`):

| Node | Fields |
|---|---|
| `Command` | `words` (list of `Word`; a leading `NAME=value` is a word), `redirects` |
| `Word` | `value` (raw source, quotes on), `parts` (the expansions in it, in order; none for literals, quotes, globs and braces) |
| `List` | `parts`: commands and `Operator` (`op` is `;`, `&&`, `\|\|`, `&`, a newline) alternating |
| `Pipeline` | `commands` (with `PipeBoth` markers between them for `\|&`) |
| `Redirect` | `op` (`<`, `>`, `<<<`, …), `target` (a `Word`), `fd` |
| `HereDoc` | `content` (tabs already stripped for `<<-`), `quoted`, `strip_tabs` |
| `Subshell`, `BraceGroup` | `body`, `redirects` |
| `If`, `While`, `Until`, `For`, `ForArith`, `Select`, `Case` (`CasePattern.body`), `Function` (`name`, `body`), `Negation` and `Time` (`pipeline`), `Coproc` (`command`) | read their fields from the class in `parable.py` when walking them |
| in `Word.parts` | `ParamExpansion` (`param`, `op`, `arg`), `CommandSubstitution` (`command`; backticks too), `AnsiCQuote` (`content`, escapes not yet decoded), `LocaleString`, `ArithmeticExpansion`, `ProcessSubstitution`, `ParamLength`, `ParamIndirect` |

---

### Task 1: The skeleton, the vendored parser, and `check` for comments and descriptions

**Files:**
- Create: `plugins/terse-voice/.claude-plugin/plugin.json` (as `usage-review`'s; version `0.1.0`;
  description "Keeps what Claude posts under your name short and plain: a skill, a check and a hook on
  git, gh, glab and acli."; keywords `voice`, `commits`, `pull-requests`, `hooks`)
- Create: `scripts/vendor/parable.py`, `scripts/vendor/LICENSE`, `scripts/vendor/README.md`
- Create: `scripts/terse-voice.py`, `scripts/voicelib/__init__.py`, `scripts/voicelib/cli.py`,
  `scripts/voicelib/check.py`
- Test: `tests/support.py`, `tests/test_check_text.py`

**Interfaces:**
- Produces, `voicelib/check.py`:
  ```python
  @dataclass(frozen=True)
  class PRTemplate:
      prose: Tuple[str, ...]
      steps: Tuple[str, ...]

  @dataclass(frozen=True)
  class Rule:
      commit_subject: str = ""            # "", "type-scope" or "key-prefix"
      pr_template: Optional[PRTemplate] = None

  def check(kind: str, text: str, rule: Optional[Rule]) -> List[str]   # problems; [] when it passes
  ```
- Produces, `voicelib/cli.py`:
  ```python
  def main(argv: List[str], stdin: TextIO, stdout: TextIO, stderr: TextIO, env: Mapping[str, str]) -> int
  ```
- Produces, `tests/support.py`:
  ```python
  def temp_dir(case) -> Path                                      # resolved: macOS's /var is a symlink
  def claude_dir(case, config: Optional[str] = None) -> Path     # throwaway Claude folder; config is terse-voice.json's text
  def repo(case, origin: Optional[str] = "git@gitlab.example.com:team/app.git") -> Path   # git init, origin set, nothing fetched
  def run_check(kind: str, text: str, cwd: Path, claude: Path) -> Tuple[int, str, str]    # code, stdout, stderr
  def words(n: int) -> str                                        # n plain words, no phrase from any list
  ```
  Every run gets `CLAUDE_CONFIG_DIR=<claude>`, `HOME=<a throwaway folder>`, `GIT_CONFIG_GLOBAL=/dev/null`,
  `GIT_CONFIG_NOSYSTEM=1`, and runs `sys.executable`.
- Produces, the command: `terse-voice.py check --kind comment|description|pr|commit < draft` prints `ok`,
  or one `- <problem>` line each and `N problem(s)`; exit 0, 1 on problems, 64 on a wrong call with
  `usage: terse-voice.py check --kind comment|description|pr|commit < draft` on stderr.

- [ ] **Step 1: Vendor Parable**

```bash
cd plugins/terse-voice/scripts/vendor
c=5b23c838111f1c9c2cb3ef5f1e8170ebc2ce9abe
curl -sSf -o parable.py "https://raw.githubusercontent.com/ldayton/Parable/$c/src/parable.py"
curl -sSf -o LICENSE "https://raw.githubusercontent.com/ldayton/Parable/$c/LICENSE"
shasum -a 256 parable.py LICENSE
```

Expected: `c5b1b1cc72910db56e2eaf2ccb49f97e48216a7f080e42be200bd390d36e7538  parable.py` and
`840e9bfb9542bb171ffadfd9bb059291e0eaf717ae979a2fbd9ab58cbf1b6650  LICENSE`. Stop if either differs.
`vendor/README.md` holds the repository URL, the commit, both checksums, "unmodified", and the update
steps from the spec.

- [ ] **Step 2: Write the failing tests** in `tests/test_check_text.py`: the cases of Go's
  `TestCheckCleanTextsPass`, `TestCheckLimitsPerKind` (comment and description rows),
  `TestCheckCodeLinksAndMentionsAreNotCounted`, `TestCheckCommentShape`, `TestCheckDashAndAITells`,
  `TestCheckOrderWordsOnlyForCommentsAndDescriptions` and `TestCheckReadsHTMLAndADF`, each through
  `run_check`, with client names in the Go fixtures replaced. Plus:

```python
def test_a_long_comment_lists_its_problem(self):
    code, out, _ = run_check("comment", words(91), repo(self), claude_dir(self))
    self.assertEqual((code, out), (1, "- 91 words, max 90\n1 problem(s)\n"))

def test_a_short_comment_is_ok(self):
    self.assertEqual(run_check("comment", "@sam done, in QA.", repo(self), claude_dir(self))[:2], (0, "ok\n"))

def test_a_wrong_call_is_usage(self):                      # also: no --kind, an unknown kind
    code, out, err = run_check("essay", "x", repo(self), claude_dir(self))
    self.assertEqual((code, out), (64, ""))
    self.assertIn("usage: terse-voice.py check --kind", err)

def test_output_cut_short_is_no_traceback(self):           # `check … | head -1` on a text with 5 problems
    ...  # Popen, read one line, close stdout, wait: stderr has no "Traceback"
```

- [ ] **Step 3: Run them.** `cd plugins/terse-voice && /usr/bin/python3 -m unittest discover -s tests`.
  Expected: errors, the script does not exist.

- [ ] **Step 4: Implement** `check()` for kinds `comment` and `description` (the shared rules of
  `Check`, `normalise`, `adfText`, `stripCode`, `words`, `find`) and the `check` command. Go's `\pL` and
  `\pN` become `[^\W_]`-style classes under `re.UNICODE`; `notWord` (`[^\pL\pN_-]`) becomes `[^\w-]`. Go's
  `html.UnescapeString` is `html.unescape`. Kinds `pr` and `commit` return only the shared problems for
  now.

- [ ] **Step 5: Run the tests.** Expected: all pass, on `/usr/bin/python3` and `python3`.

- [ ] **Step 6: Commit.** `feat: terse-voice check for comments and descriptions`

### Task 2: Rules from `terse-voice.json`, and `check` for commits and PR bodies

**Files:**
- Create: `scripts/voicelib/config.py`
- Modify: `scripts/voicelib/check.py`, `scripts/voicelib/cli.py`
- Test: `tests/test_check_commit_pr.py`, `tests/test_config.py`, `tests/test_origin_unit.py`

**Interfaces:**
- Consumes: `Rule`, `PRTemplate`, `check()`; `support.repo`, `claude_dir`, `run_check`.
- Produces, `voicelib/config.py`:
  ```python
  class ConfigError(Exception): ...                # str() names the file and what is wrong, one line

  def claude_dir(env: Mapping[str, str]) -> Path                     # $CLAUDE_CONFIG_DIR, else ~/.claude
  def load_rules(claude: Path) -> List[Tuple[List[Tuple[str, str]], Rule]]
      # [(matches, rule)], matches as (host lower-cased, pathPrefix); [] when there is no file; raises ConfigError
  def parse_origin(url: str) -> Optional[Tuple[str, str]]            # (host, path): Go's ParseOrigin
  def rule_for_origin(rules, url: str) -> Optional[Rule]             # Go's Scope.Project, first rule that fits
  def rule_for_repo(rules, value: str) -> Optional[Rule]             # a -R value: Go's repoInScope and splitRepo
  def origin_of(directory: str) -> Optional[str]                     # git -C <dir> remote get-url origin, 2 s; None on any failure
  ```
- Produces: `check` looks up the rule of the working directory's repository. On `ConfigError` it prints
  the error's line on stderr, checks with no rule, and keeps its own exit code.

- [ ] **Step 1: Write the failing tests.** In `test_check_commit_pr.py`, through `run_check`: the cases of
  `TestCheckLimitsPerKind` (pr and commit rows), `TestCheckCommitSubjectLengthAndTrailers`,
  `TestCommitSubjectShapes`, `TestCheckPRBody`, `TestCheckPRTemplateKeepsItsStructure`,
  `TestCheckPRTemplateChecksTheProseSections` and `TestCheckPRTemplateChecksTheStepsSections`. A case
  that needs a shape or a template gets it from a config file:

```python
TYPE_SCOPE = '{"rules": [{"match": [{"host": "gitlab.example.com", "pathPrefix": "team/"}], "commitSubject": "type-scope"}]}'

def test_a_subject_shape_comes_from_the_rule_of_the_repository(self):
    claude = claude_dir(self, TYPE_SCOPE)
    code, out, _ = run_check("commit", "Add the export", repo(self), claude)
    self.assertIn("subject must read `type(scope): what`", out)
    other = repo(self, "git@github.com:someone/else.git")
    self.assertEqual(run_check("commit", "Add the export", other, claude)[:2], (0, "ok\n"))

def test_no_config_file_means_no_shape(self):
    self.assertEqual(run_check("commit", "Add the export", repo(self), claude_dir(self))[:2], (0, "ok\n"))
```

  In `test_config.py` (review focus 3), for each of `{"rules": {}}`, a rule with no `match`,
  `"commitSubject": "conventional"`, `"prTemplate": {"prose": "Description"}` and a file that is not
  JSON:

```python
code, out, err = run_check("commit", "Add the export", repo(self), claude_dir(self, bad))
self.assertEqual((code, out), (0, "ok\n"))             # the defaults still check
self.assertEqual(len(err.splitlines()), 1)
self.assertIn("terse-voice.json", err)
self.assertNotIn("Traceback", err)
```

  In `test_origin_unit.py`, `parse_origin` on `git@host:group/app.git`,
  `ssh://git@host:2222/group/app.git`, `https://user@Host/group/app/`, `https://host` (None), `nothing`
  (None), and that `rule_for_origin` skips a `.wiki` path; `rule_for_repo` on `team/app`,
  `gitlab.example.com/team/app` and an `https://` URL.

- [ ] **Step 2: Run them.** Expected: the new tests fail.
- [ ] **Step 3: Implement** `config.py`, then `checkCommit`, `checkPR`, `templateSections`,
  `onlyChecklist`, `stripFences`, `checkTemplatePR` in `check.py`, then the rule lookup in the command.
- [ ] **Step 4: Run the tests.** Expected: all pass.
- [ ] **Step 5: Commit.** `feat: terse-voice rules file, commit and pr checks`

### Task 3: The hook, end to end, on plain commands

**Files:**
- Create: `hooks/hooks.json` (the entry in the spec's "The hook", verbatim)
- Create: `scripts/voicelib/words.py`, `reader.py`, `posts.py`, `hook.py`
- Modify: `scripts/voicelib/cli.py`, `tests/support.py`
- Test: `tests/test_hook_posts.py`, `tests/test_hook_failing.py`, `tests/test_words_unit.py`,
  `tests/test_parser_error_unit.py`

**Interfaces:**
- Produces, `voicelib/words.py`:
  ```python
  def unquote(word, home: str, values: Mapping[str, str]) -> Tuple[str, bool]
      # a Parable Word -> (text, exact). Not exact: text is word.value. `values` holds known variables (Task 5).
  ```
- Produces, `voicelib/reader.py`:
  ```python
  @dataclass
  class Stdin:
      kind: str = "none"            # "none" | "exact" | "file" | "inexact"
      text: str = ""                # kind == "exact"
      path: str = ""                # kind == "file"
      path_exact: bool = False

  @dataclass
  class Call:
      argv: List[str]
      exact: List[bool]
      dir: Optional[str]            # None: unknown
      stdin: Stdin

  class Unparsable(Exception): ...  # Parable's ParseError or MatchedPairError, wrapped

  def parse_source(command: str) -> list                          # the one place Parable is imported and called
  def read(command: str, cwd: Optional[str], home: str) -> List[Call]
  ```
  In this task `read` handles lists, pipelines and plain commands, `dir` is always `cwd`, `stdin` is
  always `Stdin()`.
- Produces, `voicelib/posts.py`:
  ```python
  @dataclass
  class Post:
      kind: str
      text: str = ""
      err: str = ""                 # set instead of text: Go's Post.Err wording

  PROGRAMS = ("git", "gh", "glab", "acli")
  def git_subcommand(argv: List[str]) -> Tuple[str, List[str]]     # Go's GitSubcommand
  def posts(call: Call, home: str) -> List[Post]                   # [] when the call posts nothing
  ```
  The table is the spec's "Posting commands", in its order.
- Produces, `voicelib/hook.py`:
  ```python
  def run(payload: dict, env: Mapping[str, str], now: float) -> Tuple[Optional[str], Optional[str]]
      # (reason to refuse with, warning for stderr); (None, None) allows silently
  ```
  The skip hint at the end of a refusal names `claude_dir(env) / ".terse-skip"`; Task 6 moves that path
  into `skip.py`.
- Produces, the command `terse-voice.py hook`: a refusal is the deny JSON, exit 0; a warning with no
  refusal is the warning on stderr, exit 1; a warning with a refusal is appended to the reason as
  ` (<warning>)`; any exception is `terse-voice: <type>: <message>` on stderr, exit 1.
- Produces, `tests/support.py`:
  ```python
  @dataclass
  class Answer:
      code: int
      deny: Optional[str]           # the permissionDecisionReason, None when nothing was printed
      stderr: str

  def run_hook(payload: dict, claude: Path) -> Answer
  def bash(command: str, cwd: Path, claude: Path, session: str = "s1") -> Answer
  def edit(tool: str, path: str, cwd: Path, claude: Path) -> Answer    # file_path, or notebook_path for NotebookEdit
  ```

- [ ] **Step 1: Write the failing tests.** `test_hook_posts.py`: the cases of Go's
  `TestHookBlocksLongGlabNote`, `TestVoiceChecksEachPostingCommand`, `TestVoiceChecksCommitMessages`,
  `TestExtractInlineFlags` and `TestExtractSkipsWhatPostsNothing`, through `bash()`. Go's
  `TestOutOfScopePostsAreNotChecked` is reversed:

```python
def test_a_post_is_checked_with_no_config_and_no_repository(self):
    claude = claude_dir(self)
    a = bash('git commit -m "fix: x" -m "%s"' % words(51), temp_dir(self), claude)
    self.assertEqual(a.code, 0)
    self.assertTrue(a.deny.startswith("terse-voice: this reads verbose or AI-generated. Rewrite it per the "
                                      "terse-voice skill, show the new draft, then post. Problems: "))
    self.assertIn("[commit] body is 51 words, max 50", a.deny)
    self.assertIn('ask them to run "! touch %s", then retry.' % (claude / ".terse-skip"), a.deny)

def test_a_clean_post_prints_nothing(self):
    a = bash("git commit -m 'fix: stop retrying capture calls'", repo(self), claude_dir(self))
    self.assertEqual((a.code, a.deny, a.stderr), (0, None, ""))

def test_text_built_at_run_time_is_refused(self):
    a = bash('git commit -m "$(cat notes.txt)"', repo(self), claude_dir(self))
    self.assertIn('the text "$(cat notes.txt)" is built at run time; blocking to be safe. '
                  "Put it in a file or a quoted heredoc.", a.deny)
```

  `test_hook_failing.py`:

```python
def test_odd_payloads_are_allowed_quietly(self):            # review focus 1
    for tool_input in (None, {}, {"command": 7}, {"command": ""}, {"command": "   "}):
        a = run_hook({"tool_name": "Bash", "tool_input": tool_input, "session_id": "s1"}, claude)
        self.assertEqual((a.code, a.deny, a.stderr), (0, None, ""))
    gone = str(temp_dir(self) / "gone")
    a = run_hook({"tool_name": "Bash", "tool_input": {"command": "git commit -m 'fix: x'"}, "cwd": gone}, claude)
    self.assertEqual((a.code, a.deny), (0, None))

def test_a_payload_that_is_not_json_is_one_line_and_exit_1(self):
    ...  # stdin "not json": code 1, deny None, one stderr line starting "terse-voice: ", no "Traceback"

def test_a_command_bash_rejects_is_allowed(self):
    a = bash("git commit -m 'unterminated", repo(self), claude_dir(self))
    self.assertEqual((a.code, a.deny, a.stderr), (0, None, ""))

def test_a_command_with_no_posting_program_is_allowed(self):
    a = bash("ls -la && make test", repo(self), claude_dir(self))
    self.assertEqual((a.code, a.deny, a.stderr), (0, None, ""))
```

  `test_words_unit.py`, on words taken from `parable.parse`: `'a b'`, `"a \"b\" \$c \\ d"`, `a\ b`,
  `$'a\nb\t\x41\u00e9'`, `~/x` and `~` (home), `a~b` (no home), `"~/x"` (no home), `''` (exact, empty);
  not exact: `*.md`, `a?`, `[ab]`, `{a,b}`, `{1..3}`, `$x`, `` `date` ``, `$((1+2))`, `$"loc"`,
  `<(ls)`; exact again: `'*.md'`, `"{a,b}"`, `\*`, `{a}`, `$HOME/x` and `"${HOME}/x"` (home).
  `test_parser_error_unit.py`: with `reader.parse_source` patched to raise `RecursionError`,
  `cli.main(["hook"], …)` on a payload whose command is `git commit -m x` returns 1, writes one line
  starting `terse-voice: ` to stderr and nothing to stdout.

- [ ] **Step 2: Run them.** Expected: fail, `hook` is not a command.
- [ ] **Step 3: Implement** `unquote` (no heredocs or variables yet), `read` for lists, pipelines and
  plain commands, `posts` with Go's `match`, `flags` and `read` from `extract.go` (inline text flags; a
  file flag or stdin is an error "not read yet" until Task 4), `hook.run` with steps 2 to 6 of the spec's
  "The hook" minus the guard and the skip file, and the command with its catch-all. The prefilter is
  `any(p in command for p in PROGRAMS)`, before `reader` is imported.
- [ ] **Step 4: Run the tests.** Expected: all pass.
- [ ] **Step 5: Commit.** `feat: terse-voice hook on plain posting commands`

### Task 4: Where the text comes from: heredocs, stdin and files

**Files:**
- Modify: `scripts/voicelib/words.py`, `reader.py`, `posts.py`
- Test: `tests/test_hook_bodies.py`

**Interfaces:**
- Produces, `voicelib/words.py`: `def heredoc_text(heredoc) -> Tuple[str, bool]` (body, exact), and
  `unquote` reads the `"$(cat <<'EOF' … EOF)"` exception.
- Produces: `Call.stdin` is filled as the spec's "Heredocs and stdin" says; `posts` reads file flags,
  `--from-json` and stdin (`fileText`, `jsonPosts`, `stdinPost` in `extract.go`).

- [ ] **Step 1: Write the failing tests**, through `bash()`: the cases of Go's `TestHeredocAndFileBodies`
  (both files), `TestExtractUnreadableBodies`, `TestExtractStdinPosts`,
  `TestVoiceReadsExactnessFromTheShell` and `TestVoiceReadsGlabDescriptionFilesAndStdinPosts`. Plus:

```python
def test_the_skills_heredoc_form_is_read(self):
    cmd = "git commit -m \"$(cat <<'EOF'\nfix: x\n\n%s\nEOF\n)\"" % words(51)
    self.assertIn("[commit] body is 51 words, max 50", bash(cmd, repo(self), claude).deny)

def test_an_unquoted_heredoc_is_exact_only_without_substitutions(self):
    ok = "glab mr note 5 <<EOF\ncosts \\$5, done\nEOF"
    self.assertIsNone(bash(ok, repo(self), claude).deny)
    bad = "glab mr note 5 <<EOF\n$(date) done\nEOF"
    self.assertIn("cannot be read exactly", bash(bad, repo(self), claude).deny)

def test_a_message_file_that_is_not_utf8_is_checked(self):       # review focus 2
    r = repo(self); (r / "notes.txt").write_bytes(b"fix: caf\xe9\n\n" + words(51).encode())
    a = bash("git commit -F notes.txt", r, claude)
    self.assertIn("[commit] body is 51 words, max 50", a.deny)
    self.assertEqual(a.stderr, "")

def test_a_relative_file_is_read_from_the_commands_directory(self): ...   # cwd is the repo; -F notes.txt
def test_a_missing_file_is_refused(self): ...                             # "cannot be read"
def test_a_pipe_into_a_note_is_refused(self): ...                         # cat f | glab mr note 5
```

- [ ] **Step 2: Run them.** Expected: the new tests fail.
- [ ] **Step 3: Implement.** A file is opened with `errors="replace"`. A call's stdin comes from its own
  last heredoc, here-string or `<` redirect; a compound command's redirect and the right side of a pipe
  come in Task 5 with the walk of compound commands, except the pipe, which is here.
- [ ] **Step 4: Run the tests.** Expected: all pass.
- [ ] **Step 5: Commit.** `feat: terse-voice reads heredocs, stdin and files`

### Task 5: The rest of the reader, and the rule of the call's repository

**Files:**
- Modify: `scripts/voicelib/reader.py`, `words.py`, `hook.py`
- Test: `tests/test_hook_reader.py`, `tests/test_hook_rules.py`

**Interfaces:**
- Produces: `Call.dir` follows the spec's "Directory"; `read` strips the wrappers, reads nested scripts
  (5 deep), function bodies and compound commands, passes a compound's redirect down as stdin, and gives
  `unquote` the variables that qualify under the spec's "Variables".
- Produces, `voicelib/posts.py`: `def repo_flag(call: Call) -> Tuple[str, bool, bool]` (value, exact,
  found): Go's `repoFlag`.
- Produces: `hook.run` picks each commit's and pr's rule as the spec's "Config" says, and turns a
  `ConfigError` into its warning.

- [ ] **Step 1: Write the failing tests.** `test_hook_reader.py`, each through `bash()` with a post that is
  refused when read and a twin that passes, so a reader that skips the call fails the test. The voice-side
  cases of `internal/shell/shell_test.go` are the starting list: those about `cd`, `pushd`, `git -C`,
  `env`, `sudo`, `timeout`, `nice`, `nohup`, `command`, `exec`, `time`, `xargs`, `bash -c`, `eval`,
  functions, `if`/`for`/`while`/`case`, subshells and blocks with a redirect. Plus, one test each:

```python
def test_cd_then_a_relative_file(self): ...            # "cd sub && git commit -F notes.txt": sub/notes.txt is read
def test_after_a_branch_that_moved_the_directory_is_unknown(self):
    cmd = "if true; then cd sub; fi\ngit commit -F notes.txt"
    self.assertIn("is relative to a directory that cannot be worked out; pass an absolute path", bash(cmd, r, claude).deny)
def test_git_dash_C_sets_the_calls_directory(self): ...
def test_a_wrapped_commit_is_read(self): ...           # env GIT_AUTHOR_NAME=x git commit -m "<long>", sudo -u u git …, timeout 5 git …
def test_bash_dash_c_is_read(self): ...                # bash -c 'git commit -m "<long>"'
def test_a_script_built_at_run_time_is_not_read(self): ...     # bash -c "$script", eval "$x", $GIT commit -m "<long>": allowed (situation 3)
def test_a_commit_in_a_loop_or_function_is_read(self): ...
def test_a_variable_set_to_plain_text_names_the_file(self):
    cmd = "f=%s/notes.txt\ngit commit -F \"$f\"" % r        # notes.txt holds a 51-word body
    self.assertIn("[commit] body is 51 words, max 50", bash(cmd, r, claude).deny)
def test_variables_that_do_not_qualify(self):
    for cmd in ('f=a; f=b; git commit -F "$f"', 'git commit -F "$f"', 'f=$(mktemp); git commit -F "$f"',
                'if true; then f=n.txt; fi; git commit -F "$f"', 'f=n.txt; read f; git commit -F "$f"',
                'f=n.txt || true; git commit -F "$f"', 'for f in n.txt; do git commit -F "$f"; done'):
        self.assertIn("is named at run time; pass a plain path", bash(cmd, r, claude).deny)
```

  `test_hook_rules.py`: Go's `TestVoiceFollowsRepoFlag`, and:

```python
def test_the_rule_of_the_calls_repository_shapes_the_subject(self):    # cwd elsewhere, git -C <repo>
def test_a_repo_flag_picks_the_rule(self): ...        # gh pr create -R team/app --body-file … with a prTemplate rule
def test_no_repository_no_origin_no_git_are_the_defaults(self):        # review focus 4
    for cwd, path in ((temp_dir(self), None), (repo(self, origin=None), None), (repo(self), "/nonexistent")):
        a = bash("git commit -m 'Add the export'", cwd, claude_dir(self, TYPE_SCOPE), path=path)
        self.assertEqual((a.code, a.deny, a.stderr), (0, None, ""))
def test_a_bad_config_file_warns_when_the_post_passes(self):           # review focus 3
    a = bash("git commit -m 'fix: x'", repo(self), claude_dir(self, "{"))
    self.assertEqual((a.code, a.deny), (1, None)); self.assertIn("terse-voice.json", a.stderr)
def test_a_bad_config_file_rides_on_the_refusal(self):
    a = bash('git commit -m "fix: x" -m "%s"' % words(51), repo(self), claude_dir(self, "{"))
    self.assertEqual(a.code, 0); self.assertIn("51 words", a.deny); self.assertIn("terse-voice.json", a.deny)
```

  (`bash()` gains `path: Optional[str]`, the `PATH` the hook runs with.)

- [ ] **Step 2: Run them.** Expected: the new tests fail.
- [ ] **Step 3: Implement.** The walk keeps one state (directory or `None`, the inherited stdin) and
  copies it for a subshell, a pipe side and a substitution. The variables that qualify are worked out in
  one pass over the top-level statements before the walk.
- [ ] **Step 4: Run the tests.** Expected: all pass.
- [ ] **Step 5: Commit.** `feat: terse-voice follows directories, wrappers and scripts`

### Task 6: The skip file, its guard and its record

**Files:**
- Create: `scripts/voicelib/skip.py`
- Modify: `scripts/voicelib/hook.py`
- Test: `tests/test_skip.py`

**Interfaces:**
- Produces, `voicelib/skip.py`:
  ```python
  FRESH_SECONDS = 600
  def skip_path(claude: Path) -> Path                             # <claude>/.terse-skip
  def use_skip(claude: Path, now: float) -> bool                  # deletes the file when it is there; True only when it was fresh and is gone
  def names_skip(command: str) -> bool                            # ".terse-skip" in the text, any case
  def is_skip_file(claude: Path, path: str, cwd: Optional[str]) -> bool   # Go's repo.IsSkipFile
  def record(claude: Path, session: str, problems: List[str], now: float) -> None   # never raises
  ```
- Produces: `hook.run` runs the guard first (Bash and the four edit tools), and on problems calls
  `use_skip`, then `record`.

- [ ] **Step 1: Write the failing tests**, through `bash()` and `edit()`. Go's `TestSkipFileIsOneUse`
  without its Atlassian part, and:

```python
LONG = 'glab issue note 12 -m "%s"' % words(91)

def test_a_fresh_skip_file_lets_one_post_through_and_is_recorded(self):
    skip = claude / ".terse-skip"; skip.touch()
    self.assertEqual(bash(LONG, r, claude).deny, None)
    self.assertFalse(skip.exists())
    rec = json.loads((claude / "usage" / "terse-voice.jsonl").read_text())      # one line
    self.assertEqual((rec["hook"], rec["checks"], rec["session"], rec["reason"]),
                     ("pre-bash", {"terse-voice": "off"}, "s1", "[comment] 91 words, max 90"))
    self.assertRegex(rec["time"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
    self.assertIn("terse-voice:", bash(LONG, r, claude).deny)                   # used up

def test_a_skip_file_eleven_minutes_old_is_deleted_and_ignored(self):
    skip.touch(); os.utime(skip, (time.time() - 660,) * 2)
    self.assertIn("terse-voice:", bash(LONG, r, claude).deny)
    self.assertFalse(skip.exists()); self.assertFalse((claude / "usage").exists())

def test_a_skip_file_one_minute_old_works(self): ...
def test_a_clean_post_leaves_the_skip_file(self): ...
def test_the_skip_file_does_not_help_unreadable_text(self): ...    # -m "$(cat f)": refused, the file stays

def test_a_skip_file_that_cannot_be_deleted_refuses(self):         # review focus 5
    skip.mkdir(); self.assertIn("terse-voice:", bash(LONG, r, claude).deny)

def test_a_record_that_cannot_be_written_never_stops_the_post(self):   # review focus 5
    (claude / "usage").write_text(""); skip.touch()
    a = bash(LONG, r, claude); self.assertEqual((a.code, a.deny), (0, None))

def test_bash_may_not_name_the_skip_file(self):
    for cmd in ("touch ~/.claude/.terse-skip", "ls -la | grep .TERSE-SKIP", "echo x > '%s'" % skip):
        self.assertEqual(bash(cmd, r, claude).deny,
                         'terse-voice: only the person creates the skip file; ask them to run "! touch %s".' % skip)

def test_the_edit_tools_may_not_write_the_skip_file(self):
    link = r / "link"; link.symlink_to(skip)
    for tool in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
        for path in (str(skip), str(skip).upper(), str(link), os.path.relpath(skip, r)):
            self.assertIn("only the person creates the skip file", edit(tool, path, r, claude).deny)
        self.assertIsNone(edit(tool, str(r / "notes.txt"), r, claude).deny)
```

- [ ] **Step 2: Run them.** Expected: the new tests fail.
- [ ] **Step 3: Implement.** The record is written with `os.open(..., O_APPEND | O_CREAT | O_WRONLY, 0o600)`
  after `os.makedirs(..., mode=0o700, exist_ok=True)`; `reason` is the problems joined with `; `.
- [ ] **Step 4: Run the tests.** Expected: all pass.
- [ ] **Step 5: Commit.** `feat: terse-voice skip file, guard and usage record`

### Task 7: The skill, the docs and the repo's files

**Files:**
- Create: `plugins/terse-voice/skills/terse-voice/SKILL.md`, `plugins/terse-voice/README.md`
- Modify: `.claude-plugin/marketplace.json`, `README.md`, `CLAUDE.md`, `CONTRIBUTING.md`, `CHANGELOG.md`,
  `docs/design/README.md`

- [ ] **Step 1: The skill.** Copy `~/Projects/nixos-config/home/global/claude-code/skills/terse-voice/SKILL.md`
  and make exactly the seven changes in the spec's "The skill". Nothing else changes.
- [ ] **Step 2: The docs,** each holding what the spec's "This repo" lists for it. `CLAUDE.md` gets, under
  "Every plugin", the exception for the vendored file, and a `terse-voice alone` list: its own failure is
  one line on stderr and exit 1, never a refusal; text it cannot read exactly is refused; nothing it
  writes holds text of a post; `scripts/vendor/parable.py` is never edited.
- [ ] **Step 3: Validate and run.** `claude plugin validate plugins/terse-voice` and every plugin's suite on
  `/usr/bin/python3`. Expected: valid; all pass.
- [ ] **Step 4: Commit.** `docs: terse-voice skill, readme and repo index`

### Task 8: Try it for real, compare with Go, open the pull request

**Files:**
- Modify: `docs/design/specs/2026-12-15-terse-voice-plugin-design.md` (an "As built" section),
  `plugins/terse-voice/README.md` (what a failure looked like)

- [ ] **Step 1: Try it** with `claude --plugin-dir` as `CONTRIBUTING.md` says, from a throwaway git
  project outside the home folder, with a throwaway `CLAUDE_CONFIG_DIR`. Ask Claude to commit with a
  60-word body: the refusal shows and names the skip file. Touch the file with `!`, retry: it goes
  through and `usage/terse-voice.jsonl` has one line. Ask it to create the skip file: refused. Then make
  the hook fail (a `terse-voice.json` holding `{`) and commit a clean message: note what the session
  shows and what the transcript keeps.
- [ ] **Step 2: Prove the row.** Run `plugins/usage-review/scripts/usage.py --claude-dir <that folder> --json`:
  the refusal counts as a block on the row of the plugin's hook, with no `owners.json`. If it lands on
  an `unattributed` row instead, stop and tell Franko: the base's Task 9 must then keep an owners entry.
- [ ] **Step 3: Compare with Go,** out of the repo. In a scratch worktree of `~/Projects/nixos-config` at
  `3a606ad`, a throwaway Go test under `pkgs/wf/internal/voice` reads commands from a file, runs
  `shell.Read` and `voice.Extract` with every forge's and tracker's patterns, and prints per command the
  posts as `kind`, `err != ""` and a SHA-256 of the text (`nix develop .#wf -c bash -c 'cd pkgs/wf && go
  test ./internal/voice -run Compare'`). A scratch Python script does the same with `reader.read` and
  `posts.posts` over the same file: the distinct Bash commands of the last 60 days of transcripts that
  name a posting program. Diff the two. Every difference is one the spec names or a bug; fix the bugs
  with a failing test first. Write the counts (commands, equal, each named difference) into "As built".
  No command text leaves the scratchpad; the worktree is removed.
- [ ] **Step 4: Commit and open the pull request.** `docs: terse-voice as built`, push
  `feat/terse-voice-plugin`, `gh pr create` with a body per the skill. Read the run's `conclusion`, not
  `gh run watch`'s exit code.

### Task 9: The base

**Stop after Task 8 until Franko has merged this repo's pull request.** Then, in
`~/Projects/nixos-config`, branch `feat/terse-voice-plugin`.
No test step for the nix changes: `nix flake check --no-build`, `nix build .#wf` and the host evaluation
are the check.

**Files:**
- Modify: `home/global/claude-code/default.nix` (`terse-voice@never-say-it-twice` in `enabledPlugins`)
- Modify: `home/global/workflow/skills.nix`; delete `home/global/claude-code/skills/terse-voice/`
- Modify: `home/global/claude-code/skills/task-flow/SKILL.md` line 31 (the shape of a commit subject is
  told by the terse-voice skill's check), and `glab/SKILL.md` and `change-upkeep/SKILL.md` where their
  wording no longer holds
- Modify: `home/global/workflow/default.nix`: write `.claude/terse-voice.json`, drop `terse-voice` from
  `owners.json`, drop the `pre-mcp` entry and the `jira` binding if nothing else uses it
- Delete: `pkgs/wf/internal/hook/voice.go`, `voice_test.go`, `premcp.go`, `internal/voice/extract.go`
- Modify: `pkgs/wf/internal/hook/hook.go` and `prebash.go` (the `Voice` field, `checkVoice`, the `pre-mcp`
  event and budget, the `voiceCalls` call), `internal/hook/hook_test.go` (the Atlassian cases),
  `internal/voice/voice_test.go` (the extract cases), `cmd/wf/main.go` (`voice check`),
  `internal/voice/skip.go` (`LogSkip`'s comment: the only caller is `ticket`), `pkgs/wf/README.md`

- [ ] **Step 1: The Go.** Delete and trim as listed. `nix develop .#wf -c bash -c 'cd pkgs/wf && go vet
  ./... && go test ./...'`. Expected: passes; `wf ticket`'s voice tests still run.
- [ ] **Step 2: The nix.** The file is `builtins.toJSON {rules = …;}` over the scopes that set
  `voice.commitSubject` or `voice.prTemplate`, in `lib.attrNames` order, each with its `match` and those
  two keys under the names the spec's "Config" gives. `nix flake check --no-build`, then `nix build .#wf`.
- [ ] **Step 3: Read the result.** Build the host and read the generated `terse-voice.json` for the test
  host's two scopes (`tests/host.nix`): two rules, `type-scope` and `key-prefix`.
- [ ] **Step 4: Commit and open the pull request.** After Franko's switch, in a scoped repository: a long
  commit body is refused once, by the plugin, and `wf ticket comment` with a long file is still refused
  by `wf`.

### Task 10: dotfiles

In `~/Projects/dotfiles`, a branch and a pull request: `docs/roadmap.md` gets step 2m, "The workflow moves
to public plugins: terse-voice", with the pull request numbers, and decision rows dated 2026-12-15 for:
Parable vendored and why not the others; the check runs everywhere; open on its own failure; the skip
file's ten minutes; the Atlassian hook removed. "Next" becomes `wf`. The lock bump comes by itself.
