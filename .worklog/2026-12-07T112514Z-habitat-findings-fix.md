**Their words:**

fix all three, same flow

**What I did:**

- I created branch `fix/habitat-findings` from `main` and wrote a brief for the three habitat findings: the repeated offer to "fix" a line that already says a file is gone, the skill not reading a rule before suggesting changes, and the wide `/nsit:rules` table. A helper agent built them test-first (3642608).
- I re-checked on habitat myself, read-only. The line was still reported. I found why: the check stripped code spans from a cut-off window, and that hid the "no". I sent it back. The fix (60aaab4) masks code spans on the whole line, and its regression test fails on the old code. Habitat now gets no housekeeping note, and the scratch project still reports its real move.
- A reviewer agent found the gone-word check too broad: "Do not edit `x`" would hide a really deleted file. I sent the helper agent a tighter rule: only the token's own clause counts, weak words count only when directly before the token, strong words count anywhere in the clause. I also sent five small polish items.

**Files changed:** `solution/scripts/nsitlib/checks.py`, `solution/scripts/nsit.py`, `solution/skills/remember/SKILL.md`, `solution/tests/` (by the helper agent, on `fix/habitat-findings`).

**Where it stands:** not finished. The tightening is being built. After that: a re-check on habitat, a scoped re-review, the push, and the PR text for Franko.
