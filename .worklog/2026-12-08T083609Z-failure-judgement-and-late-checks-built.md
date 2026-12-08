**Their words:**

- "approved, build it"
- "retry"

**What I did:**

- I wrote the build plan and carried it out myself on `trim/check-at-second-break`, test first where there was code.
- Job 4: the always-on session line and the skill now have Claude propose a rule when it sees a wrong command and finds the working one, with no hook message needed. Checks: a new rule is the rule file only; its check comes at the second break or when the person asks.
- I ran live `claude -p` sessions, nsit only, on copies of the smoke project and habitat clones in a temp folder outside my home `.claude`, with `security`, `curl`, `gh`, `nix`, `ssh` and `git push` denied. The runs showed three gaps, which I fixed in the skill: the learned rule only showed when the wrong command was about to run (now global), a correction against a kept rule wasn't counted, and a new rule was folded into a hand-written file with no count.
- After the fixes all five proofs passed: wrong command gives a rule and the next session runs `make unit` first; a real red test gives no proposal; a remark is saved in about 10 s with no check; two corrections give a count of 2 and a proposal naming the check; "enforce it" names the check at once.
- A reviewer agent read the branch. It told me a rule for a missing make target would be listed as Stale every session; I fixed that with a failing test first. It also found wording gaps ("block it" on a freeze, the README not saying a correction counts, a glob that could match the working command, a team check called a block), which I fixed as text. I left three small findings open.
- I reran the main proof after the review fixes: it passed. Suite 202 tests, `./check` no FAIL, plugin validation passes.
- A safety check refused my removal of the temp folder with the live copies, so it is still there for Franko to delete.
- The session stopped before the push; on "retry" I wrote this entry and went on to push, open the PR and merge.

**Files changed:** `solution/scripts/nsitlib/events.py`, `solution/scripts/nsitlib/checks.py`, `solution/skills/remember/SKILL.md`, `solution/tests/test_session_start_ended.py`, `solution/tests/test_session_start_stale.py`, `README.md`, `docs/superpowers/specs/2026-12-07-failure-judgement-and-late-checks-design.md`, `docs/superpowers/plans/2026-12-07-failure-judgement-and-late-checks.md`

**Where it stands:** built and reviewed; the PR is next. Still Franko's: the demo video, the Keychain token, and the temp folder.
