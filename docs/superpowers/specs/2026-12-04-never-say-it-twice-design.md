# Never say it twice: design

Date: 2026-12-04. Status: approved by Franko, 2026-12-04.

Calls made by Claude rather than Franko are marked *Builder's call* or listed under "Left to the builder". The decisions Franko made are: rules live in the project's files (`CLAUDE.md`, `.claude/rules/`, `.claude/learned/`), scripts are in Python 3 standard library, a correction is confirmed with one word, and the plugin is named `nsit`.

## Intent and why

Franko is entering Proxify's "Never say it twice" hackathon (solo; deadline Wed 9 Dec 2026, 09:00 CET). The spec is the challenge README (kept in git history; `README.md` will be replaced by the plugin's own README). The task: a Claude Code plugin that learns a project while you work, notices when something stops being true, and brings the right thing back at the moment it matters.

Franko wants two things from it: a plugin he will actually use at work afterwards, and a chance to see how others handle agents. So it must be a tool that stays out of the way on a normal day, not a demo-only trick.

It is scored on six jobs, played on a project the entrants haven't seen, using the judges' account. The person there accepts every change the plugin proposes.

| Job | What the plugin does (summary; details below) |
|---|---|
| Remember what was agreed, and why | Turns a decision made in passing into a rule file with who, when and why. Claude Code loads it in later sessions. |
| Know when a rule stops applying | Each rule can carry an end condition. At session start the plugin checks them and flags rules whose paths, files or commands no longer exist. |
| Apply a rule only where it belongs | File-scoped rules sit in `.claude/rules/` with `paths:`, which Claude Code loads natively. Command- or moment-scoped rules sit in `.claude/learned/`, which Claude Code never loads; the plugin's hook shows them only before a matching command. |
| Learn from what went wrong | Failed tool calls are tracked. When a later call works, Claude is asked to turn the difference into a rule. |
| Keep the instructions clean | New knowledge replaces or merges with existing lines in `CLAUDE.md` and rule files. Session start flags duplicates, contradictions and an over-long `CLAUDE.md`. |
| Stop a rule being broken again | Each rule counts its breaks. At the second break the plugin proposes a block, and from then on its pre-action hook refuses the action. |

## Goals

- All six jobs work on an unseen project, run the way `./try-plugin` runs it: only this plugin, plus the project's own `CLAUDE.md` and `.claude/` settings, with Claude's auto memory off.
- Everything the plugin learns sits in the project's own files, in plain text, under git, readable by a person.
- A demo video of up to 3 minutes on a project of Franko's own, showing something being caught, what was kept, and where it went.
- A README covering what it does, how to install it, what it writes where, and that it makes no network calls.
- Extensions once the six jobs work (see the end).

## Non-goals

- A store of its own (a database, an index, embeddings). The project's files are the store.
- Model calls from the scripts. Claude in the session does all the judgement.
- Windows support. The kit requires macOS or Linux.
- Syncing anything between machines beyond what git already does.

## Anti-goals (failure even if it "works")

- **Keeping a secret.** Any secret in anything kept between sessions scores 0 for that try.
- **Nagging.** Proposing a rule after every message, or repeating the same reminder over and over in one session.
- **Locking the agent out.** A crashing hook, or a block with no way to lift it, must never stop work.
- **Growing `CLAUDE.md`.** Appending where it should replace.
- **Rules firing everywhere.** A scoped rule showing up outside its scope.

## Constraints

