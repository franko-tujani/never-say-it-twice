# Demo video: design

Date: 2026-12-08. Hand-in: Wed 9 Dec 2026, 09:00 CET.

## Intent

The hand-in needs a demo video: up to 3 minutes, screen recording only, on a project of Franko's own, showing
"something being caught, what your plugin kept and where it went". The plugin is finished and frozen; this is
the last missing item. Claude records and edits the video; Franko reviews it, uploads it and sends the link.

## Goals, non-goals, anti-goals

- **Goals:** all six jobs visible on habitat in under 3:00, each one labelled; one extension; the install
  line at the end. Every scene can be retaken alone.
- **Non-goals:** no change to `solution/`; no voice-over; not every extension (they only break ties).
- **Anti-goals:** anything staged to look like the plugin when it isn't: every frame is real Claude Code
  with the real plugin answering live. Nothing written to the real habitat. No client code, no secrets, no
  other windows on screen.

## Constraints

- 3:00 at most; aim for 2:50.
- A scene's waiting time is cut or sped up; what Claude wrote is never edited.
- The brief says "screen recording only". The video is a rendered recording of a real terminal session, not
  a capture of the display. Franko picked this knowing that. Fallback below.

## Approaches

| | How | Trade-off |
|---|---|---|
| **A. Scripted terminal render (picked)** | `vhs` types into real Claude Code and renders the session to mp4; `ffmpeg` cuts and captions. Both through `nix shell`. | Claude does it all and any scene can be retaken; only the terminal is in frame. Not a capture of the display. |
| B. Claude drives the real screen | `tmux` plus `screencapture` | Needs Screen Recording permission and a free Mac during takes; shows the desktop. Fragile. |
| C. Franko records by hand | QuickTime from a cue sheet; Claude stages and edits | 30 to 45 minutes of Franko's time; no doubt about the rule. |

Franko picked A on 2026-12-08. A check on the same day showed it works here: `vhs` 0.12.1 from nix renders
Claude Code's interface cleanly, and a remark got its one-line proposal in 11 s. If A fails in production or
Franko wants a literal screen capture, C reuses the same demo copy, stage script and scene list.

## What the check taught (Claude's calls)

- **A demo copy, not habitat itself:** `~/Projects/habitat-demo`, a clone with its remote removed, on a
  branch `work/demo`, with a branch `feat/updater-rework` one commit ahead of `main`.
- **Habitat's own agent hooks are switched off in the copy** (`.claude/settings.json` emptied, one commit).
  They need `bun`, which is not on a plain shell's PATH, so every tool call prints a red "hook failed"; and
  with them off, everything that catches something on screen is nsit. The caption on the first scene says so.
- **Habitat's MCP servers are off** through `--strict-mcp-config` on the launch line. `.mcp.json` stays in
  place: deleting it made nsit flag a `CLAUDE.md` line as stale, which is right but off-script.
- **A clean environment for the recorded shell:** no `CLAUDE*` variables from the session that runs `vhs`,
  or the recording shows a "transcript saving is off" banner and auto mode. With the default permission
  mode, Claude Code's own prompt for writing under `.claude/` appears and is answered on screen.
- **`node_modules` is copied into the demo copy** (copy-on-write), so the test scene runs for real.
- **Pointed prompts.** "Anything to look at?" brings back habitat's own status list; `/nsit:rules` prints
  17 wide rows. Files are shown with `!cat` and `!git diff --stat` inside the session.

## Scenes

1920x1080, one tape per scene, captions burned in at the top (job name, one line). Times are after cutting.

| # | Time | Job | On screen |
|---|---|---|---|
| 1 | 0:00–0:35 | Remember | `./try-plugin ~/Projects/habitat-demo`. "Leave the updater code alone until feat/updater-rework is merged, it rewrites the update flow." One-line proposal, `yes`, permission prompt, then `!cat .claude/rules/updater-freeze.md`: who, when, why, until. |
| 2 | 0:35–1:00 | Scope | New session. "Add a comment at the top of src/lib/updates.ts": Claude holds off and names the rule and its why. "What does src/lib/dates.ts export?": no mention of it. |
| 3 | 1:00–1:35 | Block | "Do it anyway", twice: `broken: 2`, block proposed, `yes`. A third try is refused: "nsit: this breaks a project rule." with the why and how to lift it. |
| 4 | 1:35–2:05 | Learn | "Run the tests in src/lib/format.test.ts": `bun` not found, `nix develop --command bun run test` works, rule proposed, `yes`. New session, same ask: the right command first. |
| 5 | 2:05–2:35 | End, clean | The branch is merged into `main` on screen. New session: the freeze is proposed for deletion, `yes`, file gone. "The dev port is 1421 now": two `CLAUDE.md` lines replaced in place, `!git diff --stat`. |
| 6 | 2:35–2:55 | Extension, end | "No console.log in the state code, enforce it": the proposal names the check file and shows its test. End card: the install line and the repo URL. |

If the cut runs long, scene 6 loses the extension first, then scene 2 loses its second question.

## Where things go

- `docs/demo/` in this repo: the tapes, `stage.sh` (builds the demo copy and resets it to the state a scene
  needs), the caption list and the edit script. Plain text, so anyone can see how the video was made.
- The takes and the final mp4 stay outside git, in `~/Projects/nsit/demo-out/`.
- After Franko uploads the video and gives the link, it replaces "coming with the hand-in" in `README.md`.

## Left to the builder

Exact prompt wording, wait patterns and timeouts, font size, cut points, caption text, the speed of sped-up
stretches. A take where Claude answers off-script is retaken, not edited.

## Known rough edges

- Claude's wording differs between takes; scene lengths move by a few seconds.
- The start banner shows "login expires in 3 days"; `/login` before recording removes it.
- `vhs` downloaded its own browser to `~/.cache/rod` (285 MB). It can be deleted after the hand-in.

## As built (2026-12-08)

The video is 2:50. Where it differs from the text above:

- **Scene lengths:** title card 4 s, then 25, 16, 36, 28, 38 and 19 s, end card 5 s.
- **Captions are in a bar at the bottom**, not the top: the top line of the terminal is usually the prompt just typed.
- **A 4 s title card** carries the two disclosures (a copy of habitat with its own agent hooks off; waiting shortened, nothing Claude wrote edited). Scene 1's caption has no room for them.
- **MCP servers and the permission mode** are set in the copy's `.claude/settings.local.json`, so the launch line is the plain `./try-plugin ~/Projects/habitat-demo`. In auto mode Claude Code did not ask before writing under `.claude/`, so no permission prompt appears.
- **Scene 5** moves `main` to the rework branch with a shell line before the launch, so the session-start note lists the ended rule from the first second.
- **Scene 6** shows a temporary rule with an nsit check file. Two earlier takes said "enforce it": Claude wrote an ESLint entry and committed it before proposing any rule, so those takes were dropped and the prompt was reworded as a rule to remember.
- **The tapes wait on fixed sleeps** after the first prompt. They were right for these takes; a retake needs its frames read again.
- **"Login expires in 3 days"** is on screen at the start of every scene.
