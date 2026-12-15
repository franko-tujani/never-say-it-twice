---
name: remember
description: Use when the person states a decision, a correction, a reason why something is done a certain way, or a temporary constraint worth keeping for later sessions, when the person asks to change or delete a kept rule, when the person says a kept rule was broken again, when a command turned out to be the wrong one for this project and another one worked, or when an nsit hook message points at a failure or a broken rule.
---

# Remember

Turn what the person decided into a rule file, so they never have to say it twice. The nsit hooks only
nudge; the judgement is yours. Nothing is written without the person's typed yes, and then the `keep`
command writes it, not you.

## The six steps

1. **Decide whether it's worth keeping.** Keep things that will matter in a later session. Skip one-off
   instructions for the current task. If it isn't worth keeping, say nothing about the skill or the nudge.
2. **Read the existing `CLAUDE.md`, `.claude/rules/` and `.claude/learned/`.** If a line or rule already
   covers it, open the rule file and suggest only changes to fields it doesn't already have (an `until`,
   a `breaks-if`), never ones it already carries:
   - **Same rule, broken again** (the person points out something a kept rule forbids): run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/nsit.py" broke <slug>`.
     At 2 or more, propose a block (see "Blocks"). Skip this when an nsit message already said "this
     broke rule <slug>" (the hook counted it), and for a rule with `backed-by` (the project's tooling
     reports it). A `CLAUDE.md` line has no count; if it keeps being broken, offer to move it into a rule.
   - **Changed or contradicted:** change that rule in place (`keep --slug`), or edit that `CLAUDE.md`
     line in place ("Use pnpm, not npm. (Franko, 2026-12-04: the lockfile is pnpm)"); never add a second
     one. A hand-written file that only covers the same folder is no overlap: the new rule gets its own
     file. `CLAUDE.md` is otherwise left to its owner.
   - **Deleted:** propose it in the housekeeping form; `drop` deletes the rule and its check file.
3. **Pick the scope:** files: `--paths`; commands: `--commands`; neither: no scope flag (global).
   - An action that breaks it, if a glob can name it (a freeze, a command to avoid): `--breaks-edit` or
     `--breaks-run`. A rule about text in a file ("no `console.log` in the state code") gets none yet:
     an edit glob alone would count every edit there as a break.
   - An end condition, if the person gave one: `--until`.
   - A file outside the project (`~/.config/...`): no `--paths`, no `--breaks-*`, since the hooks see
     edits inside the project only; say in the proposal it can be remembered but not counted or blocked.

   3a. **No check yet.** A new rule gets no check and no `backed-by`. A check comes when the rule has been
   broken twice (see "Blocks"), or now if the person asks for one ("enforce it", "add a check"): follow
   "Checks" and name it in the proposal. For a rule a glob names, "block it" needs no check: give
   `--block` as well as the `--breaks-*` flag, with "and block <what it stops>" in the proposal.
4. **Propose in one line and wait for a typed yes.** Don't lean on Claude Code's permission prompt,
   which doesn't show in accept-edits or bypass mode. The line reads
   "Keep as a rule: '<text>' (for <paths, commands or everywhere>[, ends when <until>])? yes/no", e.g.:

   > Keep as a rule: 'Leave the checkout page alone' (for `src/checkout/**`, ends when `redesign` is merged)? yes/no

   One proposal per reply, one yes per decision. No answer, or anything but yes, means nothing is
   written. Don't re-propose something the person declined in this session.
