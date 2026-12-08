**Their words:**

A

**What I did:**

- Franko picked option A for the demo video: a scripted terminal render with `vhs`, cut and captioned with `ffmpeg`.
- I ran the two checks I had named as unknowns. `vhs` 0.12.1 from `nix shell` runs here; on first run it downloaded its own browser (285 MB) into the home cache folder. Claude Code's interface renders cleanly in it: in a throwaway copy of habitat, launched with `./try-plugin`, the freeze remark got its one-line proposal in 11 s.
- The check also showed what the recording has to avoid: habitat's own hooks print a red "hook failed" on every tool call because `bun` isn't on a plain shell's PATH; deleting `.mcp.json` in the copy made nsit flag a `CLAUDE.md` line as stale; the recorded shell inherited this session's variables, which put a "transcript saving is off" banner and auto mode on screen; and a first take stopped when a 120 s wait for the proposal ran out while habitat's hooks were failing on each tool call. I don't know what held that turn; with the hooks off the next take needed 11 s.
- I deleted the throwaway copy. The real habitat was not touched.
- I wrote a short design for the video on a new branch, `docs/demo-video`, and committed it with this entry and the previous one. No tapes, stage script or demo copy exist yet.
- I asked Franko to approve the design before anything is built.

**Files changed:** `docs/superpowers/specs/2026-12-08-demo-video-design.md`, `.worklog/` (this entry and the previous one).

**Where it stands:** waiting for Franko's yes on the design. Still his afterwards: reviewing the cut, uploading it and sending the link.
