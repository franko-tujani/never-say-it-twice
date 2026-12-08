**Their words:**

approved, build it

**What I did:**

- I wrote a build plan for the demo video and carried it out myself on `docs/demo-video`.
- I wrote `docs/demo/stage.sh`, which builds a throwaway copy of habitat next to the real one (remote removed, a work branch, habitat's own agent hooks off, its MCP servers off) and can put it back to the state any scene starts from. The real habitat was only read.
- I recorded six scenes with `vhs` from `nix shell`, one tape each, typing into real Claude Code started with `./try-plugin`. Scenes 1 to 5 passed on the first usable take. Scene 1 was recorded twice: the first take played three times too fast because the recorder dropped frames at full HD, so I set it to 10 frames per second.
- Scene 6 took three takes. Asked to "enforce it", Claude wrote an ESLint entry and committed it before proposing any rule, twice. I reworded the prompt as a temporary rule to remember with a check; that take gave the proposal, the rule file and the check file.
- I wrote `docs/demo/edit.sh` and the cut lists: waiting is shortened, each scene gets one caption, and a title card and an end card are added. I corrected three cut lists by hand. The video is 2:50, outside the repo.
- I read frames from every scene of the final cut: the rule file with who, when, why and end condition; the session holding off; `broken: 2`, the block and the refused edit; `bun` not found, the nix form and the learned rule; the ended rule deleted and two `CLAUDE.md` lines replaced in place; the check file.
- A reviewer agent read the branch. It told me of no blockers. I fixed two things it found in the stage script, each reproduced first on a throwaway repo (a build that dies could not be rebuilt; a reset did not restore the local settings file), and added an "As built" section to the design for the places the video differs from it. I left the tapes' fixed waits as they are and listed four small findings as not done.
- I ran `./check` (all good); nothing under `solution/` changed.
- Following Franko's standing instruction for this repo, I push the branch, open the PR and merge it in this same reply.

**Files changed:** `docs/demo/` (stage.sh, record.sh, edit.sh, cuts.py, the tapes, cut lists, captions), `docs/superpowers/specs/2026-12-08-demo-video-design.md`, `docs/superpowers/plans/2026-12-08-demo-video.md`, `.worklog/` (this entry).

**Where it stands:** the video is made and waits for Franko to watch, upload and send the link; the README still says the video is coming. "Login expires in 3 days" shows at the start of every scene; removing it needs his `/login` and a re-record.
