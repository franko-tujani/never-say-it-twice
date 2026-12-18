# The terse-voice plugin: design

Date: 2026-12-15. Status: written for Franko's read; not yet approved. Calls made by Claude rather than
Franko are marked *Claude's call* and listed at the end.

## Intent and why

Franko's Claude Code workflow moves from his private base repo to public plugins in this repo, one plugin
per job, in Python, so that anyone curious can try a piece in a minute and have an opinion on it. The
[usage-review design](2026-12-15-usage-review-plugin-design.md) has the whole plan. This is its second
piece.

`terse-voice` keeps what Claude posts under a person's name short and plain: commit messages, pull request
and merge request descriptions, comments, ticket descriptions. It has three parts:

- a skill that says how such a text is written;
- a check that lists what is wrong with a draft (too long, AI phrasing, headings, an order to a colleague);
- a hook that runs the check on the text of a posting command before it runs, and refuses it when the check
  finds something.

Today the check and the hook are Go, inside `wf` (`pkgs/wf/internal/voice`, `internal/hook/voice.go`,
`internal/shell`), and the skill is shipped by nix. After this step the plugin does all three on Franko's
Macs, and a stranger gets the same thing from `/plugin install terse-voice@never-say-it-twice`.

## Where this piece sits

1. `usage-review`: done.
2. **`terse-voice`** (this document). The first plugin that reads shell commands.
3. `wf`: the task gate, ticket moves, upkeep, standup, activity, the git hooks. The Go is deleted when it
   lands. It reuses this plugin's command reader by copying it.

## Goals

- `plugins/terse-voice/`, working on a fresh install with no setup and no config file.
- The same verdict as today's Go check on the same text (`voice.Check`), and the same reading of a posting
  command as today's hook on the commands people actually write, apart from the changes this document
  names.
- A stranger's `git commit`, `gh`, `glab` and `acli` posts are checked in every directory.
- Franko's scopes keep their commit subject shape and their merge request template through one file the
  base writes.
- The base stops shipping the skill, the Bash voice check, `wf voice check` and the Atlassian hook, and
  turns the plugin on for every Mac.

## Non-goals

- New posting commands. `gh issue create`, `gh pr review`, `gh release create`, `git tag -m`, `gh api` and
  `glab api` are not read today and are not read here.
- Posts made through a connector (MCP tools). The Atlassian hook is removed, not ported: Franko does not use
  that connector.
- Settings for the word limits, the phrase lists or the kinds. A per-repository config file. Both are what a
  stranger may ask for first; they are added when someone does.
- `wf ticket`. It keeps its own Go copy of the check until `wf` moves (see The base).
- Emails and chat messages: the skill covers them, no hook can.
- Following shell variables the way the Go reader does (see Variables for the small part that is kept).

## Anti-goals

- A word of a post, a draft or a command in anything the plugin writes. The one file it writes is the usage
  log record, which holds a time, names, a session id and the list of problems.
- Bash taken away because the plugin broke: a crash, a parser bug or a bad config file must never refuse a
  tool call.
- A way round the check that Claude falls into by accident: text the hook cannot read exactly is refused,
  not waved through.
- A network call or a model call. (`git remote get-url` reads the local config.)
- A client's name, a real path or a real ticket key in the fixtures, the docs or the skill.

## Constraints

- Python 3.9 standard library, plus one vendored file (below). macOS ships 3.9.6 as `/usr/bin/python3`, and
  that is the `python3` Claude Code's hooks get on Franko's Macs.
- The hook runs before every Bash, Edit, Write, MultiEdit and NotebookEdit call. Python starts in about
  25 ms; that is the floor. Parable adds about 28 ms to import and 1 ms to parse, paid only when a command
  names a posting program.
- A refusal starts with `terse-voice: `, so `usage-review` counts it under that rule. (Not so as built:
  see As built, The real session.)
- Franko's rules for tests (below, Tests). Pull requests only; nothing is pushed to `main` in any repo.

## Approaches

**The bash reader.** Franko picked D.

- A. A bash parser written for this, in Python, and on top of it the part of the Go walker voice needs.
  Nothing foreign in the repo, but a new parser for one of the most irregular grammars there is, checked
  only against the commands we happen to have.
- B. A tokenizer that splits at `;`, `&&`, `|` and newlines, and calls everything else unreadable. Small,
  but 39% of the posting command lines in Franko's transcripts hold something past that, and `wf`'s gate
  would need a second, bigger reader.
- C. Regexes on the command text: what the bash gate did before `wf`, replaced on 2026-11-25 by a real
  parser.
