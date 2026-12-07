**Their words:**

commit/CI is soon enough, keep the repeated-approval check, or streamline it if possble somehow

**What I did:**

- I created branch `design/project-checks` and wrote the design: rules code can check get their check in the project's own tooling (team rules) or a Python check file in nsit (agent-only rules), the trim (gone-word parser after a live test, the old "back a block with a check" step), the repeated-approval check kept but counting identical short prompts by hash instead of word lists, and the stale-command gap with bun.
- A reviewer agent read it as the builder would and asked six questions. None needed Franko: I settled them in the document and marked each as my call (the proposal shows the check's code, no hash binding, an unusable check neither counts nor blocks, comment markers, which fences count as commands, the gone-word test bar, a clean break from the old `Backed by:` line).
- I committed the design and the work-log entries on the branch, not pushed.

**Files changed:** `docs/superpowers/specs/2026-12-07-project-checks-and-trim-design.md`, `.worklog/` (this entry and four earlier ones from this chat).

**Where it stands:** waiting for Franko to read and approve the design. Then the build plan.
