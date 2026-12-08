**Their words:**

approved, build it

**What I did:**

- I wrote a build plan for the second cut and carried it out myself on `docs/demo-video-v2`.
- I moved the first cut and its takes into a `v1` folder next to the new one, and changed the stage script: the demo copy's dev port really moves to 1430 (one commit), and the Keychain tool is denied in the copy.
- A first take of scene 2 said "following your global instructions". I looked in the session's record: Claude Code loads the personal `CLAUDE.md` for any project under the home folder, with `./try-plugin` too. I moved the demo copy outside the home folder and retook scenes 1 and 2. No session in the final cut loaded it. The first cut's sessions did.
- I recorded seven scenes with `vhs`, each typed into real Claude Code. Scenes 1, 2, 4, 6 and 7 passed on the first take at the new place.
- Scene 3 took two takes. In the first, Claude made the edits through the shell, the second one through shell variables, which the plugin's hooks do not see, and then said on screen that the block covers edit tools only. I dropped that take and added "with the Edit tool" to the two prompts. In the kept take the hook counts both breaks and suggests the block, "yes, block it" turns it on, and the third edit is refused.
- Scene 5 took three takes. In the first, `git show` put Franko's email address on screen; I made git in the copy show a stand-in address and retook it. In the second, Claude edited with `sed`. A reviewer agent told me that this does not show the block lifting. I fed the same command to the hook by hand: refused while the rule is live, passed after the squash merge. A viewer still can't tell, so I retook the scene with the Edit tool.
- The script that drafts cut lists could not tell typing from stillness in these takes, so I wrote the seven cut lists by hand from the still stretches `ffmpeg` found, and checked them against contact sheets of the takes and of the final cut.
- The video is 2:55, outside the repo. I read 28 hold frames and both cards from the final cut, and scene 5 again after its retake.
- The reviewer agent read the branch. It told me of the scene 5 point above and of smaller things I left as they are: raw git formats can still show the email, the plan keeps the first path of the demo copy, and scene 6's caption is worded differently from the design's table. It told me the cut lists, the scripts' round trip and `./check` were fine, and that nothing under `solution/` changed.
- I added an "As built" section to the design. `./check` passes.
- Following Franko's standing instruction for this repo, I push the branch, open the PR and merge it in this same reply.

**Files changed:** `docs/demo/` (stage.sh, edit.sh, captions, the seven tapes, the cut lists; the old cut lists and a compiled file removed), `docs/superpowers/specs/2026-12-08-demo-video-v2-design.md`, `docs/superpowers/plans/2026-12-08-demo-video-v2.md`, `.worklog/` (this entry).

**Where it stands:** the second cut is made and waits for Franko to watch, upload and send the link; the README still says the video is coming. "Login expires in 3 days" still shows at the start of each scene. The one-line change to the skill about proposing a block is still unanswered and not made.
