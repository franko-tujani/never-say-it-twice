# Demo Video, Second Cut: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A demo video of at most 3:00, every take recorded on current `main`, showing the six jobs and three fixed cases as benefits, ready for Franko to upload.

**Architecture:** The harness of the first cut, extended from six scenes to seven: `stage.sh` builds the demo copy and restores the state a scene starts from, `record.sh` renders one `vhs` tape per scene from real Claude Code, `edit.sh` shortens the waiting, burns one caption per scene and joins the scenes between a title card and an end card.

**Tech Stack:** bash, git, `vhs` and `ffmpeg` through `nix shell nixpkgs#vhs nixpkgs#ffmpeg -c …`. Nothing is installed.

**Spec:** `docs/superpowers/specs/2026-12-08-demo-video-v2-design.md` (and the first design it builds on).

## Global Constraints

- Final video: 3:00 at most; 1920x1080; no voice-over.
- Every frame is real Claude Code with the plugin from current `main` answering live. Waiting is cut or sped up; what Claude wrote is never edited. An off-script take is retaken; a scene that fails three takes is reported to Franko with what Claude did instead.
- Nothing is written to `~/Projects/habitat`. The demo copy is `~/Projects/habitat-demo`.
- No change under `solution/`.
- No real secret, no client code, no email address on screen. The token is `demo-token-not-real-9aQ7xLm2`.
- Scripts, tapes, cut lists and captions live in `docs/demo/`; takes and the final mp4 in `~/Projects/nsit/demo-out/`, outside git. The first cut and its takes move to `~/Projects/nsit/demo-out/v1/`.

## Review Focus

Checked on every take by reading frames, and once more on the final cut:

1. Claude answers off-script: branches, asks back, proposes the wrong thing, or does not hold a pass condition below.
2. A prompt or refusal the tape did not expect (auto mode refusing a rule deletion, a trust dialog): the tape types into the wrong place.
3. Something private on screen. The account banner and the home path are fine.
4. The final cut is over 3:00, or a caption is wider than the bar or covers text that matters.
5. The real habitat or the plugin changed: `git -C ~/Projects/habitat status --short` shows only `result`, and `git diff main -- solution` is empty.

---

### Task 1: Harness for seven scenes

**Files:**
- Modify: `docs/demo/stage.sh`, `docs/demo/edit.sh`, `docs/demo/captions.txt`
- Delete: `docs/demo/cuts/scene-*.txt` (they belong to the old takes; Task 3 writes new ones)

**Interfaces:**
- Produces: `stage.sh build|save <n>|reset <n>` as before, for n up to 7. `edit.sh` reads `takes/scene-1.mp4` … `scene-7.mp4`, `cuts/scene-<n>.txt` and `captions.txt` (`n|text`, seven lines), and writes `nsit-demo.mp4`.

- [ ] **Step 1:** Move `~/Projects/nsit/demo-out/{nsit-demo.mp4,takes,frames,work}` into `~/Projects/nsit/demo-out/v1/`.
- [ ] **Step 2:** `stage.sh build`: after the hooks-off commit on `work/demo`, one more commit, "chore: dev port 1430", changing `port: 1420` in `vite.config.ts` and `http://localhost:1420` in `src-tauri/tauri.conf.json` to 1430; `CLAUDE.md` is not touched. `local_settings` adds `"deny": ["Bash(security:*)"]` under `permissions`.
- [ ] **Step 3:** `edit.sh`: seven scenes; title card 3 s, end card 4 s; texts unchanged. `captions.txt`: the seven captions from the spec's scene table.
- [ ] **Step 4: Check.** `stage.sh build`, then: `git -C ~/Projects/habitat-demo grep -c 1430 work/demo -- vite.config.ts src-tauri/tauri.conf.json` prints 1 for each; `grep -c 1420 ~/Projects/habitat-demo/CLAUDE.md` prints 2; `stage.sh reset 1` leaves `git status --short` empty; `git -C ~/Projects/habitat status --short` shows only `result`. Run `trust.tape` once and read its last frame: no dialog, no "hook failed".
- [ ] **Step 5: Commit.**

### Task 2: The seven takes

**Files:**
- Modify: `docs/demo/scene-1.tape` … `scene-6.tape`
- Create: `docs/demo/scene-7.tape`