5. **On yes, run `keep` (or `drop`), then pass on the line it prints.** Nothing more: no install, no test
   run, no commit, unless the person asks. If the answer changes the proposal ("yes, but only for
   `src/`"), run `keep` with what they said. Never write or edit files in `.claude/rules/`,
   `.claude/learned/` or `.claude/checks/` with Write or Edit, except as "By hand" below says.
6. **Never write a secret, a token, a password or an `.env` value.** Write where it lives instead
   ("the API key is in `.env` as `PAYMENT_KEY`"). `keep` refuses a value that holds one.

## The proposal line

After the person's yes, a hook runs the command with no permission prompt, but only when your reply
ended with a proposal it recognises. Otherwise the person gets Claude Code's prompt as well.

- One line, the last non-blank line of the reply, outside any code block, ending in `yes/no`. Nothing
  after it: no second question, no sign-off. Finish what the person asked first.
- It opens with `Keep as a rule:` (a new rule, or a change to one), `Turn '<text>' ... into a block` or
  `Back '<text>' ... with a check`.
- A proposal about a rule that exists names its file as a whole path in backticks on that line:

  > Keep as a rule: 'The API client lives in `src/api/`' (for `src/api/**`, changing `.claude/rules/api-client.md`)? yes/no

- **Deleting a rule always takes the housekeeping form**, also when the person asked for it: a line that
  is exactly `nsit housekeeping:`, then only list items, one line each (`- ...`), each naming the rule
  file it is about, then a last line that is `yes/no` alone (example under "Housekeeping"). Only this
  form lets `drop` run. Its yes also covers a `keep --slug` change to each rule it names.
- One yes covers every matching command until the end of that turn, ten minutes at most. Run them
  yourself, not in a subagent. Give a new rule everything in the one `keep` that makes it: a second
  `keep --slug` on a rule made this turn is not covered and shows Claude Code's own prompt.
- When the answer is not a plain yes ("yes to 1 and 3, not 2"), run what they agreed to; the command
  may show Claude Code's own prompt, which is fine.

## The commands

Each is one Bash call, run from the project, not from inside a nested repository:

| Flag | Value |
|---|---|
| `--text` | The rule, one line. Needed for a new rule. |
| `--why` | The reason, one line. Needed for a new rule. |
| `--paths`, `--commands` | A file glob, a command glob. Repeat the flag for more. |
| `--breaks-edit`, `--breaks-run` | Globs for `breaks-if`. Repeat the flag for more. |
| `--check` | One line of Python, the body of `test(lines, i)`. Needs `--breaks-edit` (now or in the rule). |
| `--until` | `date=YYYY-MM-DD`, `merged=<branch>`, `exists=<path>`, `gone=<path>` or `when=<free text>` |
| `--backed-by` | The project file that holds a team rule's check. |
| `--global` | Put a rule with `--commands` in `.claude/rules/` (the how-to rule from a failed command). |
| `--block` | Set `block: true`. No value. |
| `--slug` | The rule to change (lower-case letters, digits, `-`). A name no rule has, with `--text`, names a new rule. |

- **One call, nothing else.** No `cd ... &&`, no pipe, no redirect, no `;`, no second command, no
  `NAME=value` in front, no line break. The hook approves nothing more.
- **Quoting.** Every value in single quotes, globs too; an apostrophe is `'\''`. Never double quotes
  around a value: a shell runs backticks and `$` inside them. No empty value.

The examples, in order: a rule for files, with an end; a rule for a moment (goes to `.claude/learned/`);
a how-to rule; a block on a rule that exists, adding the `breaks-if` it lacked; a new rule with a one-line
check, and a new team rule, each under the name its proposal gave; a deletion after housekeeping.

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/nsit.py" keep --text 'Leave the checkout page alone until the redesign branch is merged.' --why 'the redesign rewrites it; edits now mean merge conflicts.' --paths 'src/checkout/**' --breaks-edit 'src/checkout/**' --until 'merged=redesign'
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/nsit.py" keep --text 'Explain the why in every commit message.' --why 'the log is the team'\''s only record of decisions.' --commands 'git commit*'
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/nsit.py" keep --text 'Run the tests with `make unit`; `make test` is retired.' --why 'the Makefile dropped the test target when the suites were split.' --commands 'make test' --breaks-run 'make test' --global
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/nsit.py" keep --slug checkout-freeze --breaks-edit 'src/checkout/**' --block
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/nsit.py" keep --slug no-console-log --text 'No `console.log` in the state code.' --why 'state logs flood the test output.' --paths 'src/lib/state/**' --breaks-edit 'src/lib/state/**' --check 'return "console.log(" in lines[i]' --until 'date=2027-01-31'
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/nsit.py" keep --slug local-today --text 'Use `localToday()`, not `toISOString()`.' --why 'dates show in the user'\''s time zone.' --paths 'src/**' --backed-by 'tools/agent/rules.ts'
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/nsit.py" drop checkout-freeze
```

`keep` picks the folder (`--paths`, `--global` or no scope: `.claude/rules/`; only `--commands`:
`.claude/learned/`) and the slug (from the text, `-2` on a clash), stamps `said-by` and `said-on`, and
prints `kept: <file>`. With `--slug` naming a rule that exists, it changes only what you give and prints
`changed: <file>`: `--text` or `--why` replaces that part of the body (`--text` renews the stamp), a list
flag replaces that list, `--until` replaces the end condition, `--block` sets `block: true` for good.
`--check` writes `.claude/checks/<slug>.py` and names it; an existing file of that name is replaced only
if this rule alone names it, else `keep` refuses. `drop <slug>` deletes the rule file, and the check file
it names unless another rule names it too; a `backed-by` entry you remove from the project file with Edit.

A refusal is one line starting `nsit`; nothing was written. Fix the flags and run it again, never fall
back to Write. A refused `--until merged=<branch>` becomes `--until 'when=<branch> is merged'`.

**By hand**, with Edit or Write (Claude Code asks the person itself), only:

- a rule `keep` says to "change by hand" or calls "not a rule nsit can read", or whose file name has capitals,
  `_` or `.`; delete one of those by hand too;
- a check longer than one line: run `keep` with `--breaks-edit` first, then write
  `.claude/checks/<slug>.py` and add `check: "<slug>.py"` to the rule's `breaks-if`.

## Rule file format

For reading a rule; `keep` writes them.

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

- `paths` is the only field Claude Code reads: a `.claude/rules/` file loads when a matching file is
  touched, or in every session when it has no `paths`. The other fields are the plugin's own.
- `commands`: once per session, a matching Bash command gets the rule's text; a rule in
  `.claude/learned/` holds that command once. Moments are commands: "before committing" → `git commit*`.
- `breaks-if`: `edit` covers Edit and Write. `until`: `merged` means into the default branch, or no ref
  left; `when` is free text the reminder shows, so Claude can ask.

## Checks

For a rule code can check, when the person asks for a check or the rule has been broken twice. Who the
rule is for decides where the check lives:

- **A team convention** (anyone on the project should follow it, no `until`): a tool the project already
  has, in this order: a project file of agent or content rules (like `tools/agent/rules.ts`), the linter
  config (ESLint `no-restricted-syntax` or `no-restricted-imports`, Ruff `banned-api`, .NET
  `BannedSymbols.txt`), an architecture or convention test, a pre-commit or CI grep. Put the check
  there with Edit, with the rule's slug in a comment, and give the rule `--backed-by '<file>'` (a new
  rule: in its one `keep`, with `--slug`). nsit doesn't count a team check: no `--breaks-*`.
- **No fitting tool, a rule with `until`, or an agent-only rule about text a glob can't say:** an nsit
  check file. A temporary rule shouldn't add and then remove team tooling. Never propose installing a tool.
- **Not checkable** ("explain the why in commit messages"): no check; say so once.

The proposal names the check ("checked by a new entry in `tools/agent/rules.ts`"), and shows a check
file's line, since the yes covers the code. A new rule with a check takes the name the proposal gives
it (`--slug`):

> Keep as a rule: 'No `console.log` in the state code' (for `src/lib/state/**`, ends on 2027-01-31), checked by `.claude/checks/no-console-log.py`: `return "console.log(" in lines[i]`? yes/no

A check file is `import re` and `def test(lines, i):` around your line: `lines` is the whole file after
the edit, `lines[i]` an added line; return True for a break. It may use only `re` and the methods of
strings, lists, dicts, patterns and matches, no `open` or `eval`. Comment lines aren't checked; a line
holding `nsit-ok: <slug>` is exempt. Only edit tools are checked, not Bash writes. Write the entry or run
`keep`, nothing more.

## When a command was the wrong one for this project

A command didn't work here and another one did (`make test` is retired, `make unit` works): an nsit
message says so, or you see it yourself (a piped `make test 2>&1 | tail` hides its exit code from the
hooks). Only when it was the wrong command or tool, not a real test failure, a typo or a flaky run. Find
out how the project does it (package.json scripts, Makefile, README) and propose a rule saying how the
task is done here, `--global` so the next session has it before it picks a command, with `--commands`
and `--breaks-run` for the command that failed. The glob must not match the command that works
(`make test-unit` needs `'make test'`, not `'make test*'`). The why comes from what you found, never
from pasted error output.

## When an nsit message points at something

- **"an earlier `test` command failed and `Y` worked"** or **"`X` keeps failing"**: see above.
- **"the person sent the same short reply twice this session"**: act only if both were approvals of the
  same kind of action (not a refusal, not an answer to a question). Then propose one global rule (no
  `--paths` or `--commands`: it must be in context before any command runs) naming the actions it
  covers: "Open and merge PRs without asking first; the merge still goes through the permission
  prompt." If they asked to review each time, ask which they want. Never remove a safety step the
  person didn't name.
- **"this broke rule <slug>"**: undo the change unless the person asked for it (the count is updated).
  If they did, the rule may be out of date: read it, then ask once whether it still holds.
- **"Propose to the person turning this rule into a block"**: see "Blocks". Propose it as the last line
  of that same reply, also when the person asked for those edits themselves: the yes or no is theirs.
- **"before this command, a project rule applies"** (a command held once): do what the rule asks, then
  run the command again; it is held once per session, not blocked.
- **"this breaks a project rule"** (a denied action): the rule is blocked. Don't route around it with
  another tool, for example writing the file through Bash. Tell the person, with the way to lift it.

## Blocks

A block stops an action before it runs, every time, so it must match only the forbidden action.
Propose one only when the rule has, or can be given, a `breaks-if` that does that (edits to
`src/checkout/**`, running `npm test*`). Name what it stops, and the rule's file:

> Turn 'Leave the checkout page alone' (`.claude/rules/checkout-freeze.md`) into a block, stopping edits to `src/checkout/**`? yes/no

For a rule with a check file, the block stops only edits that add a line the check flags. A rule about
text in a file with no check yet gets one at 2 breaks ("Checks" says where), and one yes covers both:

> Back '<text>' (`.claude/rules/local-today.md`) with a check: a new entry in `tools/agent/rules.ts`? yes/no

> Turn '<text>' (`.claude/rules/no-console-log.md`) into a block, stopping edits to `src/lib/state/**` that add a line `.claude/checks/no-console-log.py` flags: `return "console.log(" in lines[i]`? yes/no

On yes: `keep --slug <slug> --block`, adding any `--breaks-edit`, `--breaks-run` or `--check` you named,
and say how to lift it: set `block: false` in the rule file, or delete it. For a team check: the entry,
then `keep --slug <slug> --backed-by '<file>'`, no block. A rule with no such action ("explain the why in
commit messages"): say once that a block can't enforce it.

## Housekeeping at session start

When the session-start note lists **Ended**, **Stale**, **Duplicates**, **Long**, **Unused** or
**Unreadable** items, bring them all to the person early as **one** proposal in the housekeeping form,
as plain lines in your reply, not in a code block. Change nothing without a yes.

```
nsit housekeeping:
- Delete `.claude/rules/checkout-freeze.md`: it ended (redesign is merged).
- Point `.claude/rules/api-client.md` at `src/api/`: `src/client/` moved there.
yes/no
```

On yes:
- **Ended** and **Unused:** `drop <slug>`. When the item names a project entry after "backed by", find
  it in that file by the rule's slug and remove it with Edit.
- **Stale:** fix the path or command if you can tell what it became (`keep --slug <slug>` with `--text`
  or `--paths`, or Edit for a `CLAUDE.md` line); otherwise drop the rule or remove the line. If the line
  already says the path is gone, removed or replaced, it is still true: leave it out of the proposal.
- **Duplicates:** `keep --slug` on the one you keep (the clearer wording, both reasons), `drop` the other.
- **Long:** move the parts of `CLAUDE.md` that only apply to some files into rules with `--paths`. The
  housekeeping yes doesn't cover a new rule, so `keep` may show Claude Code's own prompt.
- **Unreadable:** by hand: fix the header to match the format above, or the check (fix it, remove it
  and its `check` key, or create the file the rule names).

If two kept lines or rules contradict each other, include them in the proposal: ask which holds, and
change the other. If the person says yes to some items and no to others, do exactly what they said yes to.
