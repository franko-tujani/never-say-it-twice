**Their words:**

(no new message; this continues "fix all three, same flow")

**What I did:**

- The helper agent tightened the gone-word check (95f743d). Only the token's own clause counts, and "no", "not" and "without" count only directly before the token. It also took the five small list and code items. A re-review agent found all 5 addressed and no new problems.
- I re-checked on habitat (read-only): no housekeeping note. The scratch project still reports its real move. `claude plugin validate` passes and the full suite passes. The helper agent's commits already included the earlier work-log entries.
- I pushed `fix/habitat-findings` and drafted the PR text, which passed `wf voice check`.

**Files changed:** none by me (this entry is not committed yet).

**Where it stands:** waiting for Franko's go on the PR text.
