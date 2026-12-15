# Keeping a rule through a command: design

Date: 2026-12-14. Status: draft for Franko's review. Calls made by Claude rather than Franko are marked
*Claude's call*.

## Intent and why

The hackathon is over and nsit did not place. Franko wants to learn from the entry that came second
(Precedent, `BahaStriker/never-say-it-twice-starter`) and take what fits.

The comparison found one difference that matters most:

- **In Precedent, code writes the record.** A hook-approved command does the write, so it never waits on a
  permission prompt and works in `claude -p`.
- **In nsit, Claude writes the rule file with Write.** `.claude/` is a protected folder, so the person
  answers a second prompt after their typed yes, and in `claude -p` the write is refused. With no rule
  file, none of the other five jobs has anything to act on.
- **In nsit, Claude types who and when.** In Precedent the script stamps them.

Franko picked two things:

1. Keep the typed yes. A wrongly saved rule costs more at work than a missed one.
2. Approach A below: one command with flags, approved by the hook only after it has checked the yes.

This is the first of five pieces. The others (a real-session test layer, failures read from output,
compaction with `AGENTS.md` and imports, smaller extras) get their own designs.

## Goals

1. After a typed yes, a rule is written, changed, blocked or deleted with no second prompt.
2. The same works in a scripted run: `claude -p`, then `--resume` with the yes.
3. Code checks the yes. The command is approved only when a proposal was followed by a yes.
4. The script stamps `said-by` and `said-on`, picks the folder and the slug.
5. A nudge is not lost in a long turn: the Stop hook asks once.

## Non-goals

- Writing with no yes: Precedent's provisional records and its wording pattern lists.
- A single-prompt `claude -p` run keeping a rule. It has no turn for the yes.
- Edits to `CLAUDE.md` lines and to project tooling entries (`backed-by`). Claude makes those with Edit,
  as today.
- Tying the kept text to the proposal's text (approach B).
- A quote field, an index page, or any other part of Precedent's record.

## Anti-goals

- An approval that lets anything else through: a second command, a pipe, a redirect, a substitution.
- A rule written with no yes and no prompt shown.
- Any word of a prompt or a proposal in session state.
- A hook error that approves or blocks. An error means no approval and no block.
- A Stop question after every message that holds the word "don't".

## Constraints

- Python 3.9 standard library, no network, every hook fails open: as now.
- Session state holds no text (`test_state_holds_no_text.py` stays green).
- The secret guard covers the new write path.
- `${CLAUDE_PLUGIN_ROOT}` in a skill body reaches Claude already expanded. It is not in the Bash tool's
  environment (docs, 2026-12-14).

### Platform facts to prove first

Read from the Claude Code docs on 2026-12-14 and from Precedent's notes (their probe ran on 2.1.308; this
Mac has 2.1.336). The build starts with a throwaway plugin that proves each one, in an interactive session
and in `claude -p`, both in the default permission mode:

| Fact | Source | Found on 2.1.336 |
|---|---|---|
| A PreToolUse `permissionDecision: "allow"` runs a Bash command with no prompt | docs; Precedent's probe | True. The command ran, no prompt showed. Seen in `claude -p` (`permission_denials` empty) and in the interactive run (no prompt on screen; both with `permission_mode` "default" in the hook input). |
| A script started by that command can write under `.claude/` | Precedent's probe only; the docs don't say | True. `.claude/rules/probe.md` was written in both runs. |
| Stop input has `last_assistant_message` and `stop_hook_active` | docs | True, in both. It also has `background_tasks` and `session_crons`. |
| Stop's `{"decision": "block", "reason": "..."}` gives Claude one more round | docs | True, in both. A second Stop followed with `stop_hook_active` true and `last_assistant_message` "done". |
| A deny or ask rule in the person's settings still wins over a hook's allow | docs | True for deny, in `claude -p` only. With `Bash(python3:*)` denied, the hook still answered allow, the command was refused and the file was not written. Ask rules not checked. Not checked interactively. |
| `claude -p --resume` keeps the `session_id` the hooks saw in the first run | not checked | True, in `claude -p`. The hooks and the result carried the same `session_id` in both runs. |
| Whether `CLAUDE_PROJECT_DIR` is in the Bash tool's environment | not checked | No, in both. The script printed `CLAUDE_PROJECT_DIR in env: False`. |
| Whether a turn that starts without a prompt (a background task ending) fires UserPromptSubmit | not checked | Not checked. |

