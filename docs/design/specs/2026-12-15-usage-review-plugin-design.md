# The usage-review plugin: design

Date: 2026-12-15. Status: approved by Franko on 2026-12-15. Calls made by Claude rather than Franko are
marked *Claude's call*; he read them and changed one (the two scripts, below).

## Intent and why

Franko built a Claude Code workflow for himself: a Go program, `wf`, with hooks, git hooks and skills on
top, installed by nix from his private base repo (`franko-tujani/nixos-config`, `pkgs/wf` and
`home/global/claude-code/skills`). He wants to publish it here so that anyone who is curious can try it,
and can suggest new things. That reader will only try something that takes a minute and needs no setup,
and will only have an opinion on a piece they can see on its own.

So the workflow moves here piece by piece, each piece a plugin of its own, in Python so that nothing has
to be built. Franko's Macs then run exactly what is published, and the Go `wf` is deleted when the last
piece has moved.

This document designs the first piece, `usage-review`: a count of how often Claude Code's hooks and skills
ran, blocked, failed and were overridden, read from the transcripts, and a skill that turns the count
into proposals.

## Where this piece sits

Franko picked separate plugins over one plugin (see Approaches). The order, *Claude's call*, agreed in
passing:

1. **`usage-review`** (this document). About 1,100 lines of Go, read-only, no shell-command reader, no
   config. It also makes this repo hold more than one plugin.
2. **`terse-voice`**. Brings the shell-command reader in its smaller form. The question of a bash parser
   in standard-library Python is settled there.
3. **`wf`**: the task gate, ticket moves, merge-request upkeep, standup, activity, the git hooks and the
   config. The Go is deleted when it lands.

Left out of the public plan:

- **`figma`** (`figma-read`, `figma-compare`). It drives figma.com by script to get round the Figma
  connector's call limit on a View seat, which Figma's Acceptable Use Policy (effective 2026-12-07)
  forbids in several places. Franko confirmed it stays out.
- What is Franko's own or a client's, staying in the dotfiles repos: the `worklog`,
  `terse-voice-examples` and `consolidate` skills, the `check-push-names` and `check-gh-names` scripts,
  the push limit (`_claude-limits`), the permission rules, `CLAUDE.md`, the statusline.

## Goals

- `plugins/usage-review/` in this repo, installable with
  `/plugin install usage-review@never-say-it-twice`, working on a fresh install with no setup.
- The same numbers `wf usage` gives today on the same inputs, apart from the two changes below (the
  usage log, the rule owners).
- A documented log format that any hook, Franko's or a stranger's, can append to and be counted.
- The repo's tooling (CI, the READMEs, the marketplace file) works for more than one plugin. The
  `check` and `try-plugin` scripts are removed (Franko's decision).
- The base stops shipping `wf usage` and its skill, and turns the plugin on for every Mac.

## Non-goals

- Counting hooks declared in a project's `.claude/settings.json` or `settings.local.json`. Only the
  user's `settings.json` is read, as today; plugin hooks are found in the transcripts, as today. The
  README says so.
- Finding where a new hook is needed. That is nsit's side.
- Changing what the skill proposes or how it sorts blocks.
- Renaming this repo or its marketplace. Install commands carry the marketplace name
  (`never-say-it-twice`), so it stays.
- Shorter keys for plugin hooks. A plugin hook's key is its whole command reduced to words, which is long
  for a command like nsit's. Known, not fixed here.

## Anti-goals

- A word of a prompt, a reply or a command's output in what the script prints. It prints hook keys, rule
  names, session ids, paths, line numbers, times, counts, and a log record's `reason`.
- Any write. The script only reads. The skill changes nothing.
- A client's name, a real session id or a real path in the fixtures or the docs.
- A dependency, a network call or a model call.

## Constraints

- Python 3.9 standard library only, as nsit. 3.9's `datetime.fromisoformat` reads neither a trailing `Z`
  nor more than six fraction digits; transcripts have both.
- Speed is not a risk: on Franko's Mac, Python reads and parses the last 30 days of transcripts (1.77 GB,
  417,000 lines) in 4.4 s; the Go `wf usage` takes about 4 s on the same window.
- The JSON output keeps its shape and field names: the skill reads it.
- Franko's rules for tests (below, Tests).
- Pull requests only; nothing is pushed to `main` in any of the repos.

## Approaches

**How the workflow is cut into plugins.** Franko picked B.

- A. One plugin for everything, nsit included. One install. But nsit promises "fails open, no network"
  and the gate is "fails closed, calls trackers"; nothing could be published before the whole port.
- B. One plugin per job: `nsit`, `usage-review`, `terse-voice`, `wf`. Each is tried and discussed alone
  and replaces its part of the Go `wf` as it lands. Costs: code two plugins both need is copied into each
  (a plugin installs alone), and each plugin with a hook on Bash starts its own Python.
- C. Two plugins, `nsit` and `wf`. One Python start, no copied code, but whoever wants one piece gets
  every hook.

