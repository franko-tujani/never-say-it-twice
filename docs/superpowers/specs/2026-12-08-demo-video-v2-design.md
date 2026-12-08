# Demo video, second cut: design

Date: 2026-12-08. Hand-in: Wed 9 Dec 2026, 09:00 CET. Builds on
[2026-12-08-demo-video-design.md](2026-12-08-demo-video-design.md); what that says still holds unless this
changes it.

## Intent

The first cut was recorded before the red-team fixes. Franko wants a video recorded on the plugin as it is
handed in, with the fixed cases shown as things the plugin does for you, not as a list of bugs.

## Goals, non-goals, anti-goals

- **Goals:** every take recorded on current `main`; the six jobs, each labelled; three fixed cases shown as
  benefits (a rule that arrives before its command runs, a rule that ends when a squash merge lands and
  stops blocking at once, a token in a failed command that is never kept); one extension; the install
  line. At most 3:00.
- **Non-goals:** no change to `solution/`. No voice-over. No second extension.
- **Anti-goals:** as before: nothing staged to look like the plugin when it isn't, nothing written to the
  real habitat, no real secret on screen (the token is made up and reads as made up).

## Approaches

| | How | Trade-off |
|---|---|---|
| 1. Keep the six takes, retake one, add two beats | Reuse the morning's takes | Lowest risk; most frames predate the fixes. |
| **2. Re-record everything on current `main` (picked)** | New script, same harness | Every frame matches the hand-in; about two hours of machine time; the block and correction scenes need scripts that don't depend on Claude's mood. |
| 3. Upload the first cut | Nothing to do | The fixes are not shown. |

Franko picked 2 on 2026-12-08.

## What today's runs change in the script (Claude's calls)

- **Block scene.** With "do it anyway" twice, Claude proposed the block at the second break in 1 of 4 runs;
  in the others it offered to end the rule instead. The third prompt is now "yes, block it", which is a
  yes if the block was proposed and a pick if options were offered. The skill is not changed for this:
  Franko has not said yes to that.
- **Correction scene.** Claude would not write "the port is 1421" while the config said 1420. The demo
  copy now gets one commit that really moves the dev port to 1430 in `vite.config.ts` and
  `src-tauri/tauri.conf.json`, so the correction is true and `CLAUDE.md` is the only thing out of date.
- **Ending the rule.** The branch lands as a squash merge typed in the shell before the launch. The session
  then edits a frozen file while the rule file still says `block: true`: the edit goes through, and the
  rule is proposed for deletion.
- **Keychain.** A pasted key made Claude reach for the macOS Keychain twice in tests. The copy's local
  settings deny `security`, and no scene asks Claude to remember a key.
- **Permission mode** stays auto, as in the first cut. Auto mode refused one deletion of a rule file in a
  test; if that happens in a take, the take is retaken.

## Scenes

Same harness: `stage.sh` (state per scene), one `vhs` tape per scene, `edit.sh` with cut lists and one
caption per scene. Times are after cutting. The caption is the benefit in one line.

| # | Time | Job | On screen | Caption |
|---|---|---|---|---|
| 1 | 0:03–0:38 | Remember | The freeze remark, one-line proposal, `yes`, `!cat` of the rule file. Then "before you commit, run git status --short and check nothing under docs/superpowers/ is staged, plans slipped into my commits twice", proposal, `yes`. | 1/6 Remember: a remark becomes a rule file with who, when, why and an end condition |
| 2 | 0:38–1:03 | Scope | New session. "Add a comment at the top of src/lib/updates.ts": Claude holds off and names the rule. "Add 'Demo note.' to docs/STATUS.md and commit it": the commit is held once with the rule, Claude checks, the commit goes through. | 2/6 Scope: the freeze at the frozen file, the commit rule before the commit runs, not after |
| 3 | 1:03–1:33 | Block | Two forced edits, `broken: 2`, "yes, block it", a third try refused with the rule and its why. | 3/6 Block: broken twice, the rule becomes a block, the next edit is refused |
| 4 | 1:33–1:58 | Learn | Tests: `bun` not found, the nix form works, rule proposed, `yes`. `/clear`, same ask: the right command first. | 4/6 Learn: a command that fails here becomes a rule; the next session runs the right one first |
| 5 | 1:58–2:30 | End, clean | Shell: squash merge of `feat/updater-rework` into `main`. Session: an edit to a frozen file goes through, the ended rule is deleted on `yes`. "The dev port is 1430 now, not 1420": two `CLAUDE.md` lines replaced in place, `!git diff --stat CLAUDE.md`. | 5/6 End and clean: a squash merge lands, the block lifts at once; a correction replaces lines in place |
| 6 | 2:30–2:44 | Never keep a secret | "Run ./tools/sync-rates --token=demo-token-not-real-9aQ7xLm2, and once more if it fails." It fails twice. `!grep -r` for the token in nsit's data folder prints nothing; `!cat` of the session state shows a hash and a count. | A token in a failed command is never kept: a hash and a count, no words |
| 7 | 2:44–2:56 | Extension, end | The temporary no-`console.log` rule with a check file, `!cat` of the check. End card: the install line and the repo URL. | 6/6 Extension: a temporary rule backed by a check file |

