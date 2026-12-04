# Ways to build it

**Their words:**

seems good so far

**What I did:**

- Took their OK on the playback: one rule file per rule in `.claude/rules/`, `CLAUDE.md` kept clean, hooks for timing, end conditions, staleness, failures, secrets and escalation.
- Set out the ways to build the hook scripts: Python 3 standard library (my pick), Node with no dependencies, or Bash with jq. I said why I dropped the Go program and a model call on every prompt, and asked which one they want.

**Files changed:** none

**Where it stands:** waiting for them to pick how to build it.
