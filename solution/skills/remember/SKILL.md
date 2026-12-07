---
name: remember
description: Use when the person states a decision, a correction, a reason why something is done a certain way, or a temporary constraint worth keeping for later sessions, or when an nsit hook message points at a failure or a broken rule.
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
   - **Same rule, broken again:** run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/nsit.py" broke <slug>`.
     At 2 or more, propose a block (see "Blocks"). Skip this when an nsit message already said "this broke
     rule <slug>": the hook has counted that break. A `CLAUDE.md` line has no count; if it keeps being
     broken, offer to move it into a rule file.
   - **Changed:** replace that line or rule in place, never add a second one.
3. **Pick the scope:**
   - files: `paths`
   - commands: `commands`
   - neither: global (no `paths`)
   - The scope decides the folder, as set out under "Rule file format".
   - an action that breaks it, if one can be checked: `breaks-if`
   - an end condition, if the person gave one: `until`
4. **Propose in chat in one line and wait for a typed yes.** Don't lean on the edit permission prompt,
   which doesn't show in accept-edits or bypass mode. The line reads
   "Keep as a rule: '<text>' (for <paths, commands or everywhere>[, ends when <until>])? yes/no", e.g.:

   > Keep as a rule: '<text>' (for `src/checkout/**`, ends when `redesign` is merged)? yes/no

   One proposal per decision. Never more than one rule proposal per reply. No answer, or anything but
   yes, means nothing is written. Don't re-propose something the person declined in this session.
5. **On yes, write the file (or edit the line), then say where it went in one line.** For a block
   proposal, follow "Blocks" below.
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
  - no `paths`, but `commands` → `.claude/learned/`
  - neither → `.claude/rules/` with no `paths`, so it loads in every session. That's right for a rule
    that really is global.
- `paths` is the only field Claude Code reads. Every other field is the plugin's own, and Claude Code
  ignores it. Write `paths` as a block list, one `  - "glob"` line per glob, as above.
- `commands`: glob patterns on Bash commands. Before a matching command runs, the plugin adds the rule's
  text and why to Claude's context, once per session per rule. Moments are written as commands, for
  example "before committing" → `commands: ["git commit*"]`. A rule in `.claude/rules/` can also carry
  `commands`; then the reminder adds to what's loaded by path.
- `breaks-if`: the action that breaks the rule, as `{ run: [globs], edit: [globs] }` (`edit` covers Edit
  and Write). Optional: some rules (say, "explain the why in commit messages") have no checkable action
  and can only be broken by the person correcting Claude.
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
- `said-by`: the person's name from `git config user.name`, or "the user" if that's not set. `said-on`:
  today's date, `YYYY-MM-DD`.
- `broken`: count of breaks; start at 0. `block`: true once the person accepted escalation; start at false.
- The body is at most about five lines: the rule, then `Why:`. No secrets, no copied code. If the person
  gave no reason, write the reason you understood and say so in the proposal, or ask.
- The header holds only scalars, flow lists `[...]`, one-level flow maps `{...}` and the `paths` block
  list. A file the plugin can't parse is skipped and reported at session start.

Slug: short kebab-case taken from the rule (`checkout-freeze.md`). On a clash, add `-2`.

## When a learned thing goes into `CLAUDE.md` instead

New knowledge goes into a rule file. There is one exception: if it **replaces or corrects a line already
in `CLAUDE.md`**, edit that line in place ("Use pnpm, not npm. (Franko, 2026-12-04: the lockfile is
pnpm)") instead of creating a rule that contradicts it. Likewise, a new rule that overlaps an existing
rule file updates that file. `CLAUDE.md` is otherwise left to its owner.

## When an nsit message points at something

