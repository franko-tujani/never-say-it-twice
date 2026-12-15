# nsit

A Claude Code plugin, in `plugins/nsit/`. `README.md` says what it does; `CONTRIBUTING.md` says how to change it.

- Run the tests with `cd plugins/nsit && python3 -m unittest discover -s tests`, and `./check` before a pull request.
- A test runs the real `nsit.py` (hook JSON on stdin, or a CLI call) against a throwaway git project; `tests/support.py` has the helpers. A unit test only for what that can't reach.
- Python 3.9 standard library only. No network, no model calls.
- Every hook fails open: an error is logged, nothing is printed, exit 0.
- Session files hold no text of a prompt, a proposal or a command.
- Don't try the plugin in this repo. Use `./try-plugin <folder>` on a throwaway project outside the home folder.
