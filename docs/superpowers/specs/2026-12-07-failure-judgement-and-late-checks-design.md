# Failure learning by judgement, and checks at the second break: short design

Date: 2026-12-07. Status: draft for Franko's review. Builds on
[2026-12-07-project-checks-and-trim-design.md](2026-12-07-project-checks-and-trim-design.md).
Calls made by Claude rather than Franko are marked *Claude's call*.

## Intent and why

A scope review on 2026-12-07 (live `claude -p` runs on habitat clones and the smoke project) found five of
the six jobs working and two problems:

- **Job 4 misses piped commands.** Claude ran `make test 2>&1 | tail -50`. The pipe makes the exit code 0, so
  no failure hook fires and no rule is proposed, though Claude then found `make unit`. Claude pipes most test
  and build commands.
- **The check is built too early.** A "no console.log in the state code" remark took 153 s after the yes: a
  `rules.ts` entry, a test, `bun i`, a type-check and a commit. The brief asks for remind first, block when a
  rule keeps getting broken. Franko's view: going too far is worse than lacking.

Franko picked: fix job 4 and move the check to the second break, by changing skill text, removing no code.

## Goals

1. Claude proposes a rule when it finds the working command itself, whether or not a hook saw the failure.
2. A remark gets the plain rule, fast. A check is offered when the rule has been broken twice, or when the
   person asks for one.
3. The README says what the plugin now does, and gets no longer.

## Non-goals

- Detecting piped failures in a script (no output word lists, no `pipefail` injected into commands).
- Removing check files, `backed-by` or any hook code. They stay for rules that get a check.
- The `merged:` fallback for a repo with no `main`, `master` or origin.

## Anti-goals

- A rule proposed for a real red test, a typo or a flaky run.
- Installing dependencies, running the project's suites or committing as part of keeping a rule.
- A second proposal for one decision.

## Constraints

- Deadline Wed 9 Dec 2026, 09:00 CET; the demo video comes after this. Git history is never rewritten; work
  goes on a branch with a PR.
- Franko's testing rules: no test for skill text. The proof is live runs.

## Approaches considered

- **1. Skill text only: judgement for job 4, check at the second break** (picked by Franko).
- **2. Fix job 4 only.** Least risk; the 153 s path stays in front of the judges.
- **3. Revert the check files (PR 9).** Smallest plugin; loses what Franko wants for work, riskiest a day
  before hand-in.

## The design

### 1. Job 4 by judgement

- The always-on session-start line (`ON_LINE` in `events.py`, pinned in `test_session_start_ended.py`) gains
  one clause: "…or when a command turns out to be the wrong one for this project and you find the one that
  works". *Claude's call:* this is the one code change, a string.
- The skill's `description` gains the same trigger, so the skill loads without a hook message.
- The skill's "earlier `X` failed and `Y` worked" item no longer depends on the message: it applies when
  Claude sees it happen. The existing guard stays: only the wrong command or tool for this project, not a
  real test failure, a typo or a flaky run.
- The failure hooks stay as they are. They are the backup when the exit code is visible.

### 2. The check comes at the second break, or when asked

- Step 3a moves out of rule creation. A new rule gets its scope, `until`, and `breaks-if` globs where an
  action can be named, as before PR 9. No check, no `backed-by`, no "checked by" in the proposal.
- **Asked for:** when the person asks for a check with the rule ("enforce it", "add a check", "block it"),
  the proposal names the check as today, one yes.
- **Second break:** "Blocks" takes over the old 3a. A rule about text in a file has no glob that matches
  only the forbidden action, so its block proposal names the check: a new entry in the project's own tooling
  for a team rule (`backed-by`), a check file for an agent-only rule or one with `until`. One yes covers the
  block and the check. Breaks of such a rule are counted by `nsit.py broke <slug>` when the person corrects
  Claude, as the skill already says.
- *Claude's call:* writing a check means the entry or file only. A test case only where the neighbouring
  entries have one. No installs, no suite runs, no commit unless the person asks.

### 3. README

- "Rules with checks" says when the check comes (second break, or on request).
- The test count is corrected.

## Left to the builder

The exact wording of the skill and README lines.

## How it's proven

Live `claude -p` runs, nsit only, on a throwaway copy of the smoke project and a habitat clone:

1. "Run make test" → `make unit` works → one rule proposal; a later session runs `make unit` first.
2. A real red test → no proposal.
3. A text convention in passing → one-line proposal with no check, written in seconds.
4. The same rule corrected twice → a block proposal that names the check; after yes, the edit is denied.
5. "…and enforce it" with the remark → the proposal names the check.

No secret prompts in these runs, and no skipped permissions outside a clone with no keychain use.

## Changed during the build (2026-12-07)

The live runs and the branch review changed four things. Each is Claude's call:

- A rule learned from a wrong command is global (`.claude/rules/`, no `paths`) and keeps `commands` and
  `breaks-if` for the failed command: the next session needs it before it picks a command.
- The always-on line also names "says a kept rule was broken", so a correction is counted.
- A new rule gets its own file unless it restates or contradicts an existing rule.
- A second code change: a command a rule forbids (`breaks-if` `run`) is no longer listed as Stale when
  it doesn't exist.
