**Their words:**

test it on habitat

**What I did:**

- I tested the repeated-approval check with real Claude (`claude -p`, nsit only plus habitat's project settings) on a fresh local clone of habitat. I removed the clone's remote so nothing could reach the real repo. Claude suggested a read-only git command twice, and each time I answered "yes, run it". After the second one, Claude offered once to keep it as a rule, and nsit's session file held only `{"run": 2}`.
- On "yes", Claude made one exact proposal. It still kept confirmation for anything that changes the repo, but it scoped the rule to `commands`. That is a flaw in my own brief: a commands-scoped rule only reaches Claude just before the command runs, too late to decide whether to ask. I changed the skill so approval rules are global, spare the person the repeated approval, and ask which way when the person had asked to review first. A second run on a fresh clone proposed a global rule in `.claude/rules/` with no `paths`.
- I made this small skill edit myself (no helper agent) on branch `fix/approval-rule-scope`. Tests pass and `claude plugin validate` passes. Then I committed it with this entry, opened the PR and merged it, following Franko's standing instruction for this repo.
- I deleted both habitat clones; the real habitat was never written to.

**Files changed:** `solution/skills/remember/SKILL.md`, `.worklog/` (this entry and the previous one).

**Where it stands:** done once the PR merges. Still Franko's: the live `./try-plugin ~/Projects/habitat` run and the demo video.
