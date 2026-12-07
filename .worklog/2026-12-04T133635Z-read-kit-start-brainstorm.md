# Read the kit, start brainstorming

**Their words:**

/superpowers:brainstorming Clone https://github.com/proxify-hackathons/never-say-it-twice-starter, this is the hackathon spec etc

**What I did:**

- Cloned the starter repo and read every file in it: the spec in README.md, CLAUDE.md, `check`, `try-plugin`, the marketplace and plugin manifests.
- Read their pre-kick-off idea notes and compared them with the spec's six scored jobs.
- A helper agent read the Claude Code memory and hooks docs for me. It reported that `.claude/rules/*.md` files with a `paths:` list load when Claude reads or edits a matching file, that a `PostToolUseFailure` hook event exists, and that plugins can ship hooks with `CLAUDE_PLUGIN_ROOT` and `CLAUDE_PLUGIN_DATA` set.
- Summarised what the kit changes about the plan and asked where the plugin should keep what it learns.

**Files changed:** none (this entry only; the repo was cloned, nothing in it edited)

**Where it stands:** waiting for them: brainstorming, first question asked about where learned rules live.
