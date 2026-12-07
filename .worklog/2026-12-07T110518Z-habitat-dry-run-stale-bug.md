**Their words:**

hook this up to the habitat project, maybe we can test it there

this is technically a bug to fix. whats the best way to fix it?

**What I did:**

- I found the habitat project on this machine and did a read-only dry run there. I ran nsit's SessionStart hook and `list` verb with throwaway plugin data. It took about 0.1 s and left habitat's git status unchanged.
- `list` showed habitat's 16 hand-written rule files correctly. Housekeeping flagged 10 CLAUDE.md and rule lines as stale, and I checked each one by hand: all 10 are false. They are an extension pattern, a placeholder file name, a file the line says doesn't exist, runtime files, a git-ignored keystore, and one duplicate item.
- I timed git history for deleted and renamed files on habitat: 30 ms for 833 commits.
- I asked whether to fix it first. They answered that it's a bug and asked for the best fix. I recommended flagging a backticked path only when git history shows it was deleted or renamed, saying where it moved, staying silent outside git, and removing duplicate items. I gave the reasons and the trade-off, and asked whether to go ahead.

**Files changed:** none (habitat untouched; this entry is not committed yet).

**Where it stands:** waiting for their go on the history-based stale check. After that it goes on a branch, then review, then a PR. Then they try nsit on habitat with `./try-plugin /Users/franko/Projects/habitat`.