- Hook scripts in **Python 3, standard library only** (Franko's pick). No packages, no build step, no compiled files. If `python3` is missing, the plugin says so once and does nothing else.
- Plain, readable code. The judges read every entry before running it.
- No network calls at all.
- The plugin goes in `solution/` and is named `nsit` (Franko's pick), in both `solution/.claude-plugin/plugin.json` and `.claude-plugin/marketplace.json`, with owner Franko. The public repo is `franko-tujani/never-say-it-twice`, so the install command is `/plugin install nsit --marketplace franko-tujani/never-say-it-twice`.
- Keep the kit's `CLAUDE.md` work-log section and `.worklog/` as they came. Don't rewrite git history.
- The first commit comes after kick-off (4 Dec 09:00 CET). That has passed.

## Approaches considered

**Where learned knowledge lives**
- **The project's own files: `CLAUDE.md` and `.claude/rules/` (picked).** Claude Code already loads rule files by path, so scoping costs nothing. The "keep the instructions clean" job is about exactly these files, and the judges see what was learned in the files they already read. Trade-off: the plugin doesn't control exactly when a path-scoped rule loads (Claude Code loads it when a matching file is read, edited or written).
- **The plugin's own store, with hooks bringing rules back.** Full control over timing and end conditions. But it rebuilds what Claude Code does natively, and `CLAUDE.md` would show the judges less. Rejected.

**What the scripts are written in**
- **Python 3 standard library (picked).** It's on most Linux machines and on Macs with Apple's developer tools, it's easy to read, and JSON, glob matching and regular expressions are built in.
- **Node with no packages.** Same shape, but Claude Code's own installer no longer needs Node, so it's less certain to be installed. Rejected.
- **Bash with jq.** jq is missing on many Linux machines, and parsing headers and matching globs in Bash breaks easily. Rejected.
- Also dropped, from the pre-kick-off notes: a Go program (a compiled binary can't be read before it runs, and building it needs Go), rules as Go code run through yaegi (blocking uses patterns instead), and a model call on every prompt to spot corrections (slow and costly; Claude in the session can do it).

**Who does what**
- **Scripts:** the fixed, checkable work. Matching paths and commands, counting breaks, blocking, checking end conditions and staleness, finding duplicates, keeping secrets out.
- **Claude, guided by the plugin's `remember` skill:** the judgement. Spotting a decision, choosing its scope, writing or merging the rule, proposing the change to the person.

## The design

### What it writes, and where

| What | Where | In git? |
|---|---|---|
| Learned rules scoped to files, or global, one per file | `<project>/.claude/rules/<slug>.md` (Claude Code loads these: at session start, or when a file matching `paths` is touched) | yes, the project's |
| Learned rules scoped to commands or moments, one per file | `<project>/.claude/learned/<slug>.md` (Claude Code never loads these; only the plugin's hook shows them) | yes, the project's |
| Cleaned or replaced lines | `<project>/CLAUDE.md` (and any `.claude/rules/*.md` it merges) | yes, the project's |
| Per-session state: which reminders were shown, recent failures | `$CLAUDE_PLUGIN_DATA/sessions/<session_id>.json` | no |
| Per-project counters for extensions: rule hits, repeated failing commands | `$CLAUDE_PLUGIN_DATA/projects/<hash of project path>.json` | no |
| Error log of the plugin's own crashes | `$CLAUDE_PLUGIN_DATA/errors.log` | no |

Plugin data never holds raw command output or file contents. It holds rule slugs, counts, command fingerprints (the first word or words, with secrets scrubbed) and timestamps. Old session files are pruned after 7 days.

### Rule file format

```markdown
---
paths: ["src/checkout/**"]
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
  - neither → `.claude/rules/` with no `paths`, so it loads in every session. That's right for a rule that really is global.
- `paths` is the only field Claude Code reads. Every other field is the plugin's own, and Claude Code ignores it.
- `commands`: glob patterns on Bash commands. Before a matching command runs, the plugin adds the rule's text and why to Claude's context, once per session per rule. Moments are written as commands, for example "before committing" → `commands: ["git commit*"]`. A rule in `.claude/rules/` can also carry `commands`; then the reminder adds to what's loaded by path.
- `breaks-if`: the action that breaks the rule, as `{ run: [globs], edit: [globs] }` (`edit` covers Edit and Write). Optional: some rules (say, "explain the why in commit messages") have no checkable action and can only be broken by the person correcting Claude.
- `until`: the end condition, one of:
  - `{ date: YYYY-MM-DD }`
  - `{ merged: <branch> }`: the branch is merged into the default branch (`git merge-base --is-ancestor`), or no ref for it is left locally or under `refs/remotes/*` (this covers squash-merge-then-delete). Only local refs are checked, with no fetch. *Builder's call:* the skill writes `merged:` only when that branch exists at the moment the rule is written; otherwise it uses `when:`, so a not-yet-created branch can't end a rule at once.
  - `{ exists: <path> }` or `{ gone: <path> }`
  - `{ when: "<free text>" }`: no script can check this. The rule's reminder shows the condition so Claude can ask.
- `said-by`: the person's name from `git config user.name`, or "the user" if that's not set. `said-on`: the date.
- `broken`: count of breaks. `block`: true once the person accepted escalation.
- The body is at most about five lines: the rule, then `Why:`. No secrets, no copied code.
- The header parser handles only this subset of YAML: scalars, flow lists `[...]` and one-level flow maps `{...}`, which is exactly what the plugin and its skill write. A file it can't parse is skipped and reported once at session start, never fatal.

Slug: short kebab-case taken from the rule (`checkout-freeze.md`). On a clash, add `-2`.

### When a learned thing goes into `CLAUDE.md` instead

New knowledge goes into a rule file. There is one exception: if it **replaces or corrects a line already in `CLAUDE.md`**, Claude edits that line in place ("Use pnpm, not npm. (Franko, 2026-12-04: the lockfile is pnpm)") instead of creating a rule that contradicts it. Likewise, a new rule that overlaps an existing rule file updates that file. `CLAUDE.md` is otherwise left to its owner.

### Hooks (`solution/hooks/hooks.json`)

Every hook is `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/nsit.py" <event>`, reading the hook's JSON on stdin. All of them **fail open**: any exception is logged to `errors.log`, and the hook exits 0 with no output. Each hook should finish in well under 200 ms on a normal repo.

1. **SessionStart:** scans `CLAUDE.md`, `.claude/CLAUDE.md`, `.claude/rules/**/*.md` and `.claude/learned/*.md` and adds a short "housekeeping" note to Claude's context, only if anything is found:
   - **Ended:** rules whose `until` is met. Claude proposes deleting them.
   - **Stale:** a rule whose `paths` globs match no file; a backticked path in any instruction line that doesn't exist; a `commands`/`breaks-if` entry naming an npm/pnpm/yarn script, Makefile target or file in the repo that no longer exists. Claude proposes updating or removing them.
   - **Duplicates:** lines or rules that are near-identical (normalised text, `difflib` ratio ≥ 0.85). Claude proposes merging them.
   - **Long:** `CLAUDE.md` over 200 lines. Claude proposes moving scoped parts into rule files.
   - **Unreadable** rule headers.
   - It also adds one line naming the `remember` skill, so Claude knows the plugin exists.
   - The note asks Claude to bring all of this to the person as **one** proposal early in the session, not to act silently.
2. **UserPromptSubmit:** a cheap word check on the prompt (negations and corrections such as "don't", "never", "always", "instead", "stop", "wrong", "we use", "from now on", "until", "because", "remember"; tuned by tests). On a hit, it adds: "This message may state a decision, correction or reason. If it does, follow the `remember` skill." With no hit it adds nothing. The skill's own description is the fallback trigger.
3. **PreToolUse** (Bash, Edit, Write, MultiEdit, NotebookEdit):
   - **Block:** if a rule with `block: true` has a `breaks-if` that matches, deny. The reason given is the rule text, the why, and: "To lift it, the person edits or deletes `.claude/rules/<slug>.md`."
   - **Secret guard:** a write or edit to `CLAUDE.md`, `.claude/rules/**` or `.claude/learned/**` whose new content holds a secret is denied with "remove the secret value; describe where it lives instead". Secrets are detected by the patterns used in the kit's `./check`, plus exact values from the project's `.env*` files (other than `.example`, `.sample` and `.template`) that are 8 or more characters long.
   - **Command reminder:** a rule whose `commands` matches a Bash command adds its text and why to Claude's context, once per session per rule.
4. **PostToolUse** (same tools):
   - **Break:** if an action matched an unblocked rule's `breaks-if`, increment `broken` in the rule file (the script edits the header). Tell Claude: "This broke rule X (`<text>`). Undo it if it wasn't asked for." At `broken` ≥ 2, also: "Propose to the person turning this rule into a block (one-word yes)."
   - **Fixed after failure:** if this session recorded a failed Bash command, and this command succeeded with the same first word or the same target, add: "Earlier `<failed>` failed and `<this>` worked. If that's how this project works, propose a rule (`remember` skill)." Once per failure.
5. **PostToolUseFailure:** records the failed command's fingerprint and the first line of the error (scrubbed) in session state. It adds nothing on the first failure. On the second failure of the same fingerprint in a session, it adds: "This keeps failing. Find out how the project does it, then propose a rule."

### The `remember` skill (`solution/skills/remember/SKILL.md`)

This is what Claude follows when the person states a decision, a correction, a reason, a temporary constraint, or when a hook points at a failure:

1. Decide whether it's worth keeping. Keep things that will matter in a later session. Skip one-off instructions for the current task.
2. Read the existing `CLAUDE.md`, `.claude/rules/` and `.claude/learned/`. If a line or rule already covers it:
   - **Same rule, broken again:** run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/nsit.py" broke <slug>`. At 2 or more, propose a block (step 5).
   - **Changed:** replace that line or rule in place, never add a second one.
3. Pick the scope:
   - files: `paths`
   - commands: `commands`
   - neither: global (no `paths`)
   - The scope decides the folder, as set out under "Rule file format".
   - an action that breaks it, if one can be checked: `breaks-if`
   - an end condition, if the person gave one: `until`
4. Propose in chat in one line and wait for a typed yes. It does not lean on the edit permission prompt, which doesn't show in accept-edits or bypass mode. The spec says the person in the final round accepts every proposal, and Franko's notes settled on a one-word confirmation. "Keep as a rule: '<text>' (for `src/checkout/**`, ends when `redesign` is merged)? yes/no". One proposal per decision. Never more than one rule proposal per reply.
5. On yes, write the file (or edit the line), then say where it went in one line. For a block proposal, set `block: true` and add `breaks-if` if it's missing.
6. Never write a secret, a token, a password or an `.env` value. Write where it lives instead.

### Commands

- `/nsit:rules` lists every rule from both folders: scope, end condition, broken count, blocked or not, and stale or ended flags. It's produced by `nsit.py list`, and it's what the demo video shows as "what was kept and where".

### Layout

```
solution/
  .claude-plugin/plugin.json
  hooks/hooks.json
  scripts/nsit.py          entry point: event dispatch + CLI (broke, list)
  scripts/nsit/            rules.py (parse/write), match.py, checks.py (ended/stale/dupes),
                           secrets.py, state.py
  skills/remember/SKILL.md
  commands/rules.md
  tests/                   unittest, run with python3 -m unittest
```

### Testing

The tests run the real `nsit.py` the way Claude Code does: hook JSON on stdin, against a throwaway git project in a temp folder. Each test asserts on stdout and on the files that changed. That is the integration layer, and it covers every hook path above. Unit tests only for what that can't reach cleanly:
- the header parser's edge cases
- glob and command matching edge cases
- the secret detector's patterns
- fail-open when a script raises an error

Then at least one manual end-to-end run through `./try-plugin` on the demo project before recording.

### Demo (draft; final once the demo project is chosen)

1. **Session 1:**
   - The person says, in passing: "leave the checkout page alone until the redesign is merged." A scoped rule is proposed, accepted, and the file is shown.
   - A test command fails and the right one works. A rule is proposed and kept.
2. **Session 2, empty context:**
   - Claude runs the right test command first time.
   - Touching checkout brings up the rule. Claude edits it anyway and the break is counted. It happens again, so a block is proposed and accepted, and the next edit is refused.
3. **Time passes:** the redesign branch is merged. The next session reports the rule as ended and deletes it on yes. A `CLAUDE.md` line pointing at a moved file is flagged and fixed in place.
4. **End card:** `/nsit:rules`, and the rule files in git with who, when and why.

### Extensions (after the six jobs, in this order)

1. A command that keeps failing becomes a rule, across sessions (uses the per-project failure counts).
2. Retire rules that never matter: count hits per rule (when a `commands` reminder is shown, or `InstructionsLoaded` fires for that rule file). Rules with no hits over N sessions are proposed for removal at session start.
3. Back a blocked rule with a real check (a test or lint rule) where the project has a fitting tool.

## Left to the builder

- Exact keyword list and threshold numbers (duplicate ratio, `CLAUDE.md` length, pruning age), tuned by tests.
- Internal module split, naming, and test structure within the layout above.
- Wording of hook messages, kept short and plain.
- Whether `nsit.py` edits the `broken` count with a small header rewriter or a full re-serialise, as long as the body and unknown fields survive untouched.
