# Changelog

Each entry names its plugin.

## usage-review 0.1.0, 2026-12-15

- A new plugin. `usage.py` counts how often Claude Code's hooks and skills ran, blocked, failed and were overridden, from the transcripts and `settings.json`, as a table or JSON. It only reads.
- The usage log: any hook can append a record to `usage/*.jsonl` in the Claude folder and be counted. `usage/owners.json` says which hook a rule belongs to when its name doesn't.
- The `usage-review` skill reads the counts and the records behind them, and proposes one change per hook or skill.

## nsit, next

- The repo holds more than one plugin: nsit's README moved to `plugins/nsit/README.md`.
- The `check` and `try-plugin` scripts are gone. CI runs each plugin's tests itself, on Linux for a pull request and on macOS after the merge, and `CONTRIBUTING.md` has the commands to validate a plugin and to try one.

## nsit 0.2.0, 2026-12-15

- After a typed yes, Claude keeps, changes or deletes a rule by running `nsit.py keep` or `nsit.py drop`. A hook lets that command run with no second permission prompt, only when the reply ended with a proposal and the next message was a yes.
- The same works in a scripted run: `claude -p`, then `--resume` with the yes.
- `keep` picks the file name and the folder, stamps `said-by` and `said-on`, and refuses a secret, a line break in a value and a branch that already counts as merged.
- A new Stop hook asks Claude once, at the end of a long turn, whether your message held something worth keeping. Not in a `claude -p` run.
- Deleting a rule is proposed as a `nsit housekeeping:` list.
- The header parser reads a backslash inside double quotes as an escape.
- The plugin moved from `solution/` to `plugins/nsit/`. The repo got a licence, CI and this file.

## nsit 0.1.0, 2026-12-08

The first version, built for the "Never say it twice" hackathon.

- Rules as files under `.claude/rules/` and `.claude/learned/`, with who said it, when and why.
- Reminders where a rule applies, break counts, and a block once a rule has been broken twice.
- Rules that end by date, merged branch, file or a stated moment.
- Check files for rules a glob can't say.
- Housekeeping at session start: ended, stale, duplicate and unused rules.
- A guard that keeps secrets out of rule files and `CLAUDE.md`.
