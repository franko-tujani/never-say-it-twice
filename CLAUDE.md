# never-say-it-twice

Claude Code plugins, one folder each under `plugins/`. Each plugin's `README.md` says what it does; `CONTRIBUTING.md` says how to change one.

Every plugin:

- Run a plugin's tests with `cd plugins/<name> && python3 -m unittest discover -s tests`, and `claude plugin validate plugins/<name>` by hand before a pull request.
- Python 3.9 standard library only. No network, no model calls. One exception: the vendored `plugins/terse-voice/scripts/vendor/parable.py`, unmodified and never edited.
- A test runs the plugin's real script against a throwaway folder; `tests/support.py` has the helpers. A unit test only for what that can't reach. Failing test first.
- Don't try a plugin in this repo. Use the `claude --plugin-dir` command in `CONTRIBUTING.md`, from a throwaway project outside the home folder.

nsit alone, in `plugins/nsit/`:

- A test runs the real `nsit.py` (hook JSON on stdin, or a CLI call) against a throwaway git project.
- Every hook fails open: an error is logged, nothing is printed, exit 0.
- Session files hold no text of a prompt, a proposal or a command.
- The yes gate: `keep` and `drop` run without a permission prompt only after a proposal and a typed yes. Any doubt means no approval.
- No rule is written without a yes.

terse-voice alone, in `plugins/terse-voice/`:

- Its own failure is one line on stderr and exit 1, never a refusal.
- Text it cannot read exactly is refused.
- Nothing it writes holds text of a post.
- `scripts/vendor/parable.py` is never edited.
