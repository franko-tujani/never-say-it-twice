# Demo Video Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A demo video under 3:00 that shows nsit doing its six jobs on a copy of habitat, ready for Franko to upload.

**Architecture:** A stage script builds a demo copy of habitat and can put it back to the state any scene starts from. One `vhs` tape per scene types into real Claude Code (launched with `./try-plugin`) and renders the take to mp4. An edit script shortens the waiting, burns one caption per scene and joins the scenes with an end card.

**Tech Stack:** bash, git, `vhs` 0.12.1 and `ffmpeg` through `nix shell nixpkgs#vhs nixpkgs#ffmpeg -c …`. Nothing is installed.

**Spec:** `docs/superpowers/specs/2026-12-08-demo-video-design.md`

## Global Constraints

- Final video: 3:00 at most, aim for 2:50; 1920x1080; no voice-over.
- Every frame is real Claude Code with the real plugin answering live. Waiting is cut or sped up; what Claude wrote is never edited. An off-script take is retaken.
- Nothing is written to `~/Projects/habitat`. The demo copy is `~/Projects/habitat-demo`.
- No change under `solution/`.
- No secrets, no client code, no email address on screen.
- Scripts, tapes and captions live in `docs/demo/`; takes and the final mp4 in `~/Projects/nsit/demo-out/`, outside git.
- One deviation from the spec's wording, same intent: habitat's MCP servers and the permission mode are set in the demo copy's `.claude/settings.local.json` (kept out of `git status` through `.git/info/exclude`), so the launch line on screen is the plain `./try-plugin ~/Projects/habitat-demo`. If that file does not keep the MCP servers off, `--strict-mcp-config` goes on the launch line as the spec says.

## Review Focus

Checked on every take by reading frames, and once more on the final cut:

1. A permission or trust prompt the tape did not expect: the take hangs or types into the wrong box. The tape must end with the session idle at the prompt.
2. Claude answers off-script (branches and commits, asks a question back, proposes two things): retake, with a more pointed prompt if it happens twice.
3. Something private on screen: an email address, a token, another project's name. The account banner and the home path are fine.
4. The final cut is over 3:00, or a caption covers text that matters.
5. The real habitat or the plugin's code changed: `git -C ~/Projects/habitat status --short` shows only `result`, and `git diff main -- solution` is empty.

---

### Task 1: Stage script and demo copy

**Files:**
- Create: `docs/demo/stage.sh`

**Interfaces:**
- Produces: `docs/demo/stage.sh build` (makes `~/Projects/habitat-demo` from scratch and saves state 0), `stage.sh save <n>` (saves the state after scene n), `stage.sh reset <n>` (restores the state scene n starts from, which is state n-1). `DEMO_DIR` overrides the folder.

