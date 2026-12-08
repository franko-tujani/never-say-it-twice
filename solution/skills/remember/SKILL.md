---
name: remember
description: Use when the person states a decision, a correction, a reason why something is done a certain way, or a temporary constraint worth keeping for later sessions, when the person says a kept rule was broken again, when a command turned out to be the wrong one for this project and another one worked, or when an nsit hook message points at a failure or a broken rule.
---

# Remember

Turn what the person decided into a rule file, so they never have to say it twice. The nsit hooks only
nudge; the judgement is yours. Nothing is written without the person's typed yes.

## The six steps

1. **Decide whether it's worth keeping.** Keep things that will matter in a later session. Skip one-off
   instructions for the current task. If it isn't worth keeping, say nothing about the skill or the nudge.
2. **Read the existing `CLAUDE.md`, `.claude/rules/` and `.claude/learned/`.** If a line or rule already
   covers it. Open the rule file itself and suggest only changes to fields it doesn't already have (an
   `until`, a `breaks-if`), never ones it already carries:
   - **Same rule, broken again** (the person points out something a kept rule forbids): run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/nsit.py" broke <slug>`.
     At 2 or more, propose a block (see "Blocks"). Skip this when an nsit message already said "this broke
     rule <slug>": the hook has counted that break. Skip it too for a rule with `backed-by`: the
     project's tooling reports that one. A `CLAUDE.md` line has no count; if it keeps being
     broken, offer to move it into a rule file.
   - **Changed:** replace that line or rule in place, never add a second one.
   - **Deleted:** deleting a rule deletes its check file or project entry on the same yes.
3. **Pick the scope:**
   - files: `paths`
   - commands: `commands`
   - neither: global (no `paths`)
   - The scope decides the folder, as set out under "Rule file format".
   - an action that breaks it, if a glob can name it (a freeze, a command to avoid): `breaks-if` with
     `edit` or `run`. A rule about text in a file ("no `console.log` in the state code") gets none yet:
     an `edit` glob alone would count every edit there as a break.
   - an end condition, if the person gave one: `until`
   - a file outside the project (`~/.config/...`, a path the repo only manages): the hooks see edits
     inside the project only, so give it no `paths` and no `breaks-if`, and say in the proposal that it
     can be remembered but not counted or blocked.

   3a. **No check yet.** A new rule is the rule file only: no check file, no entry in the project's
   tooling, no `backed-by`. A check comes when the rule has been broken twice (see "Blocks"), or now if
   the person asks for one with the rule ("enforce it", "add a check", "block it"): then follow "Checks"
   and name the check in the proposal. For a rule a glob names (a freeze, a command to avoid), "block
   it" needs no check: `breaks-if` and `block: true`, with "and block <what it stops>" in the proposal.
4. **Propose in chat in one line and wait for a typed yes.** Don't lean on the edit permission prompt,
   which doesn't show in accept-edits or bypass mode. The line reads
   "Keep as a rule: '<text>' (for <paths, commands or everywhere>[, ends when <until>])? yes/no", e.g.:

   > Keep as a rule: 'Leave the checkout page alone' (for `src/checkout/**`, ends when `redesign` is
   > merged)? yes/no

   Add ", checked by ..." only when the person asked for a check ("Checks" shows how). One proposal per
   decision: one yes. Never more than one rule proposal per reply. No answer, or anything but yes, means
   nothing is written. Don't re-propose something the person declined in this session.
5. **On yes, write the file (or edit the line), then say where it went in one line.** Nothing more: no
   install, no test run, no commit, unless the person asks. For a block proposal, follow "Blocks" below.
6. **Never write a secret, a token, a password or an `.env` value.** Write where it lives instead
   ("the API key is in `.env` as `PAYMENT_KEY`").

## Rule file format

```markdown
---
paths:
  - "src/checkout/**"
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
```

- Both folders use this same format. Which folder a rule goes in depends on its scope:
  - has `paths` → `.claude/rules/`
  - no `paths`, but `commands` → `.claude/learned/` (except a how-to rule from a failed command, which
    is global: see "When a command was the wrong one for this project")
  - neither → `.claude/rules/` with no `paths`, so it loads in every session. That's right for a rule
    that really is global.
- `paths` is the only field Claude Code reads. Every other field is the plugin's own, and Claude Code
  ignores it. Write `paths` as a block list, one `  - "glob"` line per glob, as above.
- `commands`: glob patterns on Bash commands. Once per session per rule, a matching command gets the
  rule's text and why. A rule in `.claude/learned/` holds that command once, so the rule arrives before
  it runs; the same command then goes through. Moments are written as commands, for example "before
  committing" → `commands: ["git commit*"]`. A rule in `.claude/rules/` can also carry `commands`; then
  the reminder only adds to what's loaded by path.
- `breaks-if`: the action that breaks the rule, as `{ run: [globs], edit: [globs], check: "<slug>.py" }`
  (`edit` covers Edit and Write; `check` names a file under `.claude/checks/` and needs `edit`).
  Optional: some rules (say, "explain the why in commit messages") have no checkable action and can only
  be broken by the person correcting Claude.
