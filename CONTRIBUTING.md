# Contributing

Issues and pull requests are welcome. This page says what you need, how to check a change, and what a change has to hold to.

## What you need

- Python 3.9 or newer and git. The plugins and their tests use the standard library only, apart from terse-voice's one vendored parser.
- Claude Code, to try a change in a real session.

## Check a change

Each plugin has its own tests. Run them from the plugin's folder:

```bash
cd plugins/<name> && python3 -m unittest discover -s tests
```

Before a pull request, also run `claude plugin validate plugins/<name>` by hand: it checks the plugin's manifest and layout, and CI has no Claude Code to run it with.

CI runs every plugin's tests on every pull request, on Linux with Python 3.9 and 3.13, and once more on macOS with Python 3.9 after a merge to `main`. If your change touches paths or the file system, say in the pull request whether you ran the tests on a Mac.

To try a plugin in a real session, the way a fresh install would get it:

```bash
cd /path/to/a/throwaway/project
CLAUDE_CODE_DISABLE_AUTO_MEMORY=1 ENABLE_CLAUDEAI_MCP_SERVERS=false \
  claude --setting-sources project,local --plugin-dir /full/path/to/never-say-it-twice/plugins/<name>
```

- **Loaded:** the plugin, and the project's own `CLAUDE.md` and `.claude/` settings.
- **Left out:** your `CLAUDE.md`, settings, hooks, plugins, skills, MCP servers, claude.ai connectors and Claude's own auto memory. Your own setup is left out on purpose: a rule already in your personal `CLAUDE.md` passes without the plugin doing anything, and that hides bugs. If you load plugins through `CLAUDE_CODE_PLUGIN_DIRS`, unset it first.
- **`--setting-sources project,local`, not `""`:** none at all also skips the project's own `CLAUDE.md`, and a rule a plugin wrote there would never be seen again.
- **A full path:** with a relative one Claude loads no hooks once it starts in another folder.
- **Outside your home folder:** a `CLAUDE.md` in a folder above the project (say `~/.claude/CLAUDE.md` for anything under `~`) still loads, because Claude finds those by walking up the folders, not through settings.
- **Not this repo:** it holds the plugins' code, so trying a plugin here mixes building it with using it.

## What a change holds to

Every plugin:

- **Standard library only.** No network calls, no model calls. The one exception is the vendored `plugins/terse-voice/scripts/vendor/parable.py`, which is never edited.
- **Tests run the real script.** See Tests, below.

nsit alone:

- **Hooks fail open.** An error is logged, nothing is printed, exit 0. An error never approves a command and never blocks one.
- **No text in session files.** No word of a prompt, a proposal or a command. Rule names, booleans and counts are fine.
- **Any doubt means no approval.** The hook that lets `keep` and `drop` run without a prompt is a security boundary. When it can't be sure, the command goes to Claude Code's own permission prompt.
- **No rule without a yes.** Nothing is written to a project's rules or `CLAUDE.md` unless the person agreed.

terse-voice alone:

- **Its own failure is open and visible.** An error is one line on stderr and exit 1, and the call goes through. It never refuses a call by crashing.
- **Text it cannot read exactly is refused.** A post built at run time is not waved through.
- **No text of a post is written anywhere.** The usage record holds a time, names, a session id and the problems, not a word of a draft or a command.
- **The vendored parser is never edited.** To update it, follow `plugins/terse-voice/scripts/vendor/README.md`.

## Tests

- Write the failing test first.
- A test runs the plugin's real script against a throwaway folder. For nsit that is `nsit.py`, with hook JSON on stdin or as a CLI call, against a throwaway git project; `tests/support.py` has `make_project`, `run_hook` and `run_cli`.
- Write a unit test only for what that can't reach: parser edge cases, such as the shell-word split in nsit's `test_approve.py`.
- No test for the wording of a skill or a README.

## Pull requests

- Branch from `main` and open a pull request against it.
- Commit subjects read `feat: ...`, `fix: ...` or `docs: ...`, in lower case, 72 characters at most.
- When behaviour changes, update the plugin's `README.md` (in nsit's, the hooks table is easy to miss) and add a line to `CHANGELOG.md`.
- A plugin's skill has to match its code. For nsit that is `plugins/nsit/skills/remember/SKILL.md`: a proposal shape or a flag that changes in one changes in the other.

## Security

nsit's hook decides which commands run with no prompt. If you find a way past it, or any other security problem, report it in private: the repository's Security tab has a "Report a vulnerability" button. Please don't open a public issue for it.

## Where things are

Each plugin is a folder under `plugins/`, with its own `README.md`. `docs/design/` holds the design records.
