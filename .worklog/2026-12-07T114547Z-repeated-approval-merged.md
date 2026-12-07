**Their words:**

yes, add the repeated-approval check

**What I did:**

- I created branch `feat/repeated-approval` and wrote a brief. A helper agent built it (7fe699f): the UserPromptSubmit hook counts short action approvals per session, and on the second identical one it tells Claude to propose a standing rule. The skill and README say how.
- A reviewer agent found three important issues: refusals ("don't merge it") counted as approvals, leftover words (possibly secrets) were stored, and plain instructions counted. I decided the fixes: refusals and questions never count; the key is only the action words; a prompt counts only with an affirmation or at most 2 words left. The helper agent built them (229ecff). A re-review found contractions like "won't" and "can't" still counted, so the helper agent added an explicit list (cf650bd).
- I ran the real hook myself on a sequence of prompts after each round. The second "yes, open it" nudged; refusals, questions and "run the tests" stayed quiet; the session file held only action words and counts.
- Following Franko's standing instruction for this repo, I pushed, opened PR #5 and merged it (8a04412). On `main` the 139 tests pass, and `./check` shows no FAIL; its one WARN is the home-folder path in an earlier work-log entry.

**Files changed:** `solution/scripts/nsitlib/events.py`, `solution/scripts/nsitlib/state.py`, `solution/skills/remember/SKILL.md`, `README.md`, `solution/tests/test_hooks_approvals.py` (by the helper agent, merged via PR #5).

**Where it stands:** done. Still Franko's: the live `./try-plugin ~/Projects/habitat` run and the demo video. This entry goes in with the next PR.