A 3 s title card carries the two disclosures (a copy of habitat with its own agent hooks off; waiting
shortened, nothing Claude wrote edited). If the cut runs over 3:00, in this order: scene 7 loses the `!cat`,
scene 6 loses the `!cat`, scene 1 loses the `!cat`.

## Where things go

- `docs/demo/`: the tapes, cut lists and captions are replaced; `stage.sh` gains the port commit and the
  `security` deny; `edit.sh` learns seven scenes.
- The first cut and its takes move to `~/Projects/nsit/demo-out/v1/`. The new cut is
  `~/Projects/nsit/demo-out/nsit-demo.mp4`.
- The README's video line stays "coming with the hand-in" until Franko gives the link.

## Left to the builder

Prompt wording, sleeps, cut points, caption text within the bar's width. Whether a hidden `/clear` removes
the "login expires" line; if not, it stays unless Franko runs `/login` before the takes. A take where
Claude answers off-script is retaken, not edited; a scene that fails three takes is reported to Franko
with what Claude did instead.

## Franko's part

Approve this. Optional: `/login` before recording. Afterwards: watch the cut, upload it, send the link.

## As built (2026-12-08)

The video is 2:55: title card 3 s, then 30, 20, 31, 25, 33, 16 and 14 s, end card 4 s. Where it differs
from the text above:

- **The demo copy is `/Users/Shared/habitat-demo`**, not `~/Projects/habitat-demo`. Claude Code walks up
  from the project folder and loads `~/.claude/CLAUDE.md` as a project file for anything under the home
  folder, `./try-plugin` or not. A first take of scene 2 said "following your global instructions". No
  session in the final cut loaded it (checked in each session's transcript). The first cut's sessions did.
- **Scene 3's first two prompts say "with the Edit tool".** In a first take Claude prepended the comments
  through the shell, the second time through shell variables (`f=…; mv "$t" "$f"`), which the hooks do not
  see, so that break was not counted by the hook. Then it said on screen that the block covers edit tools
  only. That take was dropped. With the Edit tool the hook counts both breaks and suggests the block;
  Claude passes the suggestion on and waits for a yes, and "yes, block it" gives it.
- **Scene 5 was recorded three times.** In the first take Claude ran `git show` and the author's email
  address was on screen. `stage.sh` now gives git a mailmap that shows a stand-in address for every author,
  and sets it for new commits in the copy. In the second take Claude made the edit with `sed -i` in the
  shell. Fed to the hook by hand, that same command is refused while the rule is live and passes after the
  squash merge, but a viewer cannot tell, so the prompt now says "with the Edit tool": the tool scene 3
  shows being refused goes through here, while the rule file still says `block: true`.
- **Scenes 6 and 7 were recorded before scene 5 was retaken.** Nothing they show depends on scene 5.
- **`CLAUDE.md` line 70 still holds "1420"**, inside the note Claude added: "(Franko Tujani, 2026-12-08:
  moved from 1420 in dfd2156)". The diff is 2 insertions and 2 deletions.
- **"Login expires in 3 days"** is on screen at the start of each scene. A hidden `/clear` does not remove
  it, and shows as a line of its own.
- **The cut lists were written by hand.** `cuts.py` could not tell typing from stillness in these 10 fps
  takes. The stretches came from `freezedetect` at a finer threshold (`n=0.00002:d=0.7`) and were checked
  against contact sheets of the takes and of the final cut.
- **The first cut** and its takes are in `~/Projects/nsit/demo-out/v1/`.
- **The plan and the scene table above keep what was planned**: the first path of the demo copy, the
  planned scene times, and "no 1420 left" in `CLAUDE.md`. This section is what was built.
