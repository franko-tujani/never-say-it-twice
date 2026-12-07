# Build plan written

**Their words:**

approved, write the plan

**What I did:**

- Marked the design doc as approved.
- Wrote the build plan, 19 tasks in all:
  - Task 0: repo setup.
  - Tasks 1–12: the core.
  - Tasks 13–15: the real-Claude smoke test, README and demo.
  - Tasks 16–18: the three extensions.
- Each task names its files, the function signatures it adds, its tests with exact values, and its commit.
- The plan lists five risky inputs to watch, each pinned by a test in the task that owns it: no git, compound commands, symlinked paths, hand-written rule files, and secrets in failed commands.
- Builder's calls I made in the plan:
  - The package is named `nsitlib`, so it doesn't clash with `nsit.py`.
  - The rule parser also reads YAML block lists, which hand-written rules use.
  - The block message names the rule's real file, in either folder.

**Files changed:**
- docs/superpowers/specs/2026-12-04-never-say-it-twice-design.md (status line)
- docs/superpowers/plans/2026-12-04-nsit-plugin.md (new)

Neither is committed yet.

**Where it stands:** waiting for them to review the plan and pick how to run it.