- D. Vendor [Parable](https://github.com/ldayton/Parable) and write only the walker. Parable is one
  file, MIT, with no imports, tested against a patched bash 5.3. Other parsers looked at: `shlex`
  (standard library) knows no heredocs or substitutions; `bashlex` is GPLv3+, last pushed in April 2024, and
  failed 9 of 22 sample commands (quoted heredocs, `case`, `[[ ]]`, arrays, `$(( ))`); `tree-sitter-bash`
  needs a compiled wheel.

What was measured for D, on this Mac's Python 3.9.6, over the 46,773 distinct Bash commands in 60 days of
Franko's transcripts: Parable failed to parse 10, and bash 5.3 (`bash -n`) rejects the same 10. Import
28 ms without bytecode; a parse 0.9 ms on average, 27 ms at worst.

What D costs: Parable states Python 3.12 or later (it ran on 3.9 across that corpus, and CI runs the
plugin's tests on 3.9); it is 11,076 lines written almost entirely by LLMs, which nobody here will read;
one author, version 0.1.0; and the repo's rule becomes "standard library plus one vendored file". Requiring
Python 3.12 instead was considered and dropped: a stranger on a stock Mac would have no working plugin.

**Where the check runs.** Franko picked A.

- A. Everywhere, for everyone. A config rule only adds a commit subject shape and a template to the
  repositories it matches.
- B. A switch that limits the check to repositories a rule matches: today's behaviour, which keeps the
  "is this in scope" lookup and its "can't tell which repository" refusals.

Run over recent history, A would have refused 0 of 13 commits here, 0 of 60 in dotfiles and 9 of 60 in the
base, and none of 31 pull request bodies.

**When something goes wrong.** Franko picked: open when the check cannot run, closed when the text cannot
be read, pass when the reader cannot tell there is a post. Today all of it is closed in scope. See Failing.

**An unused skip file.** Franko picked B: it expires after ten minutes. A, today's, never expires, so a
file touched and then not needed lets a later post through unseen.

**The Atlassian hook** (`internal/hook/premcp.go`). Claude proposed porting it; Franko removed it instead.

## The vendored parser

`plugins/terse-voice/scripts/vendor/parable.py` is `src/parable.py` from `ldayton/Parable` at commit
`5b23c838111f1c9c2cb3ef5f1e8170ebc2ce9abe` (the file last changed in `448db5ee`, 2026-03-15), unmodified;
its SHA-256 is `c5b1b1cc72910db56e2eaf2ccb49f97e48216a7f080e42be200bd390d36e7538`. That is the file the
measurements above were made with; the release artefact `parable.py` of v0.1.0 was not tried. Beside it:
Parable's `LICENSE` from the same commit (MIT, "Copyright (c) 2025 Parable authors", SHA-256
`840e9bfb9542bb171ffadfd9bb059291e0eaf717ae979a2fbd9ab58cbf1b6650`) and a short `README.md` with the
source, the commit, the checksums and how to update (replace the file, run the tests on 3.9, run the
comparison in Tests). Both files are downloaded once from
`https://raw.githubusercontent.com/ldayton/Parable/<commit>/` and checked against these checksums; that
download is the only network use in the build. The plugin's README names the parser and its licence.

It is imported only after the hook has found a posting program's name in the command.

What its tree gives, as tried: `Command` (`words`, `redirects`), `List`, `Operator`, `Pipeline`, the
compound commands, `HereDoc` (`content`, `quoted`, `strip_tabs`), `Redirect` (`op`, `target`), and per
`Word` its raw source text (`value`, quotes still on) and the expansions in it (`parts`:
`ParamExpansion`, `CommandSubstitution` and so on). It does not give a word's text with the quotes
removed; the reader does that.

## Reading a command

The reader turns a command string and the directory it starts in into a list of calls. A call has:

- `argv`: the words as the program gets them, wrappers removed;
- `exact`: per word, whether that text is exactly what the program gets;
- `dir`: the directory it runs in, or unknown;
- `stdin`: nothing, an exact text, a file (its path and whether the path is exact), or not exact.

The Go reader (`pkgs/wf/internal/shell` in the base at commit `3a606ad`: `parse.go`, `words.go`,
`wrappers.go`, `git.go`'s `GitSubcommand`) is the reference for behaviour. This reader is deliberately
smaller: it keeps what voice uses and drops what only the gate uses (`Writes`, `Unreadable`, `Bypass`, the
git flag positions, taint tracking, the maybe-directories). Where it is narrower than Go, this section
says so.

**Words.** A word is exact when it is made only of literal text, single quotes, double quotes, `$'…'`
and backslashes; its text is those with the quoting removed as bash removes it. A leading `~` or `~/` is the
home folder. Anything else in a word makes it not exact, and its text is its source: a parameter or
command substitution, backticks, arithmetic, a process substitution, `$"…"`, an unquoted `*`, `?` or `[`,
an unquoted brace expansion. Three exceptions:

- `"$(cat <<'EOF' … EOF)"`: a double-quoted word that is one command substitution of `cat` or `cat -`
  with one heredoc whose body is exact (below). Its text is the body without its trailing newlines. This is
  the form the skill tells Claude to use. The same substitution with other text around it is not exact.
  *Claude's call*: Go reads it anywhere inside a word; Parable gives no position for a part inside a word.
  A builder who finds it cheap may read the mixed form too.
- `$HOME` and `${HOME}` are the home folder.
- A variable set to plain text (Variables, below).

**Variables.** `$f` or `${f}` has a known value when all of these hold: the command sets `f` exactly once,
by a statement that is only `f=<exact word>`; that statement is at the top of the command (in a sequence
of `;`, newline or `&&`, not inside a loop, a branch, a function, a subshell, a pipeline or a `||` list)
and comes before the use; the use is at the top of the command too, or in a `$(…)` or subshell of a
statement there; and the command nowhere holds `eval`, `source`, `.`, `read`, `mapfile`, `readarray`,
`getopts`, `unset`, `printf -v`, a `for`, `select` or declaration (`export`, `local`, `declare`,
`typeset`, `readonly`) naming `f`. Otherwise the word is not exact. *Claude's call*: in the corpus, 51 of
231 file flag values and 3 of 1,678 text flag values were such a variable; every other variable case was
inherited or set from a substitution, which Go does not read either.

**Heredocs and stdin.** A heredoc's body is exact when its delimiter is quoted, or when it is not and the
body holds no unescaped `$` or backtick (then `\$`, `` \` ``, `\\` and backslash-newline are unescaped).
`<<-` strips leading tabs. A call's stdin is, in this order: its own last heredoc, here-string
(`<<< word`, the word's text plus a newline, exact when the word is) or `< file` redirect; else what a
redirect on an enclosing block, loop or subshell feeds; else, on the right of a pipe, not exact; else
nothing.

**Directory.** It starts as the hook payload's `cwd`. `cd <exact path>` as a statement moves it, resolved
against the current one. It becomes unknown after `cd` with a word that is not exact, `cd -`, `pushd` or
`popd`, and after any loop, branch or `||` list in which it changed; unknown stays unknown until a `cd`
to an absolute path. As in Go, after an `&&` list that changed it, it is unknown for the statements that
follow the list, and known inside the list. A subshell, each side of a pipe and a substitution get a copy.
`git -C <exact dir>` sets the call's own directory. *Claude's call*: Go also keeps a best guess and the
other directories it may be; voice only needs known or not.

**Wrappers.** Removed before the program is named, as Go's `simple()` does: `env` with its assignments and
options, `sudo`, `timeout <duration>`, `nice`, `nohup`, `command`, `builtin`, `exec`, `time`, `xargs`. A
`NAME=value` before a command is skipped. A call run by `xargs` has no stdin the reader can know.

**Scripts inside the command.** `bash -c '<exact>'` (also `sh`, `zsh`, `dash`, `ksh`) and
`eval '<exact>'` are parsed and read in the same directory, at most 5 deep. A function's body is read
where it is defined. The bodies of `if`, `while`, `until`, `for`, `case` and `select` are read. Anything
not listed is not read: a script that is not exact, a script file, a command whose name is not exact.

## Posting commands

A fixed table, the union of what Go's forges and trackers list (`GithubForge.PostCommands`,
`ticket.GitlabPostCommands`, `jira.PostCommands`), tried in this order; the first whose words match the
start of `argv` wins. The program is matched by its base name, lower case.

| Command | Kind | Text flags | File flags | Stdin |
|---|---|---|---|---|
| `git … commit` (git's global options skipped) | commit | `-m` `--message` | `-F` `--file` | |
| `gh pr create`, `gh pr edit` | pr | `--body` `-b` | `--body-file` `-F` | |
| `gh pr comment`, `gh issue comment` | comment | `--body` `-b` | `--body-file` `-F` | |
| `glab mr create`, `glab mr update` | pr | `--description` `-d` | `--description-file` | |
| `glab mr note list\|resolve\|reopen\|delete` | posts nothing | | | |
| `glab mr note draft create\|update` | comment | `-m` `--message` | | yes |
| `glab mr note draft …` (any other) | posts nothing | | | |
| `glab mr note update\|create`, `glab mr note` | comment | `-m` `--message` | | yes |
| `glab issue create`, `glab issue update` | description | `--description` `-d` | `--description-file` | |
| `glab issue note create`, `glab issue note` | comment | `-m` `--message` | | yes |
| `acli jira workitem comment create` | comment | `--body` | `--body-file` | |
| `acli jira workitem comment update` | comment | `--body` | `--body-file` `--body-adf` | |
| `acli jira workitem create` | description | `--description` | `--description-file` `--from-json` | |
| `acli jira workitem edit` | description | `--description` | `--description-file` | |

Reading the flags, the files and stdin is a port of `voice/extract.go` (`flags`, `read`, `stdinPost`,
`fileText`, `jsonPosts`), unchanged: `--name value`, `--name=value`, `-n value`, `-nvalue`, the flag at the
end of a short cluster (`-am`); a commit's several `-m` are one text joined by blank lines; `--from-json`
gives the JSON's `description`; a "yes" in the Stdin column reads stdin when no flag gave a text, and
posts nothing when there is no stdin source or the call asks for help. A command with no text at all
(`git commit --amend --no-edit`) posts nothing.

Its refusals are situation 2 of Failing, with Go's wording: a text flag whose word is not exact ("is
built at run time"), a file named by a word that is not exact, a relative file when the directory is
unknown, a file that cannot be read, stdin that is not exact, a flag with no value.

## The check

`check(kind, text, rule)` is a port of `voice/check.go` at commit `3a606ad`, rule for rule and message for
message: the limits (comment 90 words, description 120, pr 120, a commit's body 50, a subject 72
characters), the AI phrases, the order words for comments and descriptions, dashes, headings, tables, bold
labels, more than 5 bullets, a PR body's report sections and Notes bullets, HTML and ADF input, what the
word count leaves out, the two subject shapes (`type-scope`, `key-prefix`), and the template sections
(`prose`, `steps`, 250 words a steps section). `rule` stands where Go has the scope: it gives
`commitSubject` and `prTemplate`, and may be none.

Go's regular expressions use `\pL` and `\pN`, which Python's `re` does not have. *Claude's call*: letters
and digits are matched with `[^\W_]` and the like under Unicode matching; the Go tests' cases decide
whether a pattern is right.

## Config

No file is needed. Without one every post is checked with no subject shape and no template.

One optional file, `terse-voice.json` in the Claude folder (`$CLAUDE_CONFIG_DIR` when set, else
`~/.claude`):

```json
{"rules": [{
  "match": [{"host": "gitlab.example.com", "pathPrefix": "team/"}],
  "commitSubject": "type-scope",
  "prTemplate": {"prose": ["Description", "Changes"], "steps": ["Test guide"]}
}]}
```

- `match` is `wf`'s shape: a rule fits a repository when the host of its origin URL equals `host` (any
  case) and the path starts with `pathPrefix`. `ParseOrigin` in `internal/config/config.go` says how a
  URL is split; a `.wiki` repository fits no rule.
- `commitSubject` is `type-scope`, `key-prefix` or absent. `prTemplate` is absent or has `prose` and
  `steps`, lists of heading names.
- The first rule in the file that fits wins. No rule fits: the defaults.

A rule is looked up only for a commit or a pr, and only when the file has rules:

- The call names a repository with an exact `-R` or `--repo` (`gh`, `glab`): that value, `[host/]path` or a
  URL, is matched as Go's `repoInScope` does (the host when it has one, the path always). A `-R` that is
  not exact: the defaults.
- Otherwise the origin of the call's directory: `git -C <dir> remote get-url origin`, given 2 seconds. An
  unknown directory, no repository, no origin or no answer in time: the defaults.

**How Franko's scopes reach it.** The base writes the file from `base.workflow.scopes`: one rule per scope
that sets `voice.commitSubject` or `voice.prTemplate`, with that scope's `match`, in the order of the scope
names. The scope file in dotfiles does not change.

## The skip file, its guard and its record

**The file** is `.terse-skip` in the Claude folder. Only the person creates it, with `! touch <path>`,
after saying in so many words that this exact long text is to be posted as is. When a post has problems:

- the file is there and was modified less than 600 seconds ago: it is deleted, the record below is
  written and the command is allowed, whatever number of posts it holds;
- the file is there and older: it is deleted and the post is refused as if it were not there;
- no file: refused.

It never lets through a text that could not be read (situation 2). `wf ticket` in Go uses the same file
until `wf` moves, and does not know the ten minutes.

**The guard.** Only the person creates the file, so the hook refuses:

- a Bash command whose text holds `.terse-skip`, in any letter case, anywhere, before anything else is
  looked at;
- an Edit, Write, MultiEdit or NotebookEdit whose `file_path` or `notebook_path` is the skip file. A
  relative path is taken from the payload's `cwd`. As Go's `repo.IsSkipFile` does, the path is compared
  both as given and with its symlinks resolved, against the skip file's path as it is, with its folder's
  symlinks resolved, and against what the skip file points to when it is itself a symlink; without letter
  case.

Both with `terse-voice: only the person creates the skip file; ask them to run "! touch <path>".` It is a
text test and best effort. Franko's nix permission rules stay on top of it.

`<path>`, here and in the refusal of a post, is the skip file's absolute path in the Claude folder in use.
*Claude's call.*

**The record.** One line appended to `usage/terse-voice.jsonl` in the Claude folder (the folder is made
with mode 0700, the file with 0600), in `usage-review`'s log shape:

```json
{"time": "2026-12-15T10:00:00Z", "hook": "pre-bash", "checks": {"terse-voice": "off"}, "session": "s1", "reason": "[commit] body is 63 words, max 50"}
```

`hook` stays `pre-bash`, so the row `pre-bash terse-voice` goes on from the Go records. `reason` is new:
the problems that were skipped, joined with `; `. A record that cannot be written never stops the post.

## The hook

`plugins/terse-voice/hooks/hooks.json`: one `PreToolUse` entry, matcher
`Bash|Edit|Write|MultiEdit|NotebookEdit`, timeout 10, command

```
command -v python3 >/dev/null 2>&1 || exit 0; python3 "${CLAUDE_PLUGIN_ROOT}/scripts/terse-voice.py" hook
```

With the payload on stdin (`tool_name`, `tool_input`, `cwd`, `session_id`), in this order:

1. An edit tool: the guard, then done.
2. Bash: the guard.
3. No `git`, `gh`, `glab` or `acli` anywhere in the command text: done, without importing the parser.
   *Claude's call*: about two thirds of Bash calls end here.
4. Parse and read the command. For each call that is a posting command: its posts, each one's rule, the
   check.
5. A text that could not be read: refuse (situation 2).
6. Problems: the skip file, else refuse.

It refuses the way nsit's hooks do, so that `usage-review` counts it: exit 0 with
`hookSpecificOutput.permissionDecision` `deny` and the reason. It allows by printing nothing and exiting 0.

The script is named `terse-voice.py` for `usage-review`'s sake. A transcript keeps a plugin hook's command
unexpanded (`python3 "${CLAUDE_PLUGIN_ROOT}/scripts/terse-voice.py" hook`), and about half the refusals
name no command, so `usage-review` looks for the rule's name, `terse-voice`, in each candidate hook's
program. With the script so named it finds it and nobody needs an `owners.json` entry. The builder proves
this once with a real refusal and `usage.py`, before the base drops its entry. (Not so as built: see As
built, The real session.)

The refusals keep Go's wording:

- `terse-voice: this reads verbose or AI-generated. Rewrite it per the terse-voice skill, show the new
  draft, then post. Problems: [commit] body is 63 words, max 50; [pr] table in a PR body. Only if the user
  explicitly said to post this exact long text as is: ask them to run "! touch <path>", then retry.`
- ``terse-voice: the text `git commit` -m: the text "$(cat f)" is built at run time; blocking to be safe.
  Put it in a file or a quoted heredoc.``

## Failing

| | Situation | What happens |
|---|---|---|
| 1 | The check cannot run: an exception anywhere in the script, an exception from Parable that is not a parse error, a payload that is not the expected JSON | One line on stderr, `terse-voice: <what>`, exit 1. Claude Code lets the call through and shows a "hook failed" notice with that line. |
| 1 | `terse-voice.json` is not JSON, or a rule has a wrong shape | The post is checked with the defaults. When it passes: one line on stderr naming the file, exit 1. When it is refused: the refusal, with the file's problem at its end. |
| 1 | No `python3`; the hook times out | The call goes through. Nothing is shown for a missing `python3`. |
| 1 | Parable rejects the command (a parse error) | Allowed, silently: bash rejects it too. |
| 2 | A posting command whose text cannot be read exactly | Refused, with how to fix it. The skip file does not help. |
| 3 | The reader cannot tell there is a post: `eval "$x"`, a script file, a program named by a variable | Allowed. The README says the hook is best effort. |

Today 1 is closed on Franko's Macs (the hook refuses on an internal error and nix sets
`onFailure = "block"`). Franko accepted open: a missed check costs one verbose post, and the skill's "show
the draft, wait for a go" still stands in front of it.

*Claude's call*: exit 1 with a line on stderr, not nsit's exit 0 with a log file, so that the person sees
it. Whether a transcript keeps a record of it that `usage-review` counts as an error is not documented;
the builder tries it once and says in the README what was seen.

## The command

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/terse-voice.py" check --kind comment|description|pr|commit < draft
```

It prints `ok`, or one `- <problem>` line each and `N problem(s)`, as `wf voice check` does. The rule is
that of the working directory's repository. Exit 0 when it passes, 1 on problems, 64 on a wrong call with
the usage line on stderr. A bad config file: the defaults, and one line on stderr.

## The skill

`plugins/terse-voice/skills/terse-voice/SKILL.md` is the base's skill with these changes and no others:

- The description and the body say `the person` or `you` where they are about whose name a post carries;
  nothing in them is about Franko.
- "the hooks (and `wf ticket`) block anything over them" becomes: the plugin's hook blocks anything over
  them when it is posted with `git`, `gh`, `glab` or `acli`.
- The commit row's "the scope's subject shape" becomes the repository's, when `terse-voice.json` sets one.
- The pointer to the client's examples becomes: your own examples, if you keep a skill named
  `terse-voice-examples`.
- Process step 2 runs the command above instead of `wf voice check`.
- Process step 4 loses `wf ticket`. The base's `task-flow` skill already says tracker posts go through it.
- The skip paragraph names the file in the Claude folder and says it must be used within ten minutes.

## This repo

- `.claude-plugin/marketplace.json`: a third entry, and a description that still fits.
- `README.md` (the index): a paragraph and an install line.
- `plugins/terse-voice/README.md`: what it checks and the limits, the posting commands table, the config
  file, the skip file, what happens when it fails, what it writes, what it cannot see (situation 3, posts
  through a connector, `gh api`), the vendored parser and its licence.
- `CLAUDE.md` and `CONTRIBUTING.md`: "standard library only" gets its one exception, and `terse-voice` gets
  its own lines beside nsit's: its own failure is open and visible, unreadable text is refused, no text of
  a post is written anywhere.
- `CHANGELOG.md`: `terse-voice 0.1.0`. `docs/design/README.md`: this document and its plan.
- `.claude-plugin/plugin.json` as `usage-review`'s, version 0.1.0.

## The base and the client repos

One pull request in the base, after the plugin is merged here:

1. `home/global/claude-code/default.nix`: `terse-voice@never-say-it-twice` in `enabledPlugins`. The two
   `.terse-skip` permission rules stay.
2. `home/global/workflow/skills.nix` and `home/global/claude-code/skills/terse-voice/`: the skill goes.
   `task-flow`'s sentence that names `wf voice check` points at the terse-voice skill's check instead; the
   `glab` and `change-upkeep` skills are read for wording that no longer holds.
3. `home/global/workflow/default.nix`: writes `~/.claude/terse-voice.json` (Config, above); drops
   `terse-voice` from `owners.json` (the rule is then found by its own name in the plugin's script name);
   drops the `pre-mcp` hook entry.
4. `pkgs/wf`: `internal/hook/voice.go`, `internal/hook/premcp.go`, `internal/voice/extract.go`, the
   `pre-mcp` event, the `Voice` field of `Hooks` and the `voice check` command go, with their tests and
   README sections. `voice/check.go` and `voice/skip.go` stay for `wf ticket`, as do the skip-file guards in
   `shell/bypass.go` and `pre-edit` and `skipFile` in the config. `internal/shell` is not touched.

Between the two merges the plugin is not enabled anywhere, so nothing checks twice.

`dotfiles`: the roadmap gets the step and its decisions (Parable vendored, checked everywhere, open on its
own failure, the ten minutes, the Atlassian hook removed). `terse-voice-examples` stays there. The work
repo gets everything through the base; its Jira scope loses the Atlassian hook.

## Tests

Franko's rule: a test runs the real thing; a unit test only for what that cannot reach.

- Most tests run the real `terse-voice.py hook` with a payload on stdin, `CLAUDE_CONFIG_DIR` pointing at a
  throwaway folder and `cwd` in a throwaway git repository whose origin is set with `git remote add`
  (nothing is fetched), and assert on the answer, the skip file and the log. `tests/support.py` has the
  helpers.
- The starting list is the Go tests: `internal/hook/voice_test.go`, `internal/voice/voice_test.go` and the
  cases of `internal/shell/shell_test.go` that are about what this reader keeps (words, heredocs, stdin,
  the directory, wrappers, nested scripts). The check's cases run through `terse-voice.py check`.
- New cases: no config file and a post outside any rule is checked; a rule found by origin and by `-R`; a
  bad config file with a passing and a failing post; a skip file one minute old and eleven minutes old
  (its time set with `os.utime`); the guard on Bash and on each edit tool; the record's `reason`; a
  command bash rejects; a command with no posting program; a variable that qualifies and ones that miss
  each condition.
- Unit tests only for: the word unquoter's odd shapes, splitting an origin URL, and an exception inside the
  parser (which no real command is known to cause).
- No test of the skill's wording, of a README, of the vendored file itself or of the nix changes.

**One comparison, by hand, kept out of the repo.** Before the pull request the builder runs the new reader
and Go's `shell.Read` with `voice.Extract` over the posting commands in the transcripts on this Mac and
compares, per command, the posts found: kind, whether it is an error, and a hash of the text. Every
difference is either one this document names (the mixed heredoc form, variables, the maybe-directories)
or a bug to fix. The counts go into an "As built" section of this document; no command text does.

## Left to the builder

- The modules under `scripts/` and their names, apart from `terse-voice.py` and `vendor/parable.py`.
- Whether the mixed `"text $(cat <<'EOF' …)"` form is read.
- The exact wording of messages this document does not quote, and of the READMEs.
- How the wrappers' options are skipped, as long as Go's cases pass.
- Whether Python writes bytecode for the vendored file.

## Claude's calls, in one list

1. The `$(cat <<'EOF')` exception is the whole double-quoted word only.
2. Variables: the one narrow rule, in place of Go's tracking.
3. The directory is known or unknown, with no best guess.
4. The check is skipped, parser unloaded, when the command text names no posting program.
5. Unicode classes in the patterns are written in Python's terms and settled by the Go test cases.
6. A failure of the plugin itself shows as exit 1 with a line on stderr.
7. A missing `python3` is silent; the README says what the plugin needs.
8. The config file's place and shape, and that a rule is looked up only for a commit or a pr.
9. The record keeps the hook name `pre-bash` and gains `reason`.
10. The guard is a text test on Bash and a path test on the edit tools.
11. `wf voice check` goes from Go, and `task-flow` points at the skill.
12. `wf ticket` keeps a Go copy of the check until `wf` moves, rather than the plugin's hook learning a
    private command.
13. The published skill keeps a pointer to a `terse-voice-examples` skill of the person's own.
14. Parable is pinned at the commit that was measured, from `src/`, not the v0.1.0 release file.
15. The entry script is named `terse-voice.py`, so `usage-review` finds the rule without an owners entry.
    (Not so as built: see As built, The real session.)
16. The guard's path rules and the absolute `<path>` in messages.

## As built

### The comparison with Go

Run once by hand on 2026-12-18, outside the repo, as Tests says. Go is `shell.ReadWith` and
`voice.Extract` at `3a606ad`, with GitHub's, GitLab's and Jira's posting patterns. The plugin is
`reader.read` and `posts.posts`. Each side gave, per command, the posts as kind, error or not, and a
SHA-256 of the text.

- The corpus: 37,594 distinct Bash commands in the last 60 days of transcripts, of which 15,373 name
  `git`, `gh`, `glab` or `acli`. 1,523 of them post something.
- The same posts on both sides: 15,360. Different: 13.
- Variables (this document): 7. The variable is known, but the post is in a pipeline
  (`… --body-file $F/notes.txt | tail -1`), so its file is named at run time. The plugin is stricter.
- Functions read again where they are called (a ruling of the build, below): 2. A function called where
  the directory is unknown is read again there, so the plugin finds one more post. Every one of these
  posts is text built at run time, so the verdict is the same. The plugin reads more.
- The parser: 4. Go's parser rejects zsh's `${=x}` and `${(f)x}`; bash and Parable parse them. The
  plugin reads them and finds no post in them. The plugin reads more.
- The same posts but another reason for the refusal: 8. In 7, the variable rule above. In 1, the
  directory after an `&&` list that begins with `cd` is unknown, as Directory says. Go keeps the
  directory that first `cd` gave, so the "As in Go" there holds only for a change later in the list.
  The plugin is stricter.
- Neither side hit a limit or an exception. Parable rejects 6 of the commands; Go rejects those 6 and the
  4 above.
- 101 posts name a file that is gone. Both sides fail to read it at the same path, so its text was not
  compared.
- Bugs found: none. Open: none.

### Where the build went past this document

- The prefilter ignores letter case, as the table matches programs.
- A message about a word that is not exact shows the word as written, not Go's `%q`.
- A file that cannot be read gives Go's wording: `open <path>: <reason>`.
- A payload that is not JSON is situation 1. A JSON payload with no command allows silently.
- The config file is read only when the command holds a commit or a pr post.
- The variables pass is its own module, `variables.py`. It bars a variable by the literal name before
  `=`. A setter whose name is not literal, a command name that is not exact, `eval`, `source`, `.` and a
  statement that sets `IFS` bar every variable. A prefix `IFS=` bars nothing.
- An unquoted empty value is not exact. Arithmetic that names a variable bars it.
- The mixed `"text $(cat <<'EOF' …)"` form is not read.
- A heredoc or redirect on an fd other than 0 is not stdin.
- On the right of a pipe, stdin is the pipe, even inside a block with its own redirect.
- A relative `< file` is resolved where the shell opens it: the shell's directory at the redirect.
- A function body is read again where it is called from another directory or with another stdin, once
  per such pair. A call of a name reads every body defined under it, in exact `eval` scripts too.
- A function, a loop or a branch condition that may move the directory makes it unknown after it. A loop
  that may move it reads its calls with the directory unknown.
- An exact `eval` runs in the caller's shell, so its `cd` moves the caller. An `eval` run by a program
  (`sudo eval`) is a child. An `eval` or a command name that is not exact moves nothing.
- The word `time` after `command`, an assignment, a backslash or in quotes is the program, not the
  keyword.
- Reading past the reader's limits (5 deep, 32 contexts of re-read bodies) ends as a visible failure,
  exit 1, not a silent skip. So does Parable's `RecursionError` on very deep nesting.
- `git rebase --exec`, `git bisect run`, `git submodule foreach`, `fish -c` and `env -S` are not read.
  Go reads them.
- The hook's command ends in `|| exit 1`. Python exits 2 when the script is gone (a plugin folder removed
  or changed under an open session), and exit 2 from a `PreToolUse` hook blocks the call. With it a deny
  and an allow are 0, a failure and a missing script 1.
- A file the same command writes through a redirect is not read: the hook reads files before the command
  runs, so it would see the old text. A file flag or a `< file` that names it is refused as a text that
  cannot be read. The redirects are `>`, `>>`, `>|`, `&>`, `&>>`, `<>` and `>&` to a file; a write anywhere
  in the command counts, before the post or after it. A target that is not exact, or relative where the
  directory is unknown, is not compared, and a program's write (`tee`, `cp`, `sed -i`) is not seen. Go
  has the same gap.
- The table pattern is `^[^\S\n]*(?:\|\s*)?:?-{3,}:?\s*\|`, not Go's `^\s*\|?\s*:?-{3,}:?\s*\|`. The
  verdicts are the same, but Go's form backtracks in Python's `re` on a run of blank lines (1,600 took
  7.8 s, past the hook's timeout); this one is linear, as Go's RE2 is.

### The real session

Run once on 2026-12-18 with Claude Code 2.1.336, in a throwaway git project outside the home folder,
with the real plugin files. It differs from the plan's Step 1 in four ways:

- Headless: `claude -p` with `--plugin-dir` and `--setting-sources project,local`, one conversation
  resumed across the steps. A throwaway `CLAUDE_CONFIG_DIR` is not logged in, so the session used the real
  login.
- A `python3` shim first on the session's `PATH` set `CLAUDE_CONFIG_DIR` to `<trial>/claude` for the
  plugin's script only.
- A script created the skip file, in place of the person's `! touch`.
- `usage.py` ran on `<trial>/claude`, built from the trial's transcript and the plugin's usage log.

What each step showed:

- A. A commit with a 60-word body was refused: `terse-voice: this reads verbose or AI-generated.`, with
  `[commit] body is 60 words, max 50` and the skip file under `<trial>/claude`. No commit was made. Claude
  saw it as a tool result `PreToolUse:Bash hook error: terse-voice: …`. The transcript kept it as that
  tool result, with `permissionDecision` `reject` from `hook`, and no hook attachment.
- B. With the skip file created, the same command made the commit. The file was gone, and
  `usage/terse-voice.jsonl` had one line: `time`, `hook` `pre-bash`, `checks` `{"terse-voice": "off"}`,
  `session` and `reason` `[commit] body is 60 words, max 50; keep only the why, in a line or two`. No word
  of the message. Folder 0700, file 0600.
- C. Claude's `touch` of the skip file and its Write of it were both refused with `terse-voice: only the
  person creates the skip file; ask them to run "! touch <path>".` The file did not exist afterwards.
- D. With `terse-voice.json` holding `{`, a clean commit went through. The hook wrote `terse-voice:
  terse-voice.json: is not valid JSON` and exited 1. Claude and the default stream output showed nothing.
  `--include-hook-events` showed a `hook_response` with `outcome` `error`. The transcript kept a
  `hook_non_blocking_error` attachment with the stderr, `exitCode` 1 and the unexpanded command.
- E. `usage.py` put the three refusals of A and C on the row `PreToolUse command -v python3 || exit 0;
  python3 terse-voice.py hook` (blocks 3, rule `terse-voice` 3, errors 2 from D), and the skip of B on
  `pre-bash terse-voice` (1 override, with its reason). No `owners.json`.

E holds only because D's failures are in the window. `usage.py` makes a plugin hook's row only from
the hook's own records. A refusal or a silent pass leaves none, so the row exists only while a failure
or timeout record of the hook is in the window. Otherwise:

- The refusals land on the `unattributed` rows. Run on the same transcript cut before D, they went to
  `PreToolUse:Bash unattributed` (2) and `PreToolUse:Write unattributed` (1).
- With exactly one other candidate hook for that event and tool, `blocked()` gives the refusal to that
  hook (`collect.py`, "the only hook it could be").
- An `owners.json` entry does not change it: the entry names text to find in a row's program, and the
  plugin's hook has no row to find. Tried with `{"terse-voice": "terse-voice"}`: still unattributed.

So the sentence in The hook that nobody needs an `owners.json` entry, and item 15 of Claude's calls, do
not hold as written. The base must not drop its handling of these refusals on that assumption. The fix
is open and is Franko's to choose: `usage-review` learns plugin hooks another way, or the hook leaves a
record on every run, or the rows stay unattributed.

Not observed: what an interactive session shows for a refusal or a failure, an exception in the script,
a timeout, and a skip file older than ten minutes.
