**Their words:**
- `/superpowers:subagent-driven-development Execute @never-say-it-twice-starter/docs/superpowers/plans/2026-12-07-project-checks-and-trim.md`
- "one issue that i noticed is that claude frequently hits zsh and bash issues because i use fish but no attempt is ever made to fix it to always use fish etc, why?"

**What I did:**
- Ran the pre-flight scan on the plan and wrote rulings to the SDD ledger (branch base, CLAUDE.md command scope, deny text with the line number).
- A helper agent ran Task 1's two live habitat sessions with the gone-word parser off. It told me run 2 offered to reword the `svelte.config.js` line, so the parser stays and nothing was committed.
- A helper agent did Task 2 (CLAUDE.md commands naming a missing script or make target are Stale, bun known); a reviewer agent approved it.
- A helper agent did Task 3 (repeated approval counts identical 2 to 6 word replies by hash, no word lists) and the README sentences; a reviewer agent approved it; the same helper fixed three small review notes and I checked that diff and ran the suite (147 OK).
- I ran `./check` (no FAIL), opened PR #8 and merged it, then branched `feat/check-files` from main and started a helper on Task 4.
- Answered the fish question: Claude Code runs tool commands in bash or zsh, not fish; fish config isn't loaded, and nothing carries a fix across sessions. Suggested making zsh's non-interactive startup set the same env.

**Files changed:** solution/scripts/nsitlib/checks.py, solution/scripts/nsitlib/events.py, solution/scripts/nsitlib/state.py, solution/tests/test_session_start_stale.py, solution/tests/test_hooks_approvals.py, README.md (merged in #8); Task 4 in progress.

**Where it stands:** not finished. PR A merged; Task 4 (check file module) is running, Tasks 5 to 8 and PR B to follow.