- `until`: the end condition, one of:
  - `{ date: YYYY-MM-DD }`
  - `{ merged: <branch> }`: the branch is merged into the default branch, or no ref for it is left.
    Write `merged:` only when the branch exists (`git branch -a --list '<branch>' 'origin/<branch>'`
    prints a line) and `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/nsit.py" until-check merged <branch>`
    prints `live`. A branch with no commits of its own yet counts as merged. Otherwise use `when:`, so
    the rule can't end at once.
  - `{ exists: <path> }` or `{ gone: <path> }`
  - `{ when: "<free text>" }`: no script can check this. The rule's reminder shows the condition so
    Claude can ask.
- `backed-by`: the project file that holds the rule's check, for a team rule
  (`backed-by: "tools/agent/rules.ts"`).
- `said-by`: the person's name from `git config user.name`, or "the user" if that's not set. `said-on`:
  today's date, `YYYY-MM-DD`.
- `broken`: count of breaks; start at 0. `block`: true once the person accepted escalation; start at false.
- The body is at most about five lines: the rule, then `Why:`. No secrets, no copied code. If the person
  gave no reason, write the reason you understood and say so in the proposal, or ask.
- The header holds only scalars, flow lists `[...]`, one-level flow maps `{...}` and the `paths` block
  list. A file the plugin can't parse is skipped and reported at session start.

Slug: short kebab-case taken from the rule (`checkout-freeze.md`). On a clash, add `-2`.

## Checks

For a rule code can check, when the person asks for a check or the rule has been broken twice. Who the
rule is for decides where the check lives:

- **A team convention** (anyone on the project should follow it, no `until`): a tool the project already
  has, in this order: a project file of agent or content rules (like `tools/agent/rules.ts`), the linter
  config (ESLint `no-restricted-syntax` or `no-restricted-imports`, Ruff `banned-api`, .NET
  `BannedSymbols.txt`), an architecture or convention test, a pre-commit or CI grep. Put the check
  there. The rule file carries `backed-by: "<file>"` in its header, and the check carries the rule's slug
  in a comment so it can be found again. nsit doesn't count a team check: the project's tooling reports
  it. Give such a rule no `breaks-if`.
- **No fitting tool, a rule with `until`, or an agent-only rule about text a glob can't say:** an nsit
  check file (see "Check files"). A temporary rule shouldn't add and then remove team tooling. Never
  propose installing a tool.
- **Not checkable** ("explain the why in commit messages"): no check; say so once.

The proposal names the check, and shows a check file's `test` body, since the yes covers the code:

> Keep as a rule: 'Use `localToday()`, not `toISOString()`' (for `src/**`), checked by a new entry in
> `tools/agent/rules.ts`? yes/no
>
> Keep as a rule: 'No `console.log` in the state code' (for `src/lib/state/**`, ends on 2027-01-31),
> checked by `.claude/checks/no-console-log.py`: `return "console.log(" in lines[i]`? yes/no

Write the entry or the file and nothing more: a test case only where the neighbouring entries have one;
no install, no run of the project's suites, no commit, unless the person asks.

## Check files

`.claude/checks/<slug>.py`, the rule's slug. The rule names it:
`breaks-if: { edit: ["src/lib/state/**"], check: "no-console-log.py" }`. `edit` narrows the files; the
check judges the lines the edit adds.

```python
import re

def test(lines, i):
    """True when lines[i], an added line, breaks the rule. lines = the whole file after the change."""
    return re.search(r"\bconsole\.log\(", lines[i]) is not None
```

- Only `import re` and a `test(lines, i)` function. nsit scans the file first and never runs one that
  does more: no other imports, no `open` or `eval`, attributes only from the methods of strings, lists,
  dicts, sets, tuples, compiled patterns and match objects (`m.group()` is fine), and `re`. It runs in a
  child `python3 -I` with a 2 s limit. A check that can't run neither counts nor blocks. A refused
  file, a missing file, a check no rule names, or `check` without `edit` is listed as Unreadable at
  session start; a crash or timeout only goes to `errors.log`.
- Comment lines (starting `//`, `#`, `*`, `/*`, `--` or `<!--`) aren't checked. A line holding
  `nsit-ok: <slug>` is exempt; put the reason in the same comment.
- Only edit tools are checked, not Bash writes.
- Write no secret into a check.

## When a learned thing goes into `CLAUDE.md` instead

New knowledge goes into a rule file. There is one exception: if it **replaces or corrects a line already
in `CLAUDE.md`**, edit that line in place ("Use pnpm, not npm. (Franko, 2026-12-04: the lockfile is
pnpm)") instead of creating a rule that contradicts it. Likewise, a new rule that says the same
thing as an existing rule, or contradicts it, updates that rule's file. A hand-written file that only
covers the same folder is not an overlap: the new rule gets its own file, so it has its own who, when,
why and break count. `CLAUDE.md` is otherwise left to its owner.

## When a command was the wrong one for this project

A command didn't work here and another one did (`make test` is retired, `make unit` works). This applies
when an nsit message says so ("an earlier `test` command failed and `Y` worked", "`X` keeps failing") and equally when
you see it yourself with no message: a piped command (`make test 2>&1 | tail`) hides its exit code from
the hooks, so don't wait for one.

