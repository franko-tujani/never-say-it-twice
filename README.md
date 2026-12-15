# nsit: never say it twice

A Claude Code plugin that keeps what you decide in a project as small rule files, with who said it, when and why. It brings each rule back where it applies, retires it when its end condition is met, and blocks an action once the rule has been broken twice.

Everything it learns sits in the project's own files, in plain text, under git. The scripts are Python 3 standard library, make no network calls and no model calls: Claude in the session does the judgement, the scripts do the checkable work.

## Install

From the repo's marketplace, inside Claude Code:

```
/plugin marketplace add franko-tujani/never-say-it-twice
/plugin install nsit@never-say-it-twice
```

Or in one step from a shell: `claude plugin install nsit --marketplace franko-tujani/never-say-it-twice`.

It needs `python3` 3.9 or newer (standard library only, nothing to install). If `python3` is missing, the plugin says so once at session start and stays off.

To try it from a clone of this repo without installing, with only this plugin loaded and none of your own setup: `./try-plugin <project folder>`.

## Using it

- Say what you decided, the way you would to a colleague: "leave the checkout page alone until the redesign is merged". Claude answers with one line, for example `Keep as a rule: '...' (for src/checkout/**, ends when redesign is merged)? yes/no`.
- Type `yes`. Claude runs `nsit.py keep`, which writes the rule file. A hook lets that command run with no second prompt, because your yes followed the proposal. The yes covers that turn only, ten minutes at most, and when you are typing, a yes sent within two seconds of the proposal counts for nothing, since it was typed before you could read it (a `claude -p` run, resumed with the yes, has no such wait).
- If the reply didn't end with the proposal, or your answer holds a question or a word like "not", "wait" or "actually" ("yes, but not for tests"), Claude Code shows its own permission prompt for the command instead.
- **Known limit:** the hook reads the command as a default bash or zsh would. With zsh global aliases, or `set -k`, `MAGIC_EQUAL_SUBST` or `RC_QUOTES` set, an unquoted word can mean something else, so Claude quotes every value.
- `/nsit:rules` lists every rule: where it lives, its scope, end condition, break count, whether it blocks, and whether it has ended or gone stale.

## What it does

| Job | How |
|---|---|
| Remember what was agreed, and why | When you state a decision in passing, Claude proposes it as a rule in one line; on your typed yes, `nsit.py keep` writes a rule file with `said-by`, `said-on` and a `Why:` line. If you send the same short reply (2 to 6 words) twice in a session ("yes, open it"), Claude decides whether it was an approval and proposes keeping it as a rule. |
| Know when a rule stops applying | A rule can carry `until:` (a date, a branch merged, a path existing or gone). A rule that has ended stops blocking, counting and reminding at once; for a branch that means a merge git can prove (a merge commit or a squash), not a branch that is missing or has no work of its own yet. Each session start lists rules that ended and lines or rules that point at files, folders, scripts or make targets that no longer exist. |
| Apply a rule only where it belongs | File rules go in `.claude/rules/` with `paths:`, which Claude Code loads by itself. Command rules go in `.claude/learned/`, which Claude Code never loads; the plugin holds the first matching Bash command of a session and shows the rule, so it arrives before the command runs, not with it. |
| Learn from what went wrong | Failed Bash commands are noted for the session. When a command doing the same task then works (`npm test` failed, `bun run test` worked), or the same one fails twice, Claude is asked to find out how the project does it and propose a rule. Claude also proposes one when it sees this itself: a piped command (`make test \| tail`) hides its exit code from the hooks. The rule is global, so the next session knows the command before it picks one. |
| Keep the instructions clean | A correction replaces the line it corrects. Session start flags near-duplicate lines, a `CLAUDE.md` over 200 lines, and rule files it can't read. |
| Stop a rule being broken again | A rule with `breaks-if:` counts its breaks, and a correction from you counts one too. At the second, Claude proposes a block; once you say yes, the action is refused before it runs. |

### It also