**How `usage-review` learns about checks that leave no trace in a transcript.** Franko picked B.

- A. Port `wf usage` as it is: it reads `~/.claude/usage/git-hooks.jsonl`, which the base's git hooks
  write, and takes the path of the terse-voice skip file from a flag. A stranger gets a tool that knows
  about a file they don't have.
- B. A usage log any hook can write: the plugin reads every `~/.claude/usage/*.jsonl` in one documented
  record shape, the one the base's git hooks already write. Nothing in the plugin knows about a skip
  file.

## What the script reads

All under one folder, the Claude folder: `$CLAUDE_CONFIG_DIR` when set, else `~/.claude`. `--claude-dir
<path>` overrides it (the tests use it). *Claude's call.*

| Input | Path | Missing |
|---|---|---|
| Transcripts | `projects/**/*.jsonl` | counts as empty |
| The user's hooks | `settings.json`, its `hooks` | counts as empty |
| The usage log | `usage/*.jsonl` | counts as empty |
| Rule owners | `usage/owners.json` | counts as empty |

Reading the transcripts and `settings.json`, and every count made from them, is a port of
`pkgs/wf/internal/usage/` in the base at commit `51a802e` (`usage.go`, `transcript.go`, `report.go`),
described in `pkgs/wf/README.md` under "Usage". That code is the specification for everything this
document does not change: which records count as a run, a block, an error or a cancellation; how a block
finds its hook; how skills are counted; the sort orders; `unread`.

## The usage log

One JSON object per line, in any file `usage/*.jsonl` under the Claude folder. A hook appends a line each
time it checks something that a transcript would not show: a git hook, a check that was switched off.

| Field | | Meaning |
|---|---|---|
| `time` | required | RFC 3339, when it ran |
| `hook` | required | the hook's name, e.g. `pre-push` |
| `checks` | required, at least one | check name to outcome: `pass`, `refused` or `off` |
| `reason` | optional | why a check was off |
| `session` | optional | the Claude session it ran in (`CLAUDE_CODE_SESSION_ID`), or empty |
| `durationMs` | optional | how long the hook took |