Only when the failure was the wrong command or tool for this project, not a real test failure, a typo or
a flaky run (step 1). Find out how the project does it (package.json scripts, Makefile, README), then
propose a rule that says how the task is done here: "Run the tests with `make unit`; `make test` is
retired." The next session needs it before it picks a command, so make it global (`.claude/rules/`, no
`paths`), and give it `commands` and `breaks-if: { run: [...] }` for the command that failed
(`["make test*"]`), so a repeat gets the reminder. The glob must not match the command that works
(`make test-unit` needs `["make test"]`, not `["make test*"]`). The why comes from what you found, never from
pasted error output. Finish what the person asked first; the proposal is the last line of that reply.

## When an nsit message points at something

- **"an earlier `test` command failed and `Y` worked"** or **"`X` keeps failing"**: see "When a command was the wrong
  one for this project".
- **"the person sent the same short reply twice this session"**: act only if both were approvals of the
  same kind of action (not a refusal, not an answer to a question). Then propose one rule for the
  standing approval. Make it global (`.claude/rules/`, no `paths`, no `commands`): it decides whether to
  ask before acting, so it must be in context before any command runs, and a `commands`
  reminder would come too late. The rule spares the person that approval and
  names the actions it covers, for example "Open and merge PRs without asking first; the merge still
  goes through the permission prompt." If the person themselves asked to review each time ("suggest
  it, don't run it yet"), ask which they want instead of guessing. Never remove a safety step the
  person didn't name.
- **"this broke rule <slug>"**: undo the change unless the person asked for it. The count is already
  updated. If they did ask for it, the rule may be out of date: read the rule file, then ask once
  whether it still holds (step 2).
- **"Propose to the person turning this rule into a block"**: see "Blocks". Propose it in that same reply,
  also when the person asked for those edits themselves: the yes or no is theirs.
- **"before this command, a project rule applies"** (a command held once): this is a rule from
  `.claude/learned/` reaching you at its moment. Do what it asks, then run the command again; it is
  held once per session, not blocked. If the person asked for it this way, just run it again.
- **"this breaks a project rule"** (a denied action): the rule is blocked. Don't route around it with
  another tool, for example writing the file through Bash. Tell the person, with the way to lift it.

## Blocks

A block stops an action before it runs, every time, so it must match only the forbidden action.
Propose one only when the rule has, or can be given, a `breaks-if` that does that (edits to
`src/checkout/**`, running `npm test*`). Name what it stops:

> Turn '<text>' into a block, stopping edits to `src/checkout/**`? yes/no

For a rule with a check file, the block stops only edits whose added lines the check flags:

> Turn '<text>' into a block, stopping edits to `src/lib/state/**` that add a line the check flags? yes/no

A rule about text in a file ("no `console.log` in the state code") has no glob that matches only the
forbidden action, and no check yet. At 2 breaks its proposal names the check ("Checks" says where it
lives), and one yes covers both:

> Back '<text>' with a check: a new entry in `tools/agent/rules.ts`? yes/no
>
> Turn '<text>' into a block, stopping edits to `src/lib/state/**` that add a line
> `.claude/checks/no-console-log.py` flags: `return "console.log(" in lines[i]`? yes/no

For the first, the project's tooling does the stopping, when it runs: write the entry and `backed-by`,
leave `block` false, and say that removing the entry lifts it. For the second, write the check file,
name it in `breaks-if`, and set `block: true`.

If the rule has no such action ("explain the why in commit messages" can't be told apart from a good
commit), say once that a block can't enforce it, and propose nothing. On yes, set `block: true` (a team rule's stays false, as above), add the
`breaks-if` you named if it's missing, and tell the person how to lift it: edit or delete the rule file.

## Housekeeping at session start

When the session-start note lists **Ended**, **Stale**, **Duplicates**, **Long**, **Unused** or
**Unreadable** items, bring them all to the person early as **one** proposal, a short list with what you'd do for each.
Change nothing without a yes. On yes:

- **Ended:** delete the rule file, and the check the item names after "backed by": a project entry
  (find it in `<file>` by the rule's slug in its comment and remove it) or the nsit check file.
- **Stale:** fix the path or command if you can tell what it became (a path that "moved to" a new location: point the line at it); otherwise remove the rule or line ("was deleted"). Read the line first: if it already describes the path as gone, removed or replaced, the line is still true, so drop that item from the proposal instead of changing the line.
- **Duplicates:** merge them into one, in place; keep the clearer wording and both reasons.
- **Long:** move the parts of `CLAUDE.md` that only apply to some files into rule files with `paths`.
- **Unused:** delete the rule file, and the check the item names after "backed by", as for Ended.
- **Unreadable:** fix the header so it matches the format above. For a check file, fix the check or remove
  it (and the `check` key naming it), or create the file the rule names.

If two kept lines or rules contradict each other, include them in the same proposal: ask which one
holds, and remove or change the other.

The person may say yes to some items and no to others: do exactly what they said yes to.
