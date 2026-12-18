# terse-voice

A Claude Code plugin that keeps what Claude posts under your name short and plain: commit messages, pull request and merge request descriptions, comments, ticket descriptions. It has three parts:

- a skill that says how such a text is written;
- a check that lists what is wrong with a draft: too long, stock AI phrasing, headings, tables, an order to a colleague;
- a hook that runs the check on the text of a `git`, `gh`, `glab` or `acli` posting command before it runs, and refuses the command when the check finds something.

The scripts are Python 3 standard library plus one vendored parser (see below). They make no network calls and no model calls. The one program they run besides Python is `git`, to read a repository's origin from its local config.

## Install

Inside Claude Code:

```
/plugin marketplace add franko-tujani/never-say-it-twice
/plugin install terse-voice@never-say-it-twice
```

It needs `python3` 3.9 or newer and no setup. If `python3` is missing, the hook does nothing and says nothing.

## Using it

Ask Claude to write a commit, a pull request or a comment as you would. The skill tells it the shape and the limit for each kind, to check its draft, and to show you the draft and wait for your go before it posts. When Claude then runs a posting command, the hook checks the text. A text that passes goes through. A text with problems is refused with the list, and Claude rewrites it.

Claude Code's default commit trailer, `Co-Authored-By: Claude …`, is refused as stock AI phrasing, like any `Co-authored-by` line and a plain "Generated with Claude Code" line. With Claude Code's attribution on, each such commit is refused once and rewritten without it. The link form Claude Code puts in a pull request, `Generated with [Claude Code](…)`, is not refused.

## What it checks

Each post has a kind, and each kind has a limit. A word count leaves out code, links and `@mentions`.

| Kind | Limit |
|---|---|
| comment | 90 words |
| description (ticket) | 120 words |
| pr | 120 words |
| commit | 50 words in the body, 72 characters in the subject |

Every kind is checked for em and en dashes used as punctuation, and for stock AI phrasing ("worth noting", "comprehensive", "robust", "leverage", "in order to", "co-authored-by" and the like). Comments and descriptions are also checked for:

- order words ("chase", "make sure", "need you to", "asap");
- headings, tables and bold section labels;
- more than 5 bullets.

A pull request body is checked for report-style sections (testing, summary, overview), tables, markdown headings and more than 2 Notes bullets. Its ticket link, `Spec:` line, code and `Suggested .rules additions` are not counted. Jira HTML and Atlassian Document Format text is read as plain text first.

With a rule in `terse-voice.json` (below) a commit subject must also read `type(scope): what` or `KEY-1: what`, and a pull request body that uses the template's headings is checked section by section: 250 words at most in each steps section. A merge, revert, `fixup!`, `squash!` or `amend!` subject is not held to the shape.

## Posting commands

The hook reads these. The first row whose words match the start of the command wins; the program is matched by its base name, without letter case.