- **"earlier `X` failed and `Y` worked"** or **"`X` keeps failing"**: only when the failure was the
  wrong command or tool for this project, not a real test failure, a typo or a flaky run (step 1). Find
  out how the project does it (package.json scripts, Makefile, README), then propose a rule scoped to the
  command that failed, for example `commands: ["npm test*"]` and `breaks-if: { run: ["npm test*"] }`
  with "Run `npm run test:unit`, not `npm test`." The why comes from what you found, never from pasted
  error output.
- **"the person has now approved "X" twice this session"**: if it was the same kind of action both
  times, propose one rule for the standing approval. Make it global (`.claude/rules/`, no `paths`, no
  `commands`): it decides whether to ask before acting, so it must be in context before any command
  runs, and a `commands` reminder would come too late. The rule spares the person that approval and
  names the actions it covers, for example "Open and merge PRs without asking first; the merge still
  goes through the permission prompt." If the person themselves asked to review each time ("suggest
  it, don't run it yet"), ask which they want instead of guessing. Never remove a safety step the
  person didn't name.
- **"this broke rule <slug>"**: undo the change unless the person asked for it. The count is already
  updated. If they did ask for it, the rule may be out of date: read the rule file, then ask once
  whether it still holds (step 2).
- **"Propose to the person turning this rule into a block"**: see "Blocks".
- **"this breaks a project rule"** (a denied action): the rule is blocked. Don't route around it with
  another tool, for example writing the file through Bash. Tell the person, with the way to lift it.

## Blocks

A block stops an action before it runs, every time, so it must match only the forbidden action.
Propose one only when the rule has, or can be given, a `breaks-if` that does that (edits to
`src/checkout/**`, running `npm test*`). Name what it stops:

> Turn '<text>' into a block, stopping edits to `src/checkout/**`? yes/no

If the rule has no such action ("explain the why in commit messages" can't be told apart from a good
commit), say once that a block can't enforce it, and propose nothing. On yes, set `block: true`, add the
`breaks-if` you named if it's missing, and tell the person how to lift it: edit or delete the rule file.

### Backing a block with a check

After a block is written, look once for a project tool that can express the same rule: a linter config
(ESLint `no-restricted-imports` or `no-restricted-paths`, Ruff or flake8 banned imports), a pre-commit
hook config, a CI grep, or a test suite. If one fits, propose the check in the next reply in this
session that carries no other proposal (never the one that confirms the block), or not at all. It is a
separate one-line proposal that names the file it changes:

> Back this block with a check: add a `no-restricted-imports` entry to `.eslintrc.json`? yes/no

- If nothing fits, say nothing. Don't suggest installing a new tool.
- Once per block. If the person declines, don't propose it again.
- The check encodes the same rule as the block. It never replaces the rule file, which keeps the
  who, when, why and the end condition. Write the check only on a typed yes, then add one line to the rule file body:
  `Backed by: <file> (<what entry>)`.

## Housekeeping at session start

When the session-start note lists **Ended**, **Stale**, **Duplicates**, **Long**, **Unused** or
**Unreadable** items, bring them all to the person early as **one** proposal, a short list with what you'd do for each.
Change nothing without a yes. On yes:

- **Ended:** first read the rule's `Backed by:` line, if it has one, then delete the rule file. Say in
  one line that the check named there (`<file>`) should go too.
- **Stale:** fix the path or command if you can tell what it became (a path that "moved to" a new location: point the line at it); otherwise remove the rule or line ("was deleted"). Read the line first: if it already describes the path as gone, removed or replaced, the line is still true, so drop that item from the proposal instead of changing the line.
- **Duplicates:** merge them into one, in place; keep the clearer wording and both reasons.
- **Long:** move the parts of `CLAUDE.md` that only apply to some files into rule files with `paths`.
- **Unused:** propose deleting the rule file (and the check on its `Backed by:` line, if any).
- **Unreadable:** fix the header so it matches the format above.

If two kept lines or rules contradict each other, include them in the same proposal: ask which one
holds, and remove or change the other.

The person may say yes to some items and no to others: do exactly what they said yes to.