- **Repeated failures across sessions.** A Bash command (counted by a hash of its fingerprint) that fails in 3 sessions, with no rule whose `commands` covers it, gets one note in that session asking Claude to find out how the project does it and propose a rule. When the same command later works, its count is cleared, so an ordinary red-then-green test run never adds up.
- **Retiring unused rules.** Once 20 sessions have been counted, session start lists under **Unused** each scoped rule (with `paths` or `commands`) said at least 14 days ago that hasn't been used in the last 20 sessions; Claude proposes deleting it. A use is Claude Code loading a `.claude/rules/` file, a reminder before a command, a block that denies, or a counted break. Only a new or cleared session counts, not a resume or a compaction.
- **Rules with checks.** A remark gets the plain rule. A check comes when the rule has been broken twice, or when you ask for one ("enforce it"); the proposal names it and one yes covers both.
  - A team convention's check goes into the project's own tooling (a rules file, a linter config, a convention test, a CI grep), and the rule file gets `backed-by: "<file>"`.
  - A rule with no fitting tool, with `until`, or about text a glob can't say gets a Python check file, `.claude/checks/<slug>.py`, that judges the lines an edit adds. The proposal shows its `test` body.
  - Check files are scanned first, run in a child process with a 2 s limit, and may import only `re`.
  - `/nsit:rules` shows the Check column. Ended and Unused items name the check, so it goes with the rule.

No rule or CLAUDE.md line is written without your yes. The hooks do update `broken:` counts and session state on their own. Session-start findings come as one proposal, not a stream of messages.

## What it writes, and where

