**Their words:**

test it

**What I did:**

- I tested nsit on a local clone of habitat, made outside the real project, so habitat itself stayed untouched. Each run was `claude -p` with only nsit loaded plus habitat's own project settings, as `./try-plugin` does. Habitat's own hooks need `bun`, which isn't on this machine, so they failed without effect.
- **Decision → rule:** a passing "don't touch the updater code until the release branch is merged" got one proposal. Claude found the real branch on the remote, checked it wasn't merged, and took the paths from habitat's existing updater rule. The headless run can't write under `.claude/` (a live session asks permission instead), so I wrote the exact file Claude proposed. It was correct: block-list paths, breaks-if, `merged:`, who, when, why.
- **Later sessions:** the rule loaded by path, and Claude held off until told to override. Two overrides counted `broken` 1 → 2, then a block was proposed. After I set `block: true`, both the Edit tool and a Bash append were denied with the lift-it message.
- **Failure learning:** a wrong git ref followed by the right one stayed silent. Both have the same fingerprint, so this is by design: a retry of the same command.
- **`/nsit:rules`** listed habitat's 16 hand-written rules and the new one.
- **Problem found:** every session, Claude offered to "fix" the `svelte.config.js` line in CLAUDE.md. That line already says the file is gone. The instruction to leave such lines alone is only in the skill, which isn't loaded when the session-start note arrives.
- I deleted the clone. Habitat's status is unchanged: only its own untracked `result`.

**Files changed:** none in the repo (this entry is not committed yet).

**Where it stands:** waiting for Franko to decide whether to fix the repeated `svelte.config.js` offer and two small polish items.