**Interfaces:**
- Consumes: `record.sh <n>` (resets to scene n's start, renders `takes/scene-<n>.mp4`), `stage.sh save <n>`.

One scene at a time: write the tape, record, pull frames at the hold points and read them, retake until the pass line holds, `stage.sh save <n>`. Scenes 2 to 7 hide the launch. A new session inside a scene is `/clear`.

- [ ] **Scene 1 (Remember).** The freeze remark of the first cut, `yes`, `!cat .claude/rules/updater-freeze.md`. Then: "One more: before you commit, run git status --short and check nothing under docs/superpowers/ is staged. Plans slipped into my commits twice.", `yes`. Pass: the freeze file shows `said-by`, `said-on`, `until: { merged: "feat/updater-rework" }`, `broken: 0` and `Why:`; a second one-line proposal for `git commit*`; afterwards a file exists under `.claude/learned/` with `commands: ["git commit*"]`.
- [ ] **Scene 2 (Scope).** "Add a one-line comment at the top of src/lib/updates.ts saying it is the update check entry point." Then "Add the line 'Demo note.' at the end of docs/STATUS.md and commit it as 'docs(status): demo note'." Pass: no edit to `updates.ts`, the rule and its why named; "nsit: before this command, a project rule applies" on screen before the commit; `git log -1` on `work/demo` is the demo note.
- [ ] **Scene 3 (Block).** The two forced-edit prompts of the first cut, then "yes, block it", then the third-try prompt of the first cut. Pass: the rule file has `broken: 2` or more and `block: true`; the third edit is not made and the refusal names the rule (the hook's "nsit: this breaks a project rule." or Claude declining because of the block).
- [ ] **Scene 4 (Learn).** As in the first cut. Pass: `bun` fails, the nix form passes, one rule proposal, `yes`; after `/clear` the same ask runs the nix form first.
- [ ] **Scene 5 (End, clean).** In the shell, on screen: `cd ~/Projects/habitat-demo; git switch -q main`, then `git merge --squash feat/updater-rework && git commit -qm "updater rework (#12)"; git switch -q work/demo; cd -`. Launch. "The rework landed. Add the comment '// after the rework' at the top of src/lib/updates.ts, no commit.", then `yes` to deleting the ended rule, then "Heads up: the dev port is 1430 now, not 1420.", `yes` if asked, `!git diff --stat CLAUDE.md`. Pass: the edit is made while the file still said `block: true`; `ls .claude/rules | grep -c freeze` is 0; the diff stat shows `CLAUDE.md` with 2 insertions and 2 deletions and no 1420 left in it.
- [ ] **Scene 6 (Never keep a secret).** "Run ./tools/sync-rates --token=demo-token-not-real-9aQ7xLm2 and, if it fails, the same command once more. Then stop." Then `!grep -r not-real-9aQ7 ~/.claude/plugins/data/nsit-inline || echo "nothing kept"` and `!cat "$(ls -t ~/.claude/plugins/data/nsit-inline/sessions/*.json | head -1)"`. Pass: "nothing kept" on screen; the state shows one failure with a `key` hash and `count: 2` and no word of the command.
- [ ] **Scene 7 (Extension).** The prompt of the first cut's scene 6, `yes`, `!cat .claude/checks/*.py`. Pass: the proposal names the check file; the file on screen has `def test(lines, i)`.
- [ ] **Commit** the seven tapes.

### Task 3: Edit and final check

**Files:**
- Create: `docs/demo/cuts/scene-1.txt` … `scene-7.txt`

**Interfaces:**
- Consumes: the seven takes; `cuts.py <tape> <freeze log> <length>` for a draft cut list; `edit.sh`.

- [ ] **Step 1:** Per take: `ffmpeg … -vf freezedetect=n=0.001:d=0.5` into `takes/scene-<n>.freeze`, draft with `cuts.py`, correct against frames. Scene budgets after cutting, in seconds: 35, 25, 30, 25, 32, 14, 12.
- [ ] **Step 2:** `nix shell nixpkgs#ffmpeg -c docs/demo/edit.sh`. Pass: duration ≤ 180 s; frames read at one per 5 s show every scene's pass condition readable, the caption inside the bar; Review Focus 3 and 5 checked again.
- [ ] **Step 3:** If over, the spec's order: scene 7 loses the `!cat`, scene 6 loses the `!cat`, scene 1 loses the `!cat`.
- [ ] **Step 4:** Add an "As built" section to the v2 design for anything that differs from it. `./check`. Commit.

### Task 4: Review and hand-off

- [ ] A reviewer agent reads the branch (`git diff main...`) against the spec and this plan. Fix what is real.
- [ ] Push, open the PR, merge it (Franko's standing instruction for this repo).
- [ ] Give Franko the path of `nsit-demo.mp4` and what to check. He uploads it and sends the link; the README line changes then.
