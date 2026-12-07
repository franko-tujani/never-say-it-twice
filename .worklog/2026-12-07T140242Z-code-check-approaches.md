**Their words:**

for work, like habitat's rules.ts. Usually agents can forget things and thats ok, because code can always stop them with a hard check

**What I did:**

- I laid out three ways to build code checks for rules: a Python check file per rule run by nsit's hooks (my pick, replacing the "back a block with a project check" extension), a regex header field with a code escape hatch, and writing checks into the project's own tooling the way habitat does. I gave the trade-offs and asked which way to go.

**Files changed:** none in the repo (this entry only).

**Where it stands:** waiting for Franko to pick an approach. Then the design doc, which also covers the trim.
