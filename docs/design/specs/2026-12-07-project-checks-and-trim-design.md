# Project checks, and a trim: design

Date: 2026-12-07. Status: draft for Franko's review.

Calls made by Claude rather than Franko are marked *Claude's call*. Builds on the first design,
[2026-12-04-never-say-it-twice-design.md](2026-12-04-never-say-it-twice-design.md).

## Intent and why

Franko wants nsit for work, the way habitat uses `tools/agent/rules.ts`. His words: "agents can forget things and
that's ok, because code can always stop them with a hard check". So a rule that code can check should get a
check, not only a reminder.

A scope review on 2026-12-07 (habitat, live `claude -p` runs) found all six jobs working, but the last day's fixes
put language judgement into regexes: a "gone-word" sentence parser and word lists for approvals. That blurs the
first design's line: scripts do the checkable work, Claude does the judgement. Franko chose to trim.

Deadline: Wed 9 Dec 2026, 09:00 CET. The demo video still has to be recorded after this.

## Goals

1. **A rule code can check gets a check when it's written.** Where the check lives depends on who the rule is for:
   - **The team** (a coding convention anyone on the project should follow: "use `localToday()`, not
     `toISOString()`"): the check goes into the project's own tooling, which everyone already runs (Franko's pick).
   - **Only the agent** (a freeze, a command to avoid, a temporary constraint): the check stays in nsit. Path and
     command globs as today, plus a small Python check file for text a glob can't express (Franko's pick).
2. **Trim heuristics.** Remove the gone-word parser if the session-start note does its job alone; replace the
   "back a block with a check" extension with goal 1; keep the repeated-approval check but drop its word lists.
3. **Close the stale-command gap.** A `CLAUDE.md` line or rule naming a package script that no longer exists is
   flagged, bun included.
4. The README gets shorter, not longer.

## Non-goals

- nsit running the project's checks itself (no Stop hook running lint). Commit or CI is soon enough (Franko).
- Installing a linter or any tool the project doesn't have.
- Content checks on Bash writes (`sed -i`, redirects): file edit tools only. Bash writes stay covered by path
  freezes as today.

## Anti-goals

- **Running code the person didn't see.** A check file runs only after the person's yes to the rule that names it,
  and only if it passes the import scan (below).
- **A new word list or sentence parser.** Judgement goes to Claude through the skill.
- **Two proposals for one decision.** The rule and its check are one proposal, one yes.
- **Keeping a secret**, in a check file as anywhere else.

## Constraints

- Python 3 standard library, no network, fail open, as before. The judges read the code before running it.
- Git history is never rewritten. Work goes on branches with PRs; `main` is Franko's to push.
- Tests follow Franko's testing rules: integration through `nsit.py` with hook JSON (as the suite does today);
  unit tests only for what that can't reach (the import scan, the added-lines diff).

## Approaches considered

- **A. A Python check file per rule, run by nsit's hooks.** Works in any project that has `python3`, one rule per
  file. But for a team convention it hides the check from the team: only Claude with nsit is held to it.
- **B. A regex field in the rule header, with a code file only when a regex isn't enough.** Simplest for the 80%
  case, but two ways to do the same thing, which is what the trim removes.
- **C. Write the check into the project's own tooling** (a lint rule, an architecture test, a `rules.ts`-style
  file). It runs where the team already looks, for people and agents alike. It catches at commit or CI, not
  before the edit, unless the project's own hooks run it earlier (habitat's do).

**Picked (Franko): C for team rules, A for agent-only rules.**

## The design

### 1. One proposal: the rule and its check

The `remember` skill gains a step after "pick the scope": **can code check it, and who is it for?**

- **Team rule, checkable:** find a fitting tool the project already has, in this order: a project file of agent or
  content rules (like habitat's `tools/agent/rules.ts`), the linter config (ESLint `no-restricted-syntax` /
  `no-restricted-imports`, Ruff `banned-api`, .NET `BannedSymbols.txt`), an architecture or convention test, a
  pre-commit or CI grep. The proposal names it:

  > Keep as a rule: 'Use `localToday()`, not `toISOString()`' (for `src/**`), checked by a new entry in
  > `tools/agent/rules.ts`? yes/no

  On yes: write the rule file and the check, then say both paths in one line. The rule file carries
  `backed-by: "tools/agent/rules.ts"` in its header (*Claude's call*: a header field rather than the old
  `Backed by:` body line, so `/nsit:rules` and session start can name it). The check carries the rule's slug in a
  comment, so it can be found again.
