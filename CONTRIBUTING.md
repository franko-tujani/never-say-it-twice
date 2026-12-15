# Contributing

Issues and pull requests are welcome. This page says what you need, how to check a change, and what a change has to hold to.

## What you need

- Python 3.9 or newer and git. The plugin and its tests use the standard library only.
- Claude Code, to try a change in a real session.

## Check a change

```bash
cd plugins/nsit && python3 -m unittest discover -s tests   # the tests
./check                                                    # tests, plugin validation, secret scan
```

CI runs `./check` on every pull request, on Linux and macOS, with Python 3.9 and 3.13.

To try the plugin in a real session, with none of your own setup loaded:

```bash
./try-plugin /path/to/a/throwaway/project
```

Use a project outside your home folder, or your own `~/.claude/CLAUDE.md` loads too.

## What a change holds to

- **Standard library only.** No network calls, no model calls.
- **Hooks fail open.** An error is logged, nothing is printed, exit 0. An error never approves a command and never blocks one.
- **No text in session files.** No word of a prompt, a proposal or a command. Rule names, booleans and counts are fine.
- **Any doubt means no approval.** The hook that lets `keep` and `drop` run without a prompt is a security boundary. When it can't be sure, the command goes to Claude Code's own permission prompt.
- **No rule without a yes.** Nothing is written to a project's rules or `CLAUDE.md` unless the person agreed.

## Tests

- Write the failing test first.
- A test runs the real `nsit.py`, with hook JSON on stdin or as a CLI call, against a throwaway git project. `tests/support.py` has `make_project`, `run_hook` and `run_cli`.
- Write a unit test only for what that can't reach: parser edge cases, such as the shell-word split in `test_approve.py`.
- No test for the wording of the skill or the README.

## Pull requests

- Branch from `main` and open a pull request against it.
- Commit subjects read `feat: ...`, `fix: ...` or `docs: ...`, in lower case, 72 characters at most.
- When behaviour changes, update `README.md` (the hooks table is easy to miss) and add a line to `CHANGELOG.md`.
- The skill, `plugins/nsit/skills/remember/SKILL.md`, has to match the code. A proposal shape or a flag that changes in one changes in the other.

## Security

The hook decides which commands run with no prompt. If you find a way past it, or any other security problem, report it in private: the repository's Security tab has a "Report a vulnerability" button. Please don't open a public issue for it.

## Where things are

`README.md` has the layout under "In this repo". `docs/design/` holds the design records.
