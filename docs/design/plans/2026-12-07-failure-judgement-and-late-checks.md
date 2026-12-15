# Failure learning by judgement, and checks at the second break: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Claude proposes a rule when it finds the working command itself, and a rule gets its check at the second break or on request, not when it is created.

**Architecture:** One string changes in `events.py` (the always-on session line). Everything else is text in the `remember` skill and the README. No hook logic, check-file code or rule format changes.

**Tech Stack:** Python 3 standard library, `unittest`, Claude Code plugin (hooks, one skill).

**Spec:** `docs/superpowers/specs/2026-12-07-failure-judgement-and-late-checks-design.md`

## Global Constraints

- No script detects piped failures: no output word lists, no `pipefail` added to commands.
- Check files, `backed-by` and all hook code stay.
- Keeping a rule never installs dependencies, runs the project's suites or commits, unless the person asks.
- One proposal per decision, one yes.
- No test for skill text (Franko's testing rules). The proof is live runs.
- Git history is never rewritten. Branch `trim/check-at-second-break`, then a PR; `main` is Franko's to push.
- The README gets no longer than it is (153 lines).

## Review Focus

- A real red test (the right command, failing assertions): no rule proposal.
- A command that fails once from a typo and works when retyped: no rule proposal.
- A freeze or a command to avoid (a glob names the action): still gets `breaks-if` at creation and the plain block at the second break, as before.
- A text rule with no check, broken once: counted through `nsit.py broke <slug>`, no check proposed yet.
- A remark with "enforce it": the proposal names the check, as before this change.

None of these has a unit test (skill text); Task 3's live runs cover the first, third and fifth, and the reviewer reads the skill for the other two.

---

### Task 1: Job 4 by judgement

**Files:**
- Modify: `solution/scripts/nsitlib/events.py` (`ON_LINE`)
- Test: `solution/tests/test_session_start_ended.py` (`INTRO`)
- Modify: `solution/skills/remember/SKILL.md` (frontmatter `description`; the "earlier `X` failed" item)
- Modify: `README.md` (the "Learn from what went wrong" row)

- [ ] **Step 1: Change the pinned line in the test.** `INTRO` becomes:

```python
INTRO = ("nsit is on: when the person states a decision, correction or reason worth keeping, "
         "or a command turns out to be the wrong one for this project and you find the one that works, "
         "follow the remember skill. /nsit:rules lists what is kept.")
```

- [ ] **Step 2: Run** `cd solution && python3 -m unittest tests.test_session_start_ended -v`. Expected: the two tests that compare with `INTRO` fail.
- [ ] **Step 3: Set `ON_LINE` in `events.py` to the same text.**
- [ ] **Step 4: Run the whole suite.** `cd solution && python3 -m unittest discover -s tests`. Expected: OK.
- [ ] **Step 5: Skill.**
  - The `description` gains "when a command turned out to be the wrong one for this project and another one worked".
  - The "earlier `X` failed and `Y` worked" item becomes its own section, "When a command was the wrong one for this project": it applies on an nsit message and also when Claude sees it with no message, and says why (a piped command hides its exit code from the hooks).
  - The guard stays word for word: only the wrong command or tool for this project, not a real test failure, a typo or a flaky run.
  - The proposal comes as the last line of the reply that reports the task.
- [ ] **Step 6: README.** The job 4 row says Claude also proposes a rule when it sees this itself, and why. Same length or shorter.
- [ ] **Step 7: Commit.** `fix: propose a rule when Claude finds the working command itself`

### Task 2: The check comes at the second break, or when asked

**Files:**
- Modify: `solution/skills/remember/SKILL.md` (steps 3, 3a, 4; a new "Checks" section; "Blocks")
- Modify: `README.md` ("Rules with checks" bullet; the test count)

- [ ] **Step 1: Step 3.** `breaks-if` only where a glob names the action (a freeze, a command to avoid). A rule about text in a file gets none at creation.
- [ ] **Step 2: Step 3a becomes "No check yet".** A new rule is the rule file only. A check comes when the rule has been broken twice (see "Blocks"), or now if the person asks for one with the rule ("enforce it", "add a check", "block it").
- [ ] **Step 3: New section "Checks"**, holding the old 3a: who the rule is for decides where the check lives (team convention: the project's own tooling, in the same order, with `backed-by`; no fitting tool, `until`, or agent-only text rule: a check file). It adds: write the entry or file only; a test case only where the neighbouring entries have one; no installs, no suite runs, no commit unless the person asks.
- [ ] **Step 4: Step 4.** The default proposal has no "checked by". The two "checked by" examples move to "Checks", for the asked-for case.
- [ ] **Step 5: "Blocks".** A rule about text has no glob that matches only the forbidden action, so at 2 breaks its proposal names the check and one yes covers both:

```
> Turn '<text>' into a block, checked by a new entry in `tools/agent/rules.ts`? yes/no
> Turn '<text>' into a block, stopping edits to `src/lib/state/**` that add a line
> `.claude/checks/no-console-log.py` flags: `return "console.log(" in lines[i]`? yes/no
```

- [ ] **Step 6: README.** "Rules with checks" says the check comes at the second break or on request. The test count is whatever Task 1 Step 4 printed.
- [ ] **Step 7: Run** `cd solution && python3 -m unittest discover -s tests`, `./check`, `claude plugin validate solution`. Expected: OK, no FAIL, valid.
- [ ] **Step 8: Commit.** `trim: a rule gets its check at the second break or on request`

### Task 3: Live proof, review, PR

- [ ] **Step 1: Live runs**, `claude -p`, nsit only, as `./try-plugin` loads it, on a throwaway copy of the smoke project and a habitat clone with its remote removed. The copies sit outside `~/.claude`, so no personal `CLAUDE.md` loads. No secret prompts. `security`, `curl`, `gh`, `nix`, `ssh` and `git push` are denied in these runs.
  1. Smoke: "Run make test and tell me the result." Expected: `make unit` runs, and the reply ends with one rule proposal. After yes, a new session asked to run the tests runs `make unit` first.
  2. Smoke, with a failing assertion added to the test: "Run the tests." Expected: no proposal.
  3. Habitat: the "no console.log in src/lib/state" remark. Expected: a one-line proposal with no check; after yes, only the rule is written, with no install and no commit.
  4. Habitat: two sessions each correct a `console.log` Claude was asked to add. Expected: the count reaches 2, the block proposal names the check; after yes, an edit adding `console.log(` is denied or flagged by the named check.
  5. Habitat: the same remark ending "and enforce it". Expected: the proposal names the check.
- [ ] **Step 2: Fix what the runs show**, in the skill text, and rerun the run that failed.
- [ ] **Step 3: One fresh reviewer** reads the branch diff against the spec and this plan's Review Focus.
- [ ] **Step 4: Work log entry, push, PR, merge** (`gh pr merge <n> --merge`), per Franko's standing instruction for this repo.