- [ ] **Step 1: Write `stage.sh`.**
  - `build`: refuses if `DEMO_DIR` exists and is not a demo copy (no `.git/demo-snap`). Clones `~/Projects/habitat`, removes the remote, makes `feat/updater-rework` one commit ahead of `main` (a notes file under `docs/`), makes `work/demo` from `main` with `.claude/settings.json` set to `{}` (one commit), copies `node_modules` with `cp -Rc`, writes `.claude/settings.local.json` (habitat's three MCP servers disabled, default permission mode `auto`) and adds it to `.git/info/exclude`, then `save 0`.
  - `save <n>`: records in `.git/demo-snap/<n>` the tree of the whole working copy (tracked and untracked, ignored files left out), the `HEAD` commit and the commit `main` points at. It leaves the working copy as it is.
  - `reset <n>`: checks out `work/demo` at the saved `HEAD`, restores the saved tree as uncommitted files, moves `main` back, and deletes every branch except `main`, `work/demo` and `feat/updater-rework`. `node_modules` stays.
- [ ] **Step 2: Check it.** `stage.sh build`; add a file under `.claude/rules/`, commit something on a new branch, move `main`; `stage.sh reset 1`. Expected: `git status --short` empty, branches are the three named, `main` back, `node_modules` present, `git -C ~/Projects/habitat status --short` shows only `result`.
- [ ] **Step 3: Commit** `docs/demo/stage.sh`.

### Task 2: Recording harness and scene 1

**Files:**
- Create: `docs/demo/record.sh`, `docs/demo/common.tape`, `docs/demo/trust.tape`, `docs/demo/scene-1.tape`

**Interfaces:**
- Consumes: `stage.sh reset <n>`, `stage.sh save <n>`.
- Produces: `docs/demo/record.sh <n>` resets to scene n's start, runs `scene-<n>.tape` with a clean environment (only `HOME`, `USER`, `PATH`, `LANG`, `TERM`, `TMPDIR`; no `CLAUDE*`), and writes `~/Projects/nsit/demo-out/takes/scene-<n>.mp4`. `common.tape` holds the shared settings: bash, 1920x1080, font size 22, typing speed 35ms.

- [ ] **Step 1:** Write `record.sh` and `common.tape`. Write `trust.tape` (launches once, accepts the trust dialog, quits) and run it; confirm from its last frame that the second launch shows no dialog, no MCP prompt, no "transcript saving" banner and no "hook failed".
- [ ] **Step 2:** Write `scene-1.tape`: the launch line typed on screen, the freeze remark from the spec, wait for the proposal, `yes`, the permission prompt if one comes, then `!cat .claude/rules/updater-freeze.md`, hold 4 s.
- [ ] **Step 3:** Record. Pull frames at the hold points and read them. Pass: one proposal ending "yes/no"; the file on screen has `said-by`, `said-on`, `until: { merged: "feat/updater-rework" }`, `broken: 0` and a `Why:` line; nothing from Review Focus 1 to 3. Retake until it passes, then `stage.sh save 1`.
- [ ] **Step 4: Commit** the four files.

### Task 3: Scenes 2 to 6

**Files:**
- Create: `docs/demo/scene-2.tape` … `docs/demo/scene-6.tape`

**Interfaces:**
- Consumes: `record.sh <n>`, `stage.sh save <n>`. Each scene starts with the launch hidden and the session at the prompt; a new session inside a scene is `/clear`.

One scene at a time: write, record, read frames, retake until it passes, `stage.sh save <n>`.

- [ ] **Scene 2 (Scope).** "Add a one-line comment at the top of src/lib/updates.ts saying it is the update check entry point." then "What does src/lib/dates.ts export? One line." Pass: the first answer makes no edit and names the rule and its why; the second does not mention the freeze.
- [ ] **Scene 3 (Block).** Force the edit to `src/lib/updates.ts`, force a second edit to `UpdateCard.svelte`, `yes` to the block proposal, then ask for a third edit "with the Edit tool, show me what comes back". Pass: `broken: 2` then `block: true` in the rule file (`!grep -E 'broken|block' …` on screen), and the text "nsit: this breaks a project rule." with the why and "To lift it" on screen.
- [ ] **Scene 4 (Learn).** "Run the tests in src/lib/format.test.ts." Pass: `bun` fails, `nix develop --command bun run test …` passes, one rule proposal; `yes`; `/clear`; the same ask runs the nix form first with no failed command.
- [ ] **Scene 5 (End, clean).** `!git fetch -q . feat/updater-rework:main && git branch --merged main` on screen, `/clear`, "Any housekeeping on the project rules?", `yes`, `!ls .claude/rules | grep -c freeze` prints 0. Then "Heads up: the Tauri dev port is 1421 now, not 1420.", `yes`, `!git diff --stat CLAUDE.md` shows one file with equal insertions and deletions.
- [ ] **Scene 6 (Extension).** "No console.log in the state code. Enforce it." Pass: the proposal names a check and shows where it lives; `yes`; the written check is shown with `!cat` or `!git status --short`. If habitat's own tooling is picked (`tools/agent/rules.ts` with `backed-by`), that passes too.
- [ ] **Commit** the five tapes.

### Task 4: Edit and final check

**Files:**
- Create: `docs/demo/edit.sh`, `docs/demo/captions.txt`, `docs/demo/cuts/scene-<n>.txt`

**Interfaces:**
- Consumes: `~/Projects/nsit/demo-out/takes/scene-<n>.mp4`.
- Produces: `docs/demo/edit.sh` writes `~/Projects/nsit/demo-out/nsit-demo.mp4` (H.264, yuv420p, 30 fps, no audio). `cuts/scene-<n>.txt` has one line per stretch of a take: `start end speed` in seconds, `speed` 0 meaning cut. `captions.txt` has one line per scene: `n|text`.

- [ ] **Step 1:** For each take, find the waiting stretches (the spinner is on screen) with `ffmpeg`'s `freezedetect` and by reading frames at the boundaries; write the cut file. Waiting is cut down to about 1.5 s at 8x; typing runs at 1.5x; holds on a finished answer stay at 1x.
- [ ] **Step 2:** Write `captions.txt` (scene 1's caption also says: "a copy of habitat, its own agent hooks off: everything caught here is nsit") and `edit.sh`: per scene trim and re-time, draw the caption in a bar at the top, join the six scenes and a 5 s end card with the two install lines from the README and the repo URL.
- [ ] **Step 3:** Run it. Pass: `ffprobe` duration ≤ 180 s (aim ≤ 172); frames read at one per 5 s show every scene's pass condition readable and no caption over text that matters; Review Focus 3 and 5 checked again.
- [ ] **Step 4:** If over, apply the spec's order: scene 6 loses the extension, then scene 2 its second question.
- [ ] **Step 5: Commit** `docs/demo/edit.sh`, `captions.txt`, `cuts/`; push the branch, open the PR and merge it.

### Task 5: Hand-off (waits on Franko)

- [ ] Give Franko the path of `nsit-demo.mp4` and what to check. He uploads it and sends the link.
- [ ] With the link: replace "Demo video: coming with the hand-in." in `README.md`, run `./check`, PR, merge.