In the interactive run, the first try started in "auto" mode (the status line said so) and was not used. The
run in the table was in manual (default) mode. The probe's Stop hook answered once per session.

If one of the first two is false, stop and bring it to Franko. Nothing below works without them. If
`--resume` gives a new `session_id`, goal 2 is out of reach as designed: bring that to Franko too.

## Approaches

**A. One command with flags; the hook checks the yes (picked).** After the yes, Claude runs
`nsit.py keep` with the rule's parts as flags. The script builds the file. The hooks note, as flags
without text, that a proposal was followed by a yes, and approve the command only then.

- For: state stays free of text. "Yes, but only for `src/`" works, because Claude writes the command
  after reading the reply.
- Against: Claude could word the kept rule differently from the proposal.

**B. Claude drafts; the hook writes.** The proposal runs `nsit.py propose`, the draft waits in session
state, and the prompt hook writes the file when the yes arrives.

- For: what was proposed is exactly what is kept.
- Against: draft text sits in session state, and a changed yes needs a second round.

**C. The whole file through a heredoc (dropped).** Least change to the skill, but approving a command
with a heredoc in it means proving nothing else rides along.

Franko picked A.

## The commands

Two new verbs in `solution/scripts/nsit.py`, next to `broke`, `list` and `until-check`.

### `keep`

Creates a rule, or changes one when `--slug` names a rule that exists.

| Flag | Meaning |
|---|---|
| `--text` | The rule, one or two lines. Needed for a new rule. |
| `--why` | The reason. Needed for a new rule. |
| `--paths` | A glob; may repeat. |
| `--commands` | A command glob; may repeat. |
| `--breaks-edit`, `--breaks-run` | Globs for `breaks-if`; may repeat. |
| `--check` | One line of Python, the body of `test(lines, i)`. Needs `--breaks-edit`. |
| `--until` | `date=`, `merged=`, `exists=`, `gone=` or `when=`, then the value. |
| `--backed-by` | The project file that holds a team rule's check. |
| `--global` | Put a rule that has `commands` in `.claude/rules/` (the how-to rule from a failed command). |
| `--block` | Set `block: true`. |
| `--slug` | The rule to change. A name no rule has, given with `--text`, makes a new rule under that name. Without it, a new rule gets a slug from its text, `-2` on a clash. |

What the script does:

- **Folder.** `paths`, or neither `paths` nor `commands`, or `--global`: `.claude/rules/`. Otherwise
  `.claude/learned/`. Same rule as the skill has now.
- **Stamp.** `said-by` from `git config user.name`, else "the user". `said-on` from the clock. A new rule
  starts with `broken: 0` and `block: false`.
- **Format.** The file reads the same as the one in the README: `paths` as a block list, the body as the
  rule and then `Why:`.
- **Check file.** `--check` writes `.claude/checks/<slug>.py` from the fixed template (`import re`, then
  `def test(lines, i):` with the given line) and names it in `breaks-if`. The existing scan runs on it
  first.
- **A change.** Only the fields given are rewritten, the rest stays byte for byte (`set_fields`). `--text`
  or `--why` replaces the body. *Claude's call:* the stamp is renewed only when `--text` is given.
- **Output.** One line saying where the rule went, for Claude to pass on.

It refuses, writes nothing and prints one line why, when:

