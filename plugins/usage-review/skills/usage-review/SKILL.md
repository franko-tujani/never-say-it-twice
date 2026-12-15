---
name: usage-review
description: Use when the user asks which hooks or skills to change, remove or loosen, how often a hook blocks or is overridden, or wants a review of their Claude Code hooks and skills from real use.
---

# Usage review: which hooks and skills to change

## Overview
One read-only pass over the usage records the plugin's `usage.py` builds from Claude Code's transcripts, `settings.json` and the usage log (`usage/*.jsonl` in the Claude folder). It finds the hooks and skills that block too often, get overridden, fail, run slowly or never run, reads the cited records, and proposes one change each. It changes nothing and never writes under `~/.claude/projects/`.

## Step 1: count
Run in any directory, with the user's window (`7d`, `90d`, `2026-11-01`), else `30d`:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/usage.py" --json --since 30d
```

Say the window and the `unread` count first. When `unread` is not zero, the transcript format may have changed: say that the numbers may be low.

The JSON has `since`, `hooks[]` (`key`, `runs`, `blocks`, `errors`, `cancelled`, `overrides`, `rules`, `medianMs`, `slowestMs`, `sessions`), `skills[]` (`name`, `byClaude`, `byUser`, `sessions`), `events[]` (`kind` `block`, `override`, `error` or `cancelled`, `hook`, `rule`, `session`, `path`, `line`, `time`, `reason`) and `unread` (`records`, `files`). Without `--json`, the command prints the same as a table.

## Step 2: pick the outliers
A hook row is an outlier when it has:
- a block rate (`blocks` / `runs`) of at least 10% with at least 5 blocks
- any override
- any errors or cancellations
- a `medianMs` over 500 or a `slowestMs` over 5000, where durations exist (only some rows hold them). A cancelled hook's duration can be a timeout of many minutes: that counts as slow, but say it was a timeout or cancel.

Rows that are not outliers:
- `runs` 0 and `blocks` above 0: the hook was removed from settings during the window (often an older script a current hook replaced). Report it as retired, not as an outlier or a dead hook.
- `runs` 0 and no blocks: report it as possibly dead.
- `<event> (no command)` and `<event>:<tool> unattributed` rows are counted but belong to no single hook. Mention them only when they are large.

## Step 3: read the records
For each outlier, read only its events' lines (the `events[]` whose `hook` is that row's key): blocks and overrides, and for a row with errors or cancellations its `error` and `cancelled` events, cited the same way. Transcript lines can be a megabyte or more, so never `cat` a transcript and never print a line whole:

```bash
wc -c <path>                                   # measure the file first
sed -n '<a>,<b>p' <path> | cut -c1-2000        # a = line - 10 (at least 1), b = line + 10: compute both numbers
sed -n '<a>,<b>p' <path> | jq -c 'select(.type=="user" or .type=="assistant" or .type=="attachment") | {type, ts: .timestamp, text: ((.message.content // .attachment) | if type=="string" then . else tostring end | .[0:400])}'   # or one short summary per record
```

Read about 20 lines around `line`, only that window, always cut or truncated. What the records hold:
- a refusal: a `user` record whose `message.content[]` has a `tool_result` with `is_error` true and text `<Event>:<Tool> hook error: ...`
- Claude's next actions: `assistant` records, `message.content[]` with `text` and `tool_use` blocks
- the user's own words: `user` records whose `message.content` is a string
- a Stop block: an `attachment` record of type `hook_blocking_error`
- a hook error or cancellation: an `attachment` record of type `hook_non_blocking_error` or `hook_cancelled` (its `stderr`, `exitCode` or `timedOut` say why)

When an event's `path` is under `usage/`, it is a usage-log record, not a transcript: read that one line (small JSON: time, hook, checks, reason, session). When its `session` is set, find that session's transcript (`~/.claude/projects/*/<session>.jsonl`) and look around the record's time the same way.

Sort each block into:
- **right**: Claude then did the work the rule wanted
- **wrong**: overridden, worked around, or the user said the rule was wrong
- **unclear**

## Step 4: propose
One change per hook or skill: remove, loosen, speed up, or reword its message. Give the counts (runs, blocks, right / wrong / unclear, overrides, errors, cancellations) and two or three cited `<path>:<line>` records; an error or cancellation cites its `error` or `cancelled` event the same way.

For skills with no uses, point at `/skill-doctor` instead of counting. Finding where a new hook is needed is not this skill's job: the `nsit` plugin does that.

## Step 5: change nothing
Proposals stay in chat. A change the user picks goes through the person's normal way of changing things.
