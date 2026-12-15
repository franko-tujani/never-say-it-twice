# usage-review

A Claude Code plugin that counts how often your hooks and skills ran, blocked, failed and were overridden, and has Claude propose what to change. The counts come from what Claude Code already writes: the transcripts, your `settings.json`, and a small log that your own hooks can append to.

It only reads. The script writes nothing, makes no network calls and no model calls, and prints no word of a prompt, a reply or a command's output: only hook and skill names, rule names, session ids, paths, line numbers, times, counts, and the `reason` a usage-log record gives.

## Install

Inside Claude Code:

```
/plugin marketplace add franko-tujani/never-say-it-twice
/plugin install usage-review@never-say-it-twice
```

It needs `python3` 3.9 or newer (standard library only, nothing to install) and no setup.

## Using it

Ask Claude "which of my hooks should I change?" or "how often does my pre-push hook block?". The `usage-review` skill runs the count, picks the hooks that block often, get overridden, fail or run slowly, reads the records behind them, and proposes one change each. It changes nothing itself.

## The command

The skill runs this; you can run it yourself from a clone of this repo:

```
python3 plugins/usage-review/scripts/usage.py [--since <n>d|YYYY-MM-DD] [--sessions] [--json] [--claude-dir <path>]
```

- `--since` is the window: `7d` is seven days before now, a date is that day's start in local time. The default is `30d`.
- Without `--json` it prints a hooks table, a skills table and an `unread` line. `--sessions` lists every session of a row under it with its transcript; without it a row shows up to five. The table cuts a key longer than 60 characters; `--json` keeps it whole.
- `--json` prints one object: `since`, `hooks` (`key`, `runs`, `blocks`, `errors`, `cancelled`, `overrides`, `rules`, `medianMs`, `slowestMs`, `sessions`), `skills` (`name`, `byClaude`, `byUser`, `sessions`), `events` (`kind` `block`, `override`, `error` or `cancelled`, `hook`, `rule`, `session`, `path`, `line`, `time`, `reason`) and `unread` (`records`, `files`). The skill reads this.
- `--claude-dir` is the Claude folder to read. The default is `$CLAUDE_CONFIG_DIR` when set, else `~/.claude`.
- Exit 0; 1 when a file is there but can't be read (one line on stderr names it); 64 on a wrong call.

## What it reads

All under the Claude folder. A missing input counts as empty.

| Input | Path |
|---|---|
| Transcripts | `projects/**/*.jsonl` |
| Your hooks | `settings.json`, its `hooks` |
| The usage log | `usage/*.jsonl` |
| Rule owners | `usage/owners.json` |

A transcript last modified before `--since` is not opened, and records before `--since` are left out.

## What it counts

- **A row** is one hook. Its key is `<event>[:<matcher>] <program>` for a hook in `settings.json`, and `<event> <program>` for a plugin's hook, which is found in the transcripts. The program is the hook's command with paths cut to their last part and redirections dropped: `/usr/local/bin/lint --fast` is `lint --fast`. A usage-log row is `<hook> <check>`. A hook record with no command is `<event> (no command)`.
- **A run** depends on the hook. A PreToolUse or PostToolUse hook in settings runs once per tool call its matcher covers: a silent pass leaves no record, so the calls are counted. A Stop hook counts its Stop summaries, a SessionStart hook the sessions, a UserPromptSubmit hook the prompts you typed (not task notifications, subagent prompts, `!` commands or their output). A plugin hook counts its own hook records. A usage-log row counts the log's records.
- **A block** is a refusal, read from its text: `<event>:<tool> hook error: ...`. `rules` counts blocks by the refusal's rule, the word before the first `:`. In the usage log, a `refused` check is a block.
- **An error** or **a cancellation** is a hook record that failed or was cut off, by a timeout for example.
- **An override** is a check that was switched off: an `off` outcome in the usage log, with the record's `reason`.
- `medianMs` and `slowestMs` exist only where a record holds a duration: plugin hooks, Stop hooks, hooks that print, and usage-log records with `durationMs`.
- `sessions` on a hook row lists the sessions with a block or an override. A skill row counts the uses by Claude and by you (a slash command), and lists the sessions that used it.
- `unread` counts the records the script could not read and the files holding them. A transcript it can't open is one record. When `unread` is high, the transcript format may have changed and the counts may be low.
- A hook removed from settings still shows a row, with 0 runs, when its refusals are in the window.

## The usage log

Some checks leave no trace in a transcript: a git hook, or a check someone switched off. A hook can record those itself by appending one JSON object per line to any file `usage/*.jsonl` in the Claude folder.

| Field | | Meaning |
|---|---|---|
| `time` | required | text, RFC 3339: when it ran |
| `hook` | required | text: the hook's name, such as `pre-push` |
| `checks` | required, at least one | check name to outcome: `pass`, `refused` or `off` |
| `reason` | optional | text: why a check was off |
| `session` | optional | text: the Claude session it ran in (`CLAUDE_CODE_SESSION_ID`), or empty |
| `durationMs` | optional | a whole number, not in quotes: how long the hook took |

Other fields are ignored. Every record is a run of each of its checks; `refused` is a block; `off` is an override. A line that is not JSON, lacks a required field or has another outcome counts as unread. An optional field of another type is left out and the record still counts.

A git `pre-push` hook that records its lint check:

```sh
make lint && outcome=pass || outcome=refused
printf '{"time":"%s","hook":"pre-push","checks":{"lint":"%s"},"session":"%s"}\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$outcome" "${CLAUDE_CODE_SESSION_ID:-}" >> ~/.claude/usage/git-hooks.jsonl
[ "$outcome" = pass ]
```

The folder has to exist: `mkdir -p ~/.claude/usage` once.

## Rule owners

A refusal that names its command (`PreToolUse:Bash hook error: [/path/to/hook]: ...`) goes to that hook. Many refusals name none, and then the script has to work out which hook refused. To have a hook's blocks counted per rule, and on the right row:

- Start the refusal's message with `<rule>: `, as in `no-push-to-main: push to a branch instead`. The word before the first `:` is the rule.
- Name the rule after the hook: the rule `lint` finds the one hook whose program contains `lint`.
- Or list it in `usage/owners.json`, which maps a rule to text its hook's program contains: `{"no-push-to-main": "git-guard"}`.

When exactly one hook on that event and tool is found that way, it gets the block. Otherwise the block goes to the only hook that could have refused it, and failing that to a row `<event>:<tool> unattributed`.

## Limits

- Only your own `settings.json` is read. Hooks declared in a project's `.claude/settings.json` or `settings.local.json` get a row only when they leave hook records in a transcript, as a plugin's hooks do.
- A plugin hook's key is its whole command, which can be long.
- A PreToolUse hook that passes silently leaves no record, so its runs are the tool calls its matcher covers, not runs the hook reported.
- Counts follow what Claude Code writes to its transcripts. When that format changes, `unread` goes up.

## Running the tests

```bash
cd plugins/usage-review && python3 -m unittest discover -s tests
```

The tests run the real `usage.py` against a throwaway Claude folder. [CONTRIBUTING.md](../../CONTRIBUTING.md) says what a change needs.

## Licence

[MIT No Attribution](../../LICENSE).
