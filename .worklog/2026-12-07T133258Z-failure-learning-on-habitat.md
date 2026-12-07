**Their words:**

/superpowers:systematic-debugging read the project and its intention and test it with the habitat project

**What I did:**

- I read the README, the design and the recent work log, then tested every job nsit claims on a throwaway clone of habitat with its remote removed. I fed the real hook script habitat-shaped hook JSON, and ran real `claude -p` sessions the way `./try-plugin` does. `bun` isn't on this machine, so I put a stand-in on `PATH`: `bun run test` failed like a red Vitest run and other scripts passed.
- These worked: session start (no false housekeeping on habitat), `/nsit:rules` (16 rules), the secret guard (`.envrc` is not read as a `.env` file, a real token is denied), command reminders on a `cd … && ENV=x bun run build:signed`, blocks on Edit and on `sed -i` from `src-tauri/`, ended rules by date and by path, `merged:` against the real habitat (read-only), and Unused after 21 sessions.
- I found one bug, in failure learning. The fingerprint kept two words, so every `bun run <script>` was one command. A passing `bun run check` cleared a red `bun run test`, and the cross-session note never came on a bun project. A success also counted as a fix when it shared only a program: `git push` then `git status`, `cargo test` then `cargo check`. A live run showed Claude getting that false `git push` nudge.
- I found a second problem while writing the failing tests. The failure test class had a helper named `fail` that overrode `unittest`'s own, so failed assertions in that class passed silently.
- I fixed both myself, test first, on `fix/failure-fingerprint`. The fingerprint keeps a third word after a runner word, a fix must do the same task, and the helper is now `fail_cmd`. A reviewer agent found nothing important. It did find that a flag, URL or runner word could act as the task word, so I closed that too, with a test. The 146 tests pass, `./check` shows no FAIL, and a second live run got "keeps failing" on the second red `bun run test` and stayed quiet on `git push` then `git status`.
- Following Franko's standing instruction for this repo, I pushed, opened the PR and merged it. I deleted the clone; the real habitat was never written to.

**Files changed:** `solution/scripts/nsitlib/state.py`, `solution/scripts/nsitlib/events.py`, `solution/tests/test_hooks_failures.py`, `solution/tests/test_ext_repeat_failures.py`, `solution/tests/test_state.py`, `README.md`, this entry.

**Where it stands:** done once the PR merges. Known limit left as is: nested CLIs share a task word (`gh pr create` vs `gh pr view` is `pr`), as they shared a first word before.
