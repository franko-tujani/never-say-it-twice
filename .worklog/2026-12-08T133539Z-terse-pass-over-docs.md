**Their words:**

all looks good, run all the docs through the terse check to reduce cognitive load including code comments

**What I did:**

- Franko's voice check (`wf voice check`) only knows posts: comments, descriptions, PR texts and commits. I wrote a small scanner outside the repo that feeds it one paragraph, list item, table cell or comment block at a time, and ran it over the README, the design docs and plans, the demo scripts and tapes, the plugin's code and its tests.
- I applied its length rule (90 words a block) and its filler-word rule. I did not apply its rules against headings, tables, bold lead-ins and long lists: those are for posts, and the docs need them to be scanned.
- It found no filler anywhere and nothing to change in the plugin's code comments or the tests. It flagged 17 blocks over 90 words: 8 in the README, 2 in the demo scripts, 4 in one design doc, 1 in another, 1 in a plan, and a README table cell I pushed over the limit myself and then trimmed.
- I split or trimmed those blocks. In the README the long extension, `commands`, blocks and session-state items became short sub-items, two hook table cells lost what other sections already say, and the meaning of "Stale" moved under the table.
- I added one fact to the README's known limits, found while recording the video and reproduced by hand today: a write whose path sits in a shell variable is not seen by a block.
- I left alone: the remember skill and the `/nsit:rules` command (5 blocks of the skill are over 90 words, but that text is what Claude follows, and the video was recorded on it), the kit's own `try-plugin` and `check`, `CLAUDE.md` and the work log.
- The suite passes (256 tests) and `./check` passes. Following Franko's standing instruction for this repo, I push the branch, open the PR and merge it in this same reply.

**Files changed:** `README.md`, `docs/demo/stage.sh`, `docs/demo/cuts.py`, `docs/superpowers/specs/2026-12-07-project-checks-and-trim-design.md`, `docs/superpowers/specs/2026-12-08-demo-video-v2-design.md`, `docs/superpowers/plans/2026-12-07-failure-judgement-and-late-checks.md`, `.worklog/` (this entry).

**Where it stands:** done once the PR merges. Still Franko's: the video link for the README and the hand-in. Open: whether the skill text gets the same pass, and the one line about always proposing a block.