| What | Where | In git? |
|---|---|---|
| Learned rules scoped to files, or global, one per file | `<project>/.claude/rules/<slug>.md` (Claude Code loads these: at session start, or when a file matching `paths` is touched) | yes, the project's |
| Learned rules scoped to commands or moments, one per file | `<project>/.claude/learned/<slug>.md` (Claude Code never loads these; only the plugin's hook shows them) | yes, the project's |
| Cleaned or replaced lines | `<project>/CLAUDE.md` (and any `.claude/rules/*.md` it merges) | yes, the project's |
| Check files for rules that need one (see Rules with checks) | `<project>/.claude/checks/<slug>.py` | yes, the project's |
| Per-session state: which reminders were shown, recent failures, check verdicts (tool-use ids, line numbers) | `$CLAUDE_PLUGIN_DATA/sessions/<session_id>.json` | no |
| The yes gate: what the last reply proposed (rule slugs, no text), whether your yes approved this turn and when, tool calls this turn | `$CLAUDE_PLUGIN_DATA/gate/<session_id>.json` and `.calls` | no |
| Per-project counters: rule hits, repeated failing commands | `$CLAUDE_PLUGIN_DATA/projects/<hash of project path>.json` | no |
| Error log of the plugin's own crashes | `$CLAUDE_PLUGIN_DATA/errors.log` | no |

`keep` and `drop` write under the project root they find from the command's folder: the nearest folder up that holds `.git` or `.claude/`. When that is not the folder the session started in (a session started in a subfolder of a repo), the hooks would not see the rule, so the hook tells Claude to say so; a `.claude/` folder in the session's folder makes the two agree.

`$CLAUDE_PLUGIN_DATA` falls back to `~/.claude/plugins/data/nsit`. The per-project file holds only counters: `fail:<hash of the fingerprint>` keys (in how many sessions a command failed), `hit:<slug>` keys (the session a rule was last used in) and a session counter, never command output.

After your yes, `nsit.py keep` writes or changes a rule file, and a one-line check file; `nsit.py drop` deletes them. Claude edits `CLAUDE.md` lines, and a check longer than one line, itself. On their own, the hooks change only the `broken:` count.

## The rule file format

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

- **Folder:** has `paths` → `.claude/rules/`; no `paths` but `commands` → `.claude/learned/` (a how-to rule from a failed command is global instead); neither → `.claude/rules/` with no `paths`, loaded in every session.
- `paths` is the only field Claude Code reads; the rest are the plugin's own. `paths` is written as a block list, the form Claude Code documents for rule files.
- `commands`: globs on Bash commands. A matching command gets the rule's text and why, once per session. Moments are written as commands ("before committing" → `git commit*`).
  - A rule in `.claude/learned/` holds the command once (a deny that says so; the retry runs). A rule in `.claude/rules/`, which Claude Code has already loaded, only adds its text.
  - A command matches as it really runs: inside `cd web && …`, after `CI=1`, `env`, `sudo`, `time` or `timeout 60`, in `( … )` or `bash -c "…"`, by an absolute path, or as `git -C dir commit`.
  - Comments are not commands. Heredoc bodies aren't either, unless the heredoc is fed to a shell (`bash <<EOF`, `ssh host <<EOF`).
- `breaks-if`: `{ run: [globs], edit: [globs], check: "<slug>.py" }`. Optional; some rules can't be checked by a script. An `edit` glob with no wildcard, or ending in `/`, covers the folder (`src/checkout` freezes what is under it); on macOS letter case is ignored. `check` names a file in `.claude/checks/` and needs `edit`. `backed-by` is the project file that holds a team rule's check.
- `until`: `{ date: YYYY-MM-DD }`, `{ merged: <branch> }` (merged into the default branch, squash-merged so that every file it changed reads the same there, or no local or remote-tracking ref left; no fetch), `{ exists: <path> }`, `{ gone: <path> }`, or `{ when: "<free text>" }` (shown with the reminder so Claude can ask).
- `keep` stamps `said-by` from `git config user.name`, else "the user", and `said-on` from the clock. The body is the rule, then `Why:`. `keep --text` or `--why` changes only a body that holds just those two lines; any other you change by hand.
- The header parser reads scalars, flow lists, one-level flow maps and block lists. A file it can't read is skipped and reported at session start, never fatal. A backslash inside a double-quoted value is read as an escape, YAML's way (`"C:\tools"` holds a tab); write `\\` for one backslash, or use single quotes.

## Hooks

All in `plugins/nsit/hooks/hooks.json`; each runs `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/nsit.py" <event>` with the hook's JSON on stdin, after checking that `python3` exists.

| Hook | What it does |
|---|---|
| SessionStart | Prunes session files older than 7 days, and counts the session for **Unused** when it is new or cleared (not a resume or a compaction). Scans `CLAUDE.md`, `.claude/CLAUDE.md`, `.claude/rules/` and `.claude/learned/`. When it finds **Ended**, **Stale**, **Duplicates**, **Long**, **Unused** or **Unreadable** items, it adds a "nsit housekeeping" note asking Claude to bring them as one proposal and change nothing without a yes. Always adds one line saying nsit is on, pointing at the `remember` skill and `/nsit:rules`. |
| UserPromptSubmit | A word check on your message ("don't", "never", "always", "instead", "from now on", "until", "because", "remember", ...). On a hit it adds: "nsit: this message may state a decision, correction or reason. If it does, follow the remember skill." Also counts identical short replies per session (hash only, no text stored); the second time, it adds a nudge to propose keeping it as a rule, once per reply. **Yes gate:** when Claude's last reply ended with a proposal and your message is a yes, it marks this turn approved; any other message ends the approval. |
| PreToolUse (Bash, Edit, Write, MultiEdit, NotebookEdit) | **Secret guard:** denies a write that would put a secret into an instruction file (see Secrets). **Block:** denies an action that breaks a rule with `block: true`, or adds a line its check file flags (the deny names the line). **Reminder:** once per session per rule, a matching Bash command gets the `commands` rule's text and why; a rule in `.claude/learned/` holds the command once. A rule whose `until` is met does none of this. A block or a reminder records a use of the rule. **Yes gate:** lets a Bash command that is one `nsit.py keep` or `drop` call run with no prompt, when your yes to the proposal before it covers that call; `broke`, `list` and `until-check` always. It denies a `keep` whose values hold a secret. |
| PostToolUse (same tools) | **Break:** an action that matched an unblocked rule's `breaks-if`, or added a line its check file flags, raises its `broken` count and says "nsit: this broke rule <slug> (<text>). Undo it if it wasn't asked for."; at 2 or more it adds "Propose to the person turning this rule into a block (one-word yes)." **Fixed after failure:** "nsit: an earlier `<task>` command failed and `<this>` worked. If that's how this project works, propose a rule (remember skill)." Once per failure. A command that works again clears its cross-session failure count. |
| PostToolUseFailure (same tools) | Notes the failed Bash command as a hash of its fingerprint; its words and its error output are not kept. On the second failure of the same command in a session: "nsit: `<command>` keeps failing. Find out how this project does it, then propose a rule (remember skill)." When the command has failed in 3 sessions and no rule covers it, instead, once: "nsit: `<fingerprint>` has failed in <n> sessions. Find out how the project does it, then propose a rule (remember skill)." |
| InstructionsLoaded | When Claude Code loads a `.claude/rules/` file, records a use of that rule for **Unused**. Adds nothing to the context. |
| Stop | Notes for the yes gate what the reply proposed: a new rule, or the files of existing rules it names. Ends the turn's approval. When your message had a decision word, 3 or more edits or commands ran and the reply proposed nothing, it keeps Claude from stopping once, to ask whether the message held something worth keeping (not in a `claude -p` run). |

**Stale** means a command in `CLAUDE.md` that names a missing script or make target, or a backticked path in `CLAUDE.md` or a rule that git history shows was moved or deleted. A path that was never a repo file is never stale.

Every hook fails open: any error is appended to `$CLAUDE_PLUGIN_DATA/errors.log`, and the hook prints nothing and exits 0. A hook never blocks by crashing; it blocks only through an explicit deny. In a project with no git, no `CLAUDE.md` and no `.claude/`, the hooks add only the one "nsit is on" line.

The judgement lives in the `remember` skill (`plugins/nsit/skills/remember/SKILL.md`): whether a remark is worth keeping, its scope, merging with what exists, the one-line proposal, and never writing a secret.

## Blocks, and how to lift one

- **Covers:** the Edit, Write, MultiEdit and NotebookEdit tools, and Bash commands that write to a frozen path: output redirects, `tee`, `sed -i` and `perl -i`, `rm`, `mv`, `git rm`, `git mv`, the destination of `cp`, `install` and `ln`, `truncate`, `touch` and `chmod`. Reading or copying from a frozen file is not a break.
- **The deny message** starts "nsit: this breaks a project rule.", shows the rule's text and its Why line, and ends "To lift it, the person edits or deletes <rule file>."
- **To lift it:** set `block: false` in the rule file, or delete the file (a command-only rule lives in `.claude/learned/`). Edits under `.claude/` never count as breaks, so lifting a block can't trip one.
- **Known limit:** a block sees the edit tools and the listed shell write forms only. An interpreter one-liner, a build script, a git checkout, or a write whose path sits in a shell variable (`f=src/x; mv tmp "$f"`) can still change a frozen file.

## Secrets

- **The guard.** A Write, Edit or MultiEdit, or a Bash command writing with one of the shell forms above, to `CLAUDE.md`, `CLAUDE.local.md`, `.claude/CLAUDE.md`, `.claude/rules/**`, `.claude/learned/**` or `.claude/checks/**` is denied ("nsit: remove the secret value (<what was found>); describe where it lives instead.") when the new text (or the command) holds:
  - a token pattern from the list in `./check` (API keys, GitHub and npm tokens, AWS key ids, Slack tokens, private key headers, URLs carrying a user and password, bearer tokens);
  - an exact value of 8 or more characters from the project's `.env` files (the root and its immediate subfolders; `.example`, `.sample` and `.template` files are skipped);
  - a token shape of Stripe, Google, GitLab or Vault, or a JWT;
  - a secret-looking assignment: an UPPERCASE name containing PASS, SECRET, TOKEN, KEY, AUTH or CREDENTIAL set to a value of 8 or more characters that isn't a number or a path (so `AUTH_MODE=mock` and `SSH_AUTH_SOCK=/run/…` are fine), or a name with password, secret, token, api key or credential in any case and any of `=`, `:`, JSON or YAML spelling, set to a value that mixes upper case, lower case and digits, or to 16 or more letters and digits in one run (so `token: expires30d` and `secretName: my-app-secret-v2` are fine);
  - for a Bash command, an `.env` file read by `cat`, `cp`, `grep` and the like (`cat .env >> CLAUDE.md`), since its values would be copied without appearing in the command;
  - a value after `--password`, `--token`, `--secret` or `--api-key`.

  The deny message names the kind of finding, never the value.
- **`keep`.** `nsit.py keep` refuses a value holding a token pattern, a secret assignment or an `.env` value, and writes nothing. The PreToolUse hook denies such a `keep` command first, with the guard's message.
- **Session state** holds no word of any command and none of its output. A failed Bash command is kept as two short hashes with a count: one of its fingerprint (the first two words, three after a runner word, as in `bun run test` or `python3 -m pytest`), one of its task word. The rest is rule slugs, counts, timestamps, and for check verdicts tool-use ids and line numbers. Session files are pruned after 7 days.
- **Notes to Claude** do quote the command just run, scrubbed first. Masked: `.env` values (an inline ` # comment` is not part of the value), token patterns, secret assignments in any case, password flags, `-u user:password`, `-H` headers named like a key, token, auth, secret or cookie, `sshpass -p`, and `--body`/`--data`/`--value` in a command that mentions a secret.
- **Known limits.** A value that starts with `$` is treated as a reference to a variable, not a secret. The guard doesn't catch a `-u user:password` argument or a credential header; only scrubbing masks those. `CLAUDE.md` files in subfolders aren't guarded.

## No network calls

No script opens a network connection or calls a model. The only outside program run is `git`, locally and read-only (`ls-files`, `for-each-ref`, `merge-base`, `symbolic-ref`, `rev-parse`, `log`, `diff`), with a 2-second timeout and no fetch.

## In this repo

```
plugins/nsit/                the plugin
  .claude-plugin/plugin.json
  hooks/hooks.json           the seven hooks
  scripts/nsit.py            entry point: hook dispatch, fail-open wrapper, CLI (broke, list, until-check, keep, drop)
  scripts/nsitlib/           hookio.py (hook JSON in, deny and context out),
                             rules.py (parse, bump broken), match.py (globs, commands, shell writes),
                             checks.py (ended, stale, duplicates, long), secrets.py, state.py, events.py (handlers),
                             checkfiles.py (scan and run a check file), checkrun.py (the child that runs it),
                             keep.py (keep and drop), approve.py (one nsit.py call), gate.py (proposal and yes),
                             gatestate.py (the yes gate's state)
  skills/remember/SKILL.md   what Claude follows to keep a rule
  commands/rules.md          /nsit:rules
  tests/                     unittest
.claude-plugin/marketplace.json
docs/design/                 design specs and build plans, as dated records
try-plugin                   start Claude in another project with only this plugin loaded
check                        tests, plugin validation and a secret scan; CI runs it
```

## Running the tests

```bash
cd plugins/nsit && python3 -m unittest discover -s tests -v
```

The tests use the standard library only. Most run the real `nsit.py` with hook JSON on stdin, or a CLI call, against a throwaway git project in a temp folder; unit tests cover the header parser, matching, the shell-word split, the secret patterns, the check-file scan, the added-lines diff and fail-open.

## Contributing

Issues and pull requests are welcome. [CONTRIBUTING.md](CONTRIBUTING.md) says how to run the tests, try the plugin on a throwaway project, and what a change needs.

## More

- Design records: [docs/design/](docs/design/README.md), starting with [the first design](docs/design/specs/2026-12-04-never-say-it-twice-design.md).
- Changes per version: [CHANGELOG.md](CHANGELOG.md).

## Licence

[MIT No Attribution](LICENSE): do what you like with it, no credit needed, no warranty given.
