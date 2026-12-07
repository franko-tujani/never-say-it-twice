**Their words:**

we trim. I want to know how much the extension ideas i had from wf can work here, so that a claude session can write short extension hooks for rules that are able to be programatically stopped

**What I did:**

- I looked for the extension ideas: wf's README and source layout, the pre-kick-off notes ("code rules" against a rule interface), and habitat's `tools/agent/rules.ts` (content rules with an id, globs, a message and a `test` on added lines, exempted by `guard-ok: <id>`). I didn't find an extension list in wf itself, so I told Franko which idea I took it to be.
- I checked nsit's `breaks-if`: it matches only edit paths and command globs. Edit text is read only by the secret guard. So a "use X, not Y" rule can't be blocked today without freezing whole folders.
- I said it can work, named a cheaper path (a regex on added lines covers 4 of habitat's 5 content rules without running written code), and asked why they want it, since that decides between the two.

**Files changed:** none in the repo (this entry only).

**Where it stands:** waiting for Franko's answer on why, before laying out approaches. The trim is agreed but not started.