Other fields are ignored (the base's git hooks also write `repo` and `override`).

Each check is a row with the key `<hook> <check>`. Every record is a run; `refused` is a block; `off` is
an override, with the record's `reason`. An event's `path` is the log file and its `line` the record's
line. A line that is not JSON, or lacks a required field, or has another outcome, counts as unread. Records
before `--since` are left out.

This is what `readGitLog` and `countGit` do today for the one file `git-hooks.jsonl`; the change is that
every `*.jsonl` in the folder is read.

**The terse-voice skip file.** Today `wf usage` counts an override when the user types a `!` command that
names the skip file, with the path from `wf`'s config. The plugin drops that. Instead the Go `wf` appends
a record to `usage/terse-voice.jsonl` when it uses the skip file up (`voice.SkipOnce`'s two callers), for
example `{"time": …, "hook": "pre-bash", "checks": {"terse-voice": "off"}, "session": …}`. *Claude's
call*: in the conversation this was "a `--skip-file` flag until terse-voice is ported", but a flag needs
someone to pass it and the published skill can't know the path. The cost is about 20 lines of Go in code
that goes away at step 2. The override then shows in a row of its own (`pre-bash terse-voice`), not on
the `wf hook pre-bash` row; the skill's rule "any override is an outlier" still finds it.

## Rule owners

About half the refusals in Franko's transcripts name no command (`PreToolUse:Bash hook error:
task-gate: …`), so the script has to work out which hook refused. Today a table in the Go code maps a
refusal's rule (the word before the first `:`) to text its hook's program contains: `task-gate`,
`task-flow` and `terse-voice` to `wf `, `nsit` to `pretooluse.py`. A published tool can't carry that
table. *Claude's call*:

- The rule itself is looked for in each candidate hook's program. `nsit:` finds `… nsit.py PreToolUse`.
- `usage/owners.json`, when it exists, maps a rule to the text to look for instead:
  `{"task-gate": "wf ", "task-flow": "wf ", "terse-voice": "wf "}`. The base writes that file.
- The rest is as today: exactly one hook found that way gets the block; else the only candidate; else
  the `<event>:<tool> unattributed` row.

The README documents both: start a refusal with `<rule>: ` and it is counted per rule; name the rule
after the hook, or list it in `owners.json`.

## The command

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/usage.py" [--since <n>d|YYYY-MM-DD] [--sessions] [--json] [--claude-dir <path>]
```

- `--since` defaults to `30d`. `<n>d` is n days before now; a date is that day's start in local time.
- Without `--json` it prints the hooks table, the skills table and the `unread` line, with the same
  columns as today. `--sessions` lists every session of a row under it with its transcript.
- `--json` prints one object with `since`, `hooks`, `skills`, `events` and `unread`, fields as today.
- Exit 0; 1 on a read error; 64 on a wrong call, with the usage line on stderr.
- A transcript that can't be opened counts as one unread record and the run goes on.

The plugin has no hooks, so there is nothing to fail open or closed.

## The skill

`plugins/usage-review/skills/usage-review/SKILL.md` is the base's skill with these changes:

- Step 1 runs the command above instead of `wf usage`.
- Step 3's git-log paragraph speaks of a file under `usage/` in general, and says what a record holds.
- Step 5's "goes through the normal workflow (`task-flow`)" becomes "goes through the person's normal
  way of changing things".
- The line about `/skill-doctor` and the line that finding new hooks is not its job stay; the second
  points at nsit.

## This repo, for more than one plugin

- `.claude-plugin/marketplace.json`: a second entry, and a description that covers both.
- `README.md` becomes a short index: what the repo is, how to add the marketplace, one paragraph and an
  install line per plugin, linking to `plugins/<name>/README.md`. Today's README moves to
  `plugins/nsit/README.md` with its links fixed. *Claude's call.*
- The `check` and `try-plugin` scripts are deleted (Franko's decision). What replaces them, *Claude's
  call*:
  - CI (`.github/workflows/check.yml`) runs each plugin's test suite itself, on the same matrix. The job
    names stay, so the branch ruleset's required check (`all checks`) still matches.
  - `claude plugin validate plugins/<name>` is a line in `CONTRIBUTING.md`, run by hand before a pull
    request. CI never ran it: Claude Code is not installed there.
  - The secret scan is GitHub's: secret scanning and push protection are on for this repo. nsit's README
    names `./check` as the source of nsit's token patterns; that sentence is reworded to stand alone.
  - Trying a plugin by hand is one documented command in `CONTRIBUTING.md`: `claude --plugin-dir` with
    the plugin's full path, from a throwaway project outside the home folder, with the note on what of
    your own setup still loads. The rule "don't try a plugin in this repo" stays.
- `CONTRIBUTING.md` and `CLAUDE.md`: what holds for every plugin (standard library, no network, no model
  calls, the test style) apart from what is nsit's own (hooks fail open, no text in session files, the
  yes gate).
- `CHANGELOG.md` says which plugin each entry is for. `usage-review` starts at 0.1.0.
- `docs/design/README.md` lists this document and its plan.

## The base and the client repos

One pull request in the base, after the plugin is merged here:

1. `home/global/claude-code/default.nix`: this repo as a marketplace in `extraKnownMarketplaces`, and
   `usage-review@never-say-it-twice` and `nsit@never-say-it-twice` in `enabledPlugins`. The switch's
   `claude-plugins-sync` installs them. Turning nsit on for every Mac is the roadmap's open follow-up;
   it adds nsit's hooks to every session. *Claude's call to do it in this step; say if it should wait.*
2. `home/global/workflow/skills.nix` and `home/global/claude-code/skills/usage-review/`: the skill goes.
3. `pkgs/wf`: `internal/usage`, the `usage` command in `cmd/wf/main.go` and the README's "Usage" section
   go. The skip-file record is added (above). Comments that name `wf usage` are fixed.
4. `home/global/workflow/default.nix` writes `~/.claude/usage/owners.json` with `wf`'s three rules.

Between the two merges both exist, and nothing breaks.

`dotfiles`: the roadmap gets the step's summary and its decisions (the split into plugins, Python, the
usage log, figma left out), and the nsit follow-up is struck. The lock bump comes by itself. The work
repo gets everything through the base; whether its docs name `wf usage` is checked on the laptop, since
that repo isn't cloned on this Mac.

## Tests

Franko's rule: a test runs the real thing; a unit test only for what that can't reach.

- Most tests run the real `usage.py` as a command against a fixture Claude folder (`--claude-dir`) and
  assert on its JSON and its table. The Go fixtures (`pkgs/wf/internal/usage/testdata`) and the cases
  the Go tests cover (`usage_test.go`, `transcript_test.go`) are the starting list.
- Unit tests only for the transcript line reader's odd shapes, the reduction of a hook command to its
  program, and `--since`.
- New cases: two log files, a record with an unknown outcome, `owners.json` present and absent, a rule
  found by its own name.
- No test of the skill's wording, of the READMEs or of the nix changes (the base's rule: `nix flake
  check` and the host evaluation are the check).

## Left to the builder

- The split of `usage.py` into modules, and the names inside.
- How the table is padded, as long as the columns and their order stay.
- The exact wording of the READMEs, within what this document says they hold.
- The names of the record and check the Go `wf` writes for the skip file.

## Claude's calls, in one list

1. The order of the pieces. (`figma` left out: confirmed by Franko.)
2. The Claude folder comes from `$CLAUDE_CONFIG_DIR`, with `--claude-dir` for tests.
3. The skip-file override comes from a log record the Go `wf` writes, not from a flag.
4. Rule owners: the rule's own name first, then `usage/owners.json`.
5. The root README becomes an index and nsit's README moves beside its plugin.
6. What replaces the two removed scripts: CI runs the tests itself, validation and trying a plugin are
   documented commands, the secret scan is GitHub's.
7. nsit is turned on for every Mac in the same base pull request.