- a value holds a secret (`find_secret`, the guard's own message);
- `--until merged=<branch>` names a branch that is missing or already counts as merged (the
  `until-check` logic); the line says to use `when=`;
- `--check` comes without `--breaks-edit`, or the check fails the scan;
- `--block` would leave the rule with no `breaks-if`, or the rule has `backed-by`;
- `--slug` names no rule and no `--text` came with it;
- *Claude's call:* `--text` targets a file whose body is longer than five lines. That is a hand-written
  file; Claude edits it by hand, as today.

### `drop`

`nsit.py drop <slug>` deletes the rule file. It also deletes the check file the rule names, unless
another rule names it too. It leaves a `backed-by` entry alone: Claude removes that with Edit.

## The yes gate

Three hooks share a little session state: what the last reply proposed, and whether this turn began with
a yes to it. No text is kept. Rule slugs are, as session state already holds them.

| Hook | What it does |
|---|---|
| Stop | Notes what the reply just finished proposed: a new rule, and the slugs of the existing rules it names. Clears the note when the reply ends with no proposal. Clears `approved`. |
| UserPromptSubmit | Sets `approved` when a proposal is noted and the message is a yes. Any other message clears `approved`. The proposal note stays until the next Stop, so the gate knows what the yes covers. |
| PreToolUse | Approves a Bash command that is one `keep` or `drop` call the yes covers. |

**What counts as a proposal** (*Claude's calls*):

- The reply ends with it. A proposal closes with `yes/no`, and nothing but blank lines follows. A reply
  that goes on to ask something else has proposed nothing, as far as the gate goes.
- It opens the way the skill words it: `Keep as a rule:`, `Turn '...' into a block`, `Back '...' with a
  check`. The housekeeping proposal gets a fixed first line in the skill, so the hook can see it.
- A proposal about a rule that exists names its file (`.claude/rules/<slug>.md`). The skill says so for
  block, check, change and housekeeping proposals. The hook notes the slugs of existing rules named from
  the proposal's first line to the end of the reply.

**What counts as a yes** (*Claude's call*): the message starts with `yes`, `y`, `yep`, `yeah`, `ok`,
`okay`, `sure`, `do it` or `go ahead`, any case, punctuation ignored, and holds none of `no`, `not`,
`don't`, `never mind`, `wait`, `actually`, `stop`, `cancel` as words. "Yes, but only for `src/`" counts.
"Ok, actually no" and "yes, but not for tests" do not: they get Claude Code's own prompt.

**What the yes covers:**

- `keep` that makes a new rule (no `--slug`, or a `--slug` no rule has): only after a `Keep as a rule:`
  proposal.
- `keep --slug X` for a rule that exists, and `drop X`: only when the proposal named `X`.
- Housekeeping names several rules, and one yes covers a `drop` or a change for each of them. That is
  intended: the skill brings housekeeping as one proposal.
- The text of a new rule is not tied to the proposal. That is the stated cost of approach A.
- `approved` lasts from the yes to the Stop of that turn. A rule plus its block pass on one yes. A turn
  that starts with no prompt is never approved.

**One call, nothing else:**

- The command is split the way a shell would. Plain words, quoted strings and `'\''` for an apostrophe
  are fine. Anything else a shell would act on means no approval from the hook.
- The words must be `python3`, a path that resolves to the running hook's own `nsit.py`, a verb, then
  known flags with their values (for `drop`, one slug).
- The project must be the same one. The hook works out which root the command would write to, the way
  the CLI does from the call's `cwd`, and approves only when that is the root the hook itself reads.

**When the hook does not approve:**

- The command goes to Claude Code's own permission check. In an interactive session the person sees the
  prompt, as today. Being strict costs a prompt, never a rule.
- Any doubt means no approval: state that can't be read, a turn interrupted before Stop ran, a command
  that can't be parsed.

**Secrets:**

- The hook denies a `keep` whose words hold a secret, whether or not `approved` is set. Same function as
  the guard (`find_secret`, with the project's `.env` values), same message: the kind of finding, never
  the value.
- `keep` runs the same check itself and refuses, for a call that reached it another way.

**Other verbs** (*Claude's call*): `broke`, `list` and `until-check` are approved always, by the same
one-call test. They write no rule text; `broke` bumps a count the hooks already bump unasked.

**Not a break:** `keep` and `drop` write under `.claude/`, which never counts as breaking a rule.

## The Stop hook

A new entry in `hooks/hooks.json`, built like the other five. It notes what the reply proposed (above) and it is
the backstop for a lost nudge.

It keeps Claude from stopping, once, when all of these hold:

- the prompt hook nudged at the start of this turn (a flag);
- at least three edits or commands ran in this turn (the calls PreToolUse already sees; it counts them,
  and the prompt hook resets the count and the nudge flag);
- the reply holds no proposal line;
- `stop_hook_active` is false.

The reason it gives: "nsit: the person's message at the start of this turn may have stated a decision,
correction or reason. If it is worth keeping, propose it now in one line (remember skill). If not, end
without mentioning this."

*Claude's call:* the threshold of three. In a short reply the nudge stands right above Claude's answer.
It is in long turns that it gets lost. The cost is one more model round on a long turn whose prompt held
a decision word and that Claude rightly judged not worth keeping. The threshold is one named constant.
Count how often the backstop fires in the live run at the end, and raise it if it fires on most turns.

## The skill and the README

- **Step 5 of the skill** runs `keep` (or `drop`) and passes on the line it prints. Claude no longer
  writes files in `.claude/rules/`, `.claude/learned/` or `.claude/checks/` with Write.
- **One exception** (*Claude's call*): a check that needs more than one line is written with Write, as
  today, and named with `--breaks-edit` plus a plain header edit.
- **Values go in single quotes**, with `'\''` for an apostrophe. Rule text often holds backticks, which a
  shell runs inside double quotes.
- **The skill gets shorter.** Slug, folder, stamp and the `merged:` pre-check move into the script. The
  format section stays, as a reference for reading a rule file.
- **The README** changes in "Using it", "What it writes, and where", "Hooks" and the test count. The
  line about `claude -p` refusing the write goes. So does "the scripts only ever change the `broken:`
  count": it now says what `keep` and `drop` write, and that they run only after a yes.

## What stays as it is

Break counting, reminders, holds, blocks, the check-file runtime, the housekeeping scan, the secret
guard's patterns, `/nsit:rules`.

## Tests

The existing harness: the real `nsit.py`, hook JSON on stdin or a CLI call, a throwaway git project.

- `keep` writes a file the hooks then act on: a later PreToolUse holds, counts or blocks by it.
- Folder, slug clash, stamp from git, `paths` as a block list.
- A change leaves every other line byte for byte.
- Each refusal writes nothing.
- `drop` removes the rule and its check, and keeps a check another rule names.
- The gate approves: a proposal, then a yes, then the matching call.
- The gate does not approve: a yes with no proposal; a proposal then "no" or "ok, actually no"; a reply
  that asks something else after the proposal; a slug the proposal did not name; a chained command; a
  call from a folder that resolves to another root; a call after that turn's Stop.
- A secret in a `keep` is denied with `approved` set.
- The session file holds no text after all of the above.
- Stop: fires once; not with a proposal in the reply; not under three tool calls; not when
  `stop_hook_active`; fails open.
- Unit tests only for the shell-word split, as parser edge cases.

No automated live sessions in this piece; that is the next one. The build ends with one live run by hand
through `./try-plugin`, on a copy outside the home folder: interactive, and `claude -p` then `--resume`.

## Build order

0. The probe for the platform facts.
1. `keep` and `drop`.
2. The yes gate.
3. The Stop backstop.
4. The skill and the README.
5. The live run.

## Left to the builder

- Flag spellings, error wording, module layout inside `nsitlib/`.
- The exact pattern for a proposal line, and yes words beyond the list.
- How a `when=` value with spaces is passed.
- The names of the state flags and the threshold constant.
- Whether the probe's findings are added to this doc or to a notes file.

## As built

2026-12-15. What differs from the design above, and what the live runs showed. Each difference is a call
Claude made during the build.

### Differs from the design

**Proposals**

- A proposal has an exact shape, or the hook doesn't see it. A new rule, a block, a check or a change is one
  line, the last line of the reply, outside a code block: `Keep as a rule: …`, `Turn '…' … into a block` or
  `Back '…' … with a check`, ending in `yes/no`.
- A deletion always uses the housekeeping form: the line `nsit housekeeping:`, list items that name the rule
  files, then `yes/no` alone. `drop` is approved only after that form. The design let any proposal that
  named the rule approve its `drop`, so a yes to a block would have covered a delete.
- A new rule gets all its flags in the one `keep` call. A second `keep --slug` on a rule made in the same
  turn isn't covered and shows Claude Code's own prompt.

**The yes**

- It counts once per proposal, for that turn, ten minutes at most (`APPROVAL_SECONDS`). The hook can't see
  a turn that starts with no prompt, so time is the limit.
- While a person is typing, a yes within two seconds of the reply doesn't count (`SETTLE_SECONDS`): it was
  typed before they could read the proposal. A `claude -p` run has no such wait.
- A question mark or a take-back word ("nope", "nevermind", "hold on") means it is no yes.

**The gate's state**

- It has its own file per session, written only by Stop and UserPromptSubmit. The tool-call count is a
  file that PreToolUse appends one byte to. The plan put both in the session file, where a late save could
  bring an approval back.

**Never approved**

- A call from a subagent.
- A call that would touch a path that resolves outside `<root>/.claude/` (a linked rule file or folder).
- A script path with `..` in it.

`nsit.py` now loads its package from its real path. Before, a link to it beside a fake `nsitlib/` ran the
fake code, and `list` is approved always.

**`keep`**

- `--text` or `--why` on an existing rule is refused when the body holds more than the rule and its why.
  The design said "longer than five lines", which still dropped lines.
- `--until` on a change replaces the end condition. `--global` on a change is refused.
- `--check` on a change replaces the rule's own check file.
- The header parser now reads a backslash inside double quotes as an escape, as YAML does.

**Stop**

- The question is not asked in a `claude -p` run. There the last message is the output, and the extra
  round replaced the answer with a closing line. So goal 5 holds only when a person is there.
- `hooks.json` holds seven hooks now. The design's "the other five" miscounted.

Both `claude -p` exceptions read `CLAUDE_CODE_SESSION_ATTENDED`: `0` in `claude -p`, `1` in a terminal, as
seen on 2.1.336. It is not documented. If it goes away, both fall back to the stricter behaviour.

### Live runs

On 2.1.336, default permission mode, a throwaway project under `/Users/Shared/`.

- **Scripted:** `claude -p`, then `--resume` with `yes`, chained with no pause. The first reply ended with
  the proposal. The yes wrote the rule file with `paths`, `until: { merged: "redesign" }`, `said-by` from
  git and the date, with no permission denial. "delete that rule again" gave the housekeeping form and
  deleted nothing; the next yes deleted the file.
- **Interactive**, driven with `expect`: typing `yes` ran `keep` with no prompt, and the rule was written.
- **Stop question:** asked in two turns, one interactive and one `claude -p` run from before it was made
  silent there. In the other turns whose prompt held a decision word, the reply ended in a proposal or
  fewer than three tool calls ran. Claude answered with one closing line and didn't mention the hook.
  `STOP_AFTER_TOOL_CALLS` stays at 3.
- The hook input's `cwd` follows the shell after a `cd`, and a subagent's tool call carries `agent_id`.

### Not settled

- **A session started in a subfolder of a repository.** The hooks read the folder the session started in.
  The CLI writes to the nearest folder up that has `.git` or `.claude/`. The yes then approves nothing, and
  a rule kept through Claude Code's own prompt lands where the hooks don't read. The hook says so in a
  context line. Making the two agree is a design call for Franko.
- **A yes typed ahead** was not reproduced live. The two-second rule guards against it unproven.
- **Shell options.** With zsh global aliases, `set -k`, `MAGIC_EQUAL_SUBST` or `RC_QUOTES` set, an unquoted
  word can mean something else than the hook read. The skill quotes every value.
- **Still not checked:** an ask rule against a hook's allow, a deny rule in an interactive session, and
  whether a turn that starts with no prompt fires UserPromptSubmit.
