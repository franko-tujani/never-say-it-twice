# Design ready for their review

**Their words:**

.claude/learned/, and rename to nsit

**What I did:**

- Updated the design: rules scoped to commands or moments go in `.claude/learned/`, which Claude Code never loads; the plugin's hook shows them before a matching command. Rules scoped to files, and global ones, stay in `.claude/rules/`.
- Renamed the plugin to `nsit` in the doc (`/nsit:rules`, install from `franko-tujani/never-say-it-twice`). The manifests themselves are not changed yet.
- Handed the doc over with the list of calls I made myself.

**Files changed:** docs/superpowers/specs/2026-12-04-never-say-it-twice-design.md

**Where it stands:** waiting for them to approve the design doc; the build plan comes after that.