| Command | Kind | Text flags | File flags | Stdin |
|---|---|---|---|---|
| `git commit` (git's global options skipped) | commit | `-m` `--message` | `-F` `--file` | |
| `gh pr create`, `gh pr edit` | pr | `--body` `-b` | `--body-file` `-F` | |
| `gh pr comment`, `gh issue comment` | comment | `--body` `-b` | `--body-file` `-F` | |
| `glab mr create`, `glab mr update` | pr | `--description` `-d` | `--description-file` | |
| `glab mr note list`, `resolve`, `reopen`, `delete` | posts nothing | | | |
| `glab mr note draft create`, `update` | comment | `-m` `--message` | | yes |
| `glab mr note draft` (any other) | posts nothing | | | |
| `glab mr note update`, `create`, `glab mr note` | comment | `-m` `--message` | | yes |
| `glab issue create`, `glab issue update` | description | `--description` `-d` | `--description-file` | |
| `glab issue note create`, `glab issue note` | comment | `-m` `--message` | | yes |
| `acli jira workitem comment create` | comment | `--body` | `--body-file` | |
| `acli jira workitem comment update` | comment | `--body` | `--body-file` `--body-adf` | |
| `acli jira workitem create` | description | `--description` | `--description-file` `--from-json` | |
| `acli jira workitem edit` | description | `--description` | `--description-file` | |

- A flag takes its value as `--name value`, `--name=value`, `-n value`, `-nvalue`, or at the end of a short cluster (`-am`). Several `-m` on a commit are one text, joined by blank lines. `--from-json` gives the JSON's `description`.
- A "yes" in the Stdin column reads stdin when no flag gave a text. With no stdin source, or with `--help`, the command posts nothing.
- A command with no text at all (`git commit --amend --no-edit`) posts nothing.
- A relative message file is read from the directory the command runs in, which the hook works out from the session's directory, `cd` and `git -C`.
- It reads through `bash`, `sh`, `zsh`, `dash` and `ksh` with `-c '...'`, `eval '...'` (when the script is plain text), `env`, `sudo`, `timeout`, `nice`, `nohup`, `command`, `builtin`, `exec`, `time` and `xargs`, through pipes, `&&` lists, subshells, `if`, `while`, `until`, `for`, `select`, `case` and function bodies, and through `$(cat <<'EOF' ... EOF)` as the whole text of a flag.

## Text it cannot read is refused

The hook refuses a posting command whose text it cannot know exactly, rather than let it through unseen:

- a text flag whose value is built at run time (`-m "$(cat notes.txt)"`, `-m "$msg"` where `msg` is not plain text set at the top of the command);
- a file named at run time;
- a relative file when the directory cannot be worked out: after a `cd` to a path built at run time, or inside a loop, branch or function that changes directory. The fix is an absolute path;
- a file that cannot be read;
- a file the same command writes with a redirect (`cat > body.md <<'EOF'`, then `--body-file body.md` or `< body.md`). The hook reads files before the command runs, so it would read the old text. Write the file in an earlier call;
- stdin from a pipe, or from a heredoc with substitutions;
- a flag with no value.

The message says what to do: put the text in a file or a quoted heredoc. The skip file does not help here.

## The config file

No file is needed. Without one, every post is checked with no subject shape and no template.

One optional file, `terse-voice.json` in the Claude folder (`$CLAUDE_CONFIG_DIR` when set, else `~/.claude`):

```json
{"rules": [{
  "match": [{"host": "gitlab.example.com", "pathPrefix": "team/"}],
  "commitSubject": "type-scope",
  "prTemplate": {"prose": ["Description", "Changes"], "steps": ["Test guide"]}
}]}
```

- `match`: a rule fits a repository when the host of its origin URL equals `host` (any letter case) and the path starts with `pathPrefix`. A `.wiki` repository fits no rule.
- `commitSubject` is `type-scope`, `key-prefix` or absent. `prTemplate` is absent or has `prose` and `steps`, lists of heading names.
- The first rule that fits wins. If none fits, the defaults apply.
- A rule is looked up only for a commit or a pull request, and only when the file has rules. It is read only when a command holds such a post. A `gh` or `glab` call with an exact `-R` or `--repo` is matched by that value (the host when it has one, the path always). Otherwise the origin comes from `git -C <directory> remote get-url origin`, given 2 seconds. An unknown directory, no repository, no origin or no answer in time: the defaults.

A file that is not JSON, or a rule of the wrong shape, is not fatal: the post is checked with the defaults. If it passes, you get one line on stderr naming the file and the call goes through. If it is refused, the file's problem is at the end of the refusal.

## The skip file

When a post has problems and you really want that exact text posted as is, you create the skip file yourself, after saying so to Claude:

```
! touch ~/.claude/.terse-skip
```

(Under `$CLAUDE_CONFIG_DIR` when that is set. The refusal gives the full path.) Then Claude retries.

- The file is there and was changed less than 10 minutes ago: it is deleted, the post goes through, and a record is written. So it is used once, by one command, and covers every post in it.
- The file is there and older: it is deleted and the post is refused as if there were none.
- No file: the post is refused.

Only you create it. The hook refuses a Bash command whose text holds the file's name, in any letter case, and an Edit, Write, MultiEdit or NotebookEdit of that path, also through a symlink or a relative path. That is a text test, so it is best effort.

## When it fails

| What | What happens |
|---|---|
| The plugin itself fails: an error in the script, a payload that is not the expected JSON, a command nested or repeated past the reader's limits (5 levels deep, 32 re-reads of function bodies) | One line on stderr starting `terse-voice: `, exit 1. Claude Code lets the call through. The command is not checked. |
| `terse-voice.json` is not valid | The defaults check; see the config file above. |
| No `python3`, or the hook runs past its 10 seconds | The call goes through. A missing `python3` shows nothing. |
| The plugin's folder is gone under an open session | Python cannot open the script. Exit 1, and the call goes through. |
| The parser rejects the command | Allowed, silently: bash rejects it too. |
| The text cannot be read exactly | Refused, with how to fix it. |
| The hook cannot tell there is a post | Allowed; see "What it cannot see". |

Open on its own failure is on purpose: a missed check costs one verbose post, and the skill's "show the draft, wait for a go" still stands in front of it.

What a failure looked like, seen once in a headless `claude -p` run (Claude Code 2.1.336) with a `terse-voice.json` holding only `{` and a clean commit:

- The commit went through. The hook wrote `terse-voice: terse-voice.json: is not valid JSON` on stderr and exited 1.
- Claude was shown nothing about it, and the default stream output held nothing either. With `--include-hook-events` the stream held a `hook_response` event with that line as `stderr`, `exit_code` 1 and `outcome` `error`.
- The transcript kept a `hook_non_blocking_error` attachment: `hookName` `PreToolUse:Bash`, the `toolUseID`, `stderr` (`Failed with non-blocking status code: ` and the line), `exitCode` 1, the hook's `command` unexpanded and `durationMs`. [usage-review](../usage-review/README.md) counts it as an error on the hook's row.

What an interactive session shows was not observed. An exception in the script ends the same way, one line and exit 1, but was not tried in a session.

## What it writes

One file: `usage/terse-voice.jsonl` in the Claude folder, one line when a skip file lets a post through. It holds a time, the hook name `pre-bash`, the check `terse-voice` marked `off`, the session id and the list of problems that were skipped. It holds no word of a post, a draft or a command. A record that cannot be written never stops the post. The file is in the shape [usage-review](../usage-review/README.md) reads, so it counts these as overrides.

The folder is made with mode 0700 and the file with 0600. The hook deletes the skip file when it uses it. Nothing else is written.

## What it cannot see

The hook is best effort. It reads the text of the command, not what happens when it runs.

- A command it cannot read as a post: `eval "$x"`, a script file, a program named by a variable, `git rebase --exec`, `fish -c`, `env -S`. These go through unchecked.
- A file the same command writes with a program (`tee`, `cp`, `sed -i`) or through a redirect to a path built at run time, or relative where the directory cannot be worked out: the hook reads the file as it was before the command.
- Posts with other commands: `gh issue create`, `gh pr review`, `gh release create`, `git tag -m`, `gh api`, `glab api`.
- Posts through a connector (MCP tools). Emails and chat messages: the skill covers them, no hook can.
- A command that the parser rejects, because bash rejects it too.
- A command only zsh accepts (`ls *(.)`): the parser rejects it, so it is not read, but the Bash tool may run it in zsh.

## The check on its own

The skill runs this to check a draft before posting; you can run it too:

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/terse-voice.py" check --kind comment|description|pr|commit < draft
```

By hand, put the plugin's folder in place of `${CLAUDE_PLUGIN_ROOT}`; in a clone of this repo that is `plugins/terse-voice`.

It prints `ok`, or one `- <problem>` line each and `N problem(s)`. The rule is that of the working directory's repository, for a commit or a pull request. Exit 0 when it passes, 1 on problems, 64 on a wrong call, with the usage line on stderr.

## Hooks

`hooks/hooks.json` has one `PreToolUse` entry with the matcher `Bash|Edit|Write|MultiEdit|NotebookEdit` and a timeout of 10 seconds. It runs `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/terse-voice.py" hook || exit 1` with the payload on stdin, after checking that `python3` exists. The `|| exit 1` is there because Python exits 2 when the script is gone, and exit 2 from a `PreToolUse` hook blocks the call. In order:

1. An edit tool: the skip-file guard, then done.
2. Bash: the skip-file guard.
3. No `git`, `gh`, `glab` or `acli` in the command text: done, without loading the parser.
4. Parse and read the command; for each posting call, find its text, its rule and check it.
5. A text that cannot be read: refuse.
6. Problems: the skip file, else refuse.

A refusal is exit 0 with `permissionDecision` `deny` and a reason starting `terse-voice: `. Allowing prints nothing and exits 0, except after a warning about the config file: then it is that one line on stderr and exit 1, and the call still goes through.

## The vendored parser

To read a shell command the plugin uses [Parable](https://github.com/ldayton/Parable), a bash parser in one Python file, MIT licensed. It is `scripts/vendor/parable.py`, taken unmodified at a pinned commit, with Parable's `LICENSE` beside it. `scripts/vendor/README.md` has the commit, the checksums and how to update. It is the one thing in this repo that is not standard library, and it is imported only when a command names `git`, `gh`, `glab` or `acli`.

## In this repo

```
plugins/terse-voice/         the plugin
  .claude-plugin/plugin.json
  hooks/hooks.json           the one PreToolUse hook
  scripts/terse-voice.py     entry point: puts scripts/ on the path and calls voicelib.cli
  scripts/voicelib/          cli.py (hook and check, exit codes), hook.py (the hook's steps),
                             check.py (the limits and rules), posts.py (the posting table),
                             reader.py (a command to calls), words.py and variables.py (exact text),
                             config.py (terse-voice.json, origin), skip.py (skip file, guard, record)
  scripts/vendor/            parable.py, LICENSE, README.md
  skills/terse-voice/SKILL.md
  tests/                     unittest
```

## Running the tests

```bash
cd plugins/terse-voice && python3 -m unittest discover -s tests
```

Most tests run the real `terse-voice.py` with a payload on stdin, or a `check` call, in a throwaway Claude folder and git repository. [CONTRIBUTING.md](../../CONTRIBUTING.md) says what a change needs.

## Licence

[MIT No Attribution](../../LICENSE), apart from `scripts/vendor/parable.py`, which is MIT (see `scripts/vendor/LICENSE`).
