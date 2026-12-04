---
name: remember
description: Use when the person states a decision, a correction, a reason why something is done a certain way, or a temporary constraint worth keeping for later sessions, or when an nsit hook message points at a failure or a broken rule.
---

# Remember

Turn what the person decided into a rule file, so they never have to say it twice. The nsit hooks only
nudge; the judgement is yours. Nothing is written without the person's typed yes.

## The six steps

1. **Decide whether it's worth keeping.** Keep things that will matter in a later session. Skip one-off
   instructions for the current task.
2. **Read the existing `CLAUDE.md`, `.claude/rules/` and `.claude/learned/`.** If a line or rule already
   covers it:
   - **Same rule, broken again:** run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/nsit.py" broke <slug>`.
     At 2 or more, propose a block (step 5). Skip this when an nsit message already said "this broke
     rule <slug>": the hook has counted that break.
   - **Changed:** replace that line or rule in place, never add a second one.
3. **Pick the scope:**
   - files: `paths`
   - commands: `commands`
   - neither: global (no `paths`)
   - The scope decides the folder, as set out under "Rule file format".
   - an action that breaks it, if one can be checked: `breaks-if`
   - an end condition, if the person gave one: `until`
4. **Propose in chat in one line and wait for a typed yes.** Don't lean on the edit permission prompt,
   which doesn't show in accept-edits or bypass mode. The line reads:

   > Keep as a rule: '<text>' (for `src/checkout/**`, ends when `redesign` is merged)? yes/no

   One proposal per decision. Never more than one rule proposal per reply. No answer, or anything but
   yes, means nothing is written.
5. **On yes, write the file (or edit the line), then say where it went in one line.** For a block
   proposal, set `block: true` and add `breaks-if` if it's missing.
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
    Write `merged:` only when that branch exists right now: run
    `git branch -a --list '<branch>' 'origin/<branch>'`; any line of output means it does. Otherwise
    use `when:`, so a branch that isn't created yet can't end the rule at once.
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

- **"earlier `X` failed and `Y` worked"** or **"`X` keeps failing"**: find out how the project does it
  (package.json scripts, Makefile, README), then propose a rule scoped to the command that failed, for
  example `commands: ["npm test*"]` and `breaks-if: { run: ["npm test*"] }` with "Run
  `npm run test:unit`, not `npm test`." The why comes from what you found, never from pasted error output.
- **"this broke rule <slug>"**: undo the change unless the person asked for it. The count is already
  updated.
- **"Propose to the person turning this rule into a block"**: propose it in one line:

  > Make '<text>' a block, so the edit or command is stopped before it runs? yes/no

  On yes, set `block: true`, add `breaks-if` if it's missing, and tell the person how to lift it: edit
  or delete the rule file.

## Housekeeping at session start

When the session-start note lists **Ended**, **Stale**, **Duplicates**, **Long** or **Unreadable**
items, bring them all to the person early as **one** proposal, a short list with what you'd do for each.
Change nothing without a yes. On yes:

- **Ended:** delete the rule file.
- **Stale:** fix the path or command if you can tell what it became; otherwise remove the rule or line.
- **Duplicates:** merge them into one, in place; keep the clearer wording and both reasons.
- **Long:** move the parts of `CLAUDE.md` that only apply to some files into rule files with `paths`.
- **Unreadable:** fix the header so it matches the format above.

The person may say yes to some items and no to others: do exactly what they said yes to.