- **Team rule, no fitting tool:** fall back to an nsit check file (below). *Claude's call*: no proposal to install
  a tool.
- **Agent-only rule:** path and command globs as today; a check file only when the rule is about text in a file
  and a glob can't say it.
- **A rule with `until`** stays in nsit even if it is a convention (*Claude's call*): a temporary rule shouldn't
  add and then remove team tooling.
- **Not checkable** ("explain the why in commit messages"): no check, as today.

A team check isn't counted by nsit: the project tooling reports it. nsit's break counting and blocking stay as
they are for nsit's own rules (path, command and check file). *Claude's call*: agent rules keep the brief's
"count, then propose a block at the second break" flow rather than blocking from the start, because the brief
scores that flow.

When a rule with `backed-by` ends or goes unused, the housekeeping note names the backing file, and Claude
proposes removing the check with the rule (one item, one yes). This replaces the skill's current
"Backing a block with a check" section, which goes. *Claude's call*: a clean break from the old `Backed by:`
body line. nsit isn't used outside test runs yet, so no rule in use carries it.

### 2. nsit check files (agent-only rules, and the no-tool fallback)

- **Where:** `.claude/checks/<slug>.py`, same slug as the rule. The rule names it in `breaks-if`:
  `breaks-if: { edit: ["src/**/*.ts"], check: "<slug>.py" }`. `edit` narrows the files; the check decides on
  their added lines.
- **Shape**, mirroring `rules.ts`:

  ```python
  import re

  def test(lines, i):
      """True when lines[i], an added line, breaks the rule. lines = the whole file after the change."""
      return re.search(r"\btoISOString\(", lines[i]) is not None
  ```

- **Which lines:** the added, non-comment lines of the file after the change (a `difflib` diff of before and
  after). A line holding `nsit-ok: <slug>` is exempt; the reason goes in the same comment, as habitat's
  `guard-ok`.
- **When:** PreToolUse on Edit, Write and MultiEdit builds the file after the change (current text with the edit
  applied) and runs the check. Blocked rule → deny, as today. Unblocked → PostToolUse counts the break and says
  so, as today. NotebookEdit and Bash are out of scope for check files.
- **Safety:**
  - Before running, nsit parses the file with `ast` and runs it only if every import is `import re`, the module
    defines `test`, and it uses no `open`, `exec`, `eval`, `compile`, `__import__`, `getattr`, `globals` or
    dunder attributes. Anything else is reported under **Unreadable** at session start and never run.
  - It runs in a child `python3 -I` with a 2-second limit; a crash or timeout fails open and goes to
    `errors.log`.
  - The secret guard covers `.claude/checks/**` like the other instruction folders.
- **The person sees the code.** The proposal shows the body of `test` (one or two lines) next to the rule text,
  so the yes covers the code. *Claude's call*: no hash binding the rule to its check file. Claude writes both
  files, so a hash would only guard against drift, not against Claude, and it adds a field and a skill step.
  "Runs only after a yes" is the skill's behaviour, not something the scripts can enforce.
- **A check that can't be used** (missing, Unreadable, crashing, timed out): the rule neither counts nor blocks
  (*Claude's call*). `check` needs `edit` globs; a `check` without `edit` makes the rule Unreadable.
- **Comments** (*Claude's call*): a line whose first non-blank characters are `//`, `#`, `*`, `/*`, `--` or `<!--`
  is a comment and isn't checked. A trailing comment doesn't make a line a comment.
- **Import scan** (*Claude's call*): `re` attributes are allow-listed (`search`, `match`, `fullmatch`, `compile`,
  `findall`, `finditer`, `escape` and the flags), so `re.enum.sys` and similar can't reach past the ban.
- **Bash writes** to a path a check rule's `edit` globs cover are not counted: check files are for edit tools.
  PreToolUse records the verdict in session state and PostToolUse counts it, since Post can't rebuild the text
  from before the edit. The `check` value is reduced to a basename under `.claude/checks/`.
- **Ending:** deleting the rule deletes its check file (the skill does both on the same yes). A check file with
  no rule naming it is reported at session start.

### 3. Trim

- **Gone-word parser** (`_says_gone`, `_clause_says_gone`, `WEAK_BEFORE`, `STRONG`, `CLAUSE_END` in
  `checks.py`):
  - First, two live `claude -p` runs, the way `./try-plugin` loads nsit, on a fresh clone of habitat with its
    remote removed and the parser off, on habitat's real `svelte.config.js` line.
  - If Claude drops the item on the note's sentence alone in both runs ("If a listed line already says the path
    is gone, it is still true, so leave it out"), remove the parser and its tests. If not, keep it and say so
    in the PR.
  - This ships in its own PR, ahead of the check files (*Claude's call*).
- **Repeated approval, streamlined:** the hook no longer decides what an approval is.
  - It counts short prompts in a session: 2 to 6 words, not ending in `?`, keyed by a hash of the lowercased
    text without punctuation.
  - The second time the same one is sent, once per key, it adds: "nsit: the person sent the same short reply
    twice this session ("<the prompt>"). If both times it approved the same kind of action, propose keeping
    that as a rule (remember skill)."
  - The prompt is quoted from the current message only; session state stores only the hash and count.
  - `ACTION_WORDS`, `AFFIRMATIONS`, `FILLER_WORDS`, `REFUSAL_WORDS` and their tests go. The skill's existing
    approval section (global rule, never remove a safety step) stays.
  - Trade-off: "yes, open it" and "go ahead, open it" no longer count as the same; Claude, not a word list,
    tells a refusal from an approval. One-word prompts never count, so the person's `yes` to nsit's own
    proposals doesn't.
- **Skill:** the "Backing a block with a check" section is replaced by section 1 above.

### 4. Stale commands

- `NODE_MANAGERS` gains `bun`. For bun only `bun run <name>` names a script (`bun test`, `bun i`, `bun x` are
  built in).
- Besides rule `commands` and `breaks-if.run`, the stale check reads commands in `CLAUDE.md`: inline code spans
  and lines of untagged, `bash`, `sh`, `shell` or `console` fences, each split into segments as today
  (*Claude's call*). A leading `$ ` and a trailing `# comment` are dropped. A segment holding `<`, `>`, a glob
  character, or a path or file-extension argument (`bun run src/index.ts`) is skipped. A segment naming a package script that
  isn't in the root `package.json`, or a `make` target that isn't in the `Makefile`, is listed under **Stale**.
- Example: habitat's `bun run check` with `check` removed from `package.json` is reported as
  `CLAUDE.md:<n>: command "bun run check" names no package.json script`.

### 5. README and `/nsit:rules`

- `/nsit:rules` shows `backed-by` and a check file when a rule has one.
- README: the extensions list loses "Backing a block with a project check" and gains "Rules with checks" (team
  tooling, or an nsit check file); the approval paragraph and the stale paragraph are updated. Net shorter.

### Testing

- Integration (hook JSON through `nsit.py`, throwaway git project):
  - a check file that matches an added line is counted, then denied once blocked; an exempt line passes; an
    unchanged matching line elsewhere in the file doesn't count;
  - a check file with a forbidden import is listed as Unreadable and never runs; a check that hangs fails open;
  - the secret guard denies a token written to `.claude/checks/`;
  - the same short prompt twice nudges once and a one-word prompt never does;
  - a removed bun script named in `CLAUDE.md` is Stale; an ended rule with `backed-by` names its backing file.
- Unit: the import scan's edge cases; the added-lines diff.
- Live: one habitat-clone session where a team convention is proposed with a `tools/agent/rules.ts` entry, and
  one where an agent-only content rule gets a check file and is blocked at the second break.

## Left to the builder

- How to apply an Edit or MultiEdit to the current text before diffing (`replace_all` included).
- Exact wording of messages and the skill's new step, kept short.
- Module placement (a new `checkfiles.py` or inside `match.py`), test file names.
- Order of the work: trim and stale commands first (small, independent), then check files, then the skill.
