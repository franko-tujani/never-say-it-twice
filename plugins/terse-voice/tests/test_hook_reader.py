"""The hook reads posts wherever a command runs them: after a cd, through wrappers, in nested scripts, in
functions and compound commands, with stdin from an enclosing redirect, and through plain variables.

Ports the voice side of Go's internal/shell tests (TestReadTracksDirectories,
TestCdRunByAnExternalWrapperChangesNothing, TestReadUnwrapsWrappersAndShells, TestShellScriptsAndFedShells,
TestStdinSource, TestReadFunctionFanOutUnreadable) and the rows of hook TestVoiceReadsGlabDescriptionFilesAndStdinPosts
and TestHeredocAndFileBodies that need them. Every case runs the real hook: a long text refused with its
count and a short one allowed, so a reader that skips the call fails.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import List, Optional

from tests.support import bash, claude_dir, repo, temp_dir, words
from tests.test_hook_bodies import FROM_STDIN, LONG, SHORT, Base, write

UNKNOWN_DIR = "is relative to a directory that cannot be worked out; pass an absolute path"
RUN_TIME_FILE = "is named at run time; pass a plain path"


def assertPastALimit(case, a) -> None:
    """The reader ran out of a budget: situation 1, one line on stderr and exit 1, never a silent allow."""
    case.assertEqual((a.code, a.deny), (1, None), a.stderr)
    case.assertEqual(len(a.stderr.splitlines()), 1, a.stderr)
    case.assertTrue(a.stderr.startswith("terse-voice: "), a.stderr)
    case.assertNotIn("Traceback", a.stderr)


class Dirs(Base):
    def setUp(self):
        self.r = repo(self)
        (self.r / "sub").mkdir()
        (self.r / "a b").mkdir()
        self.out = temp_dir(self)
        self.places: List[Path] = [self.r, self.r / "sub", self.r / "a b", self.out]

    def assertDir(self, cmd: str, where: Optional[Path], name: str = "notes.txt", kind: str = "commit") -> None:
        """cmd posts a text of kind from the file name: it reads where/name, or where is None and the
        directory cannot be worked out."""
        cmd = cmd.replace("{out}", str(self.out))
        if where is None:
            for p in self.places:
                write(p, name, SHORT[kind])
            self.assertUnreadable(bash(cmd, self.r, claude_dir(self)), UNKNOWN_DIR)
            return
        for here, elsewhere, want in ((LONG[kind][0], SHORT[kind], LONG[kind][1]),
                                      (SHORT[kind], LONG[kind][0], None)):
            for p in self.places:
                write(p, name, here if p == where else elsewhere)
            a = bash(cmd, self.r, claude_dir(self))
            if want is None:
                self.assertAllowed(a, cmd)
            else:
                self.assertIn(want, a.deny or "", cmd)


class TestDirectory(Dirs):
    def test_cd_then_a_relative_file(self):
        self.assertDir("cd sub && git commit -F notes.txt", self.r / "sub")

    def test_after_a_branch_that_moved_the_directory_is_unknown(self):
        cmd = "if true; then cd sub; fi\ngit commit -F notes.txt"
        self.assertIn("is relative to a directory that cannot be worked out; pass an absolute path",
                      bash(cmd, self.r, claude_dir(self)).deny)

    def test_git_dash_C_sets_the_calls_directory(self):
        self.assertDir("git -C {out} commit -F notes.txt", self.out)
        self.assertDir("git -C sub -C .. commit -F notes.txt", self.r)
        self.assertDir("git -C sub status; git commit -F notes.txt", self.r)  # the call's own, not the shell's
        self.assertDir('git -C "$D" commit -F notes.txt', None)

    def test_the_directory_is_tracked(self):  # Go's TestReadTracksDirectories, voice side
        sub, out = self.r / "sub", self.out
        rows = (
            ("cd sub; cd ..; git commit -F notes.txt", self.r),
            ("cd sub\ngit commit -F notes.txt", sub),
            ("cd 'a b' && git commit -F notes.txt", self.r / "a b"),
            ("cd {out} && git commit -F notes.txt && echo done", out),
            ('cd "$X" && git commit -F notes.txt', None),
            ("cd - && git commit -F notes.txt", None),
            ("popd; git commit -F notes.txt", None),
            ("pushd {out}; popd; git commit -F notes.txt", None),  # Go knows the stack; the spec does not
            ("pushd {out} && git commit -F notes.txt", None),
            ("(cd {out}); git commit -F notes.txt", self.r),
            ("(cd {out}; git commit -F notes.txt)", out),
            ("cd {out} | true; git commit -F notes.txt", self.r),
            ("x=$(cd {out}); git commit -F notes.txt", self.r),
            ("cd {out} & git commit -F notes.txt", self.r),
            ("bash -c 'cd {out} && git commit -F notes.txt'", out),
            ("env -C {out} git commit -F notes.txt", out),
            ("if true; then cd {out}; git commit -F notes.txt; fi", out),
            ("while false; do cd {out}; done; git commit -F notes.txt", None),
            ("case a in a) cd {out};; esac; git commit -F notes.txt", None),
            ("test -d b || cd sub; git commit -F notes.txt", None),
            ("cd sub && true; git commit -F notes.txt", None),
            ('cd "$X"; cd sub; git commit -F notes.txt', None),
            ('cd "$X"; cd {out}; git commit -F notes.txt', out),
        )
        for cmd, where in rows:
            with self.subTest(cmd):
                self.assertDir(cmd, where)

    def test_only_the_cd_builtin_moves_the_directory(self):  # Go's TestCdRunByAnExternalWrapperChangesNothing
        for cmd in ("env cd {out}; git commit -F notes.txt", "sudo cd {out}; git commit -F notes.txt",
                    "/usr/bin/cd {out}; git commit -F notes.txt", "CD {out}; git commit -F notes.txt",
                    "exec cd {out}; git commit -F notes.txt",
                    "command time cd {out}; git commit -F notes.txt",  # fix round 4: time as a word is the program
                    "FOO=1 time cd {out}; git commit -F notes.txt"):
            with self.subTest(cmd):
                self.assertDir(cmd, self.r)
        for cmd in ("command cd {out}; git commit -F notes.txt", "builtin cd {out}; git commit -F notes.txt",
                    "time cd {out}; git commit -F notes.txt"):
            with self.subTest(cmd):
                self.assertDir(cmd, self.out)

    def test_a_redirect_is_opened_in_the_shells_directory(self):  # fix round 1, F1
        sub = self.r / "sub"
        for cmd, where in (("{ cd sub; glab mr note 5; } < note.md", self.r),
                           ("env -C sub glab mr note 5 < note.md", self.r),
                           ("sudo -D sub glab mr note 5 < note.md", self.r),
                           ("cd sub && glab mr note 5 < note.md", sub),
                           ("cd sub && { cd ..; glab mr note 5; } < note.md", sub),
                           ('cd "$X"; { cd /; glab mr note 5; } < note.md', None)):
            with self.subTest(cmd):
                self.assertDir(cmd, where, "note.md", "comment")

    def test_a_function_is_read_where_it_is_called(self):  # fix round 1, F2
        cmd = "f() { git commit -F notes.txt; }; cd sub; f"
        write(self.r, "notes.txt", SHORT["commit"])  # read where it is defined too, as the spec says
        write(self.r / "sub", "notes.txt", LONG["commit"][0])
        self.assertIn(LONG["commit"][1], bash(cmd, self.r, claude_dir(self)).deny or "")
        write(self.r / "sub", "notes.txt", SHORT["commit"])
        self.assertAllowed(bash(cmd, self.r, claude_dir(self)))
        self.assertUnreadable(bash('f() { git commit -F notes.txt; }; cd "$X"; f', self.r, claude_dir(self)),
                              UNKNOWN_DIR)

    def test_a_function_that_moves_the_directory_leaves_it_unknown(self):  # fix round 1, F2
        self.assertDir("f() { cd sub; }; f; git commit -F notes.txt", None)
        self.assertDir("f() { cd sub; }; git commit -F notes.txt", self.r)  # defined, not called

    def test_a_condition_that_moves_the_directory_leaves_it_unknown(self):  # fix round 1, F4
        for cmd in ("if cd sub; then :; fi; git commit -F notes.txt",
                    "while cd ..; do :; done; git commit -F notes.txt",
                    "until cd sub; do :; done; git commit -F notes.txt"):
            with self.subTest(cmd):
                self.assertDir(cmd, None)
        self.assertDir("if cd sub; then git commit -F notes.txt; fi", self.r / "sub")

    def test_a_loop_that_moves_the_directory_reads_its_calls_in_an_unknown_one(self):  # fix round 1, F5
        for cmd in ("for i in 1 2; do git commit -F notes.txt; cd sub; done",
                    "while true; do git commit -F notes.txt; cd sub; done",
                    "for i in 1 2; do git commit -F notes.txt; if true; then cd sub; fi; done"):
            with self.subTest(cmd):
                self.assertDir(cmd, None)
        self.assertDir("for i in 1 2; do cd {out}; git commit -F notes.txt; done", self.out)
        self.assertDir("for i in 1 2; do git commit -F notes.txt; done", self.r)

    def test_nested_moving_loops_are_read_in_time(self):  # fix round 2, N1
        known, unknown = "git commit -F notes.txt", "git commit -F notes.txt"
        for _ in range(25):
            known = "for i in 1; do cd {out}; %s; cd sub; done" % known
            unknown = "for i in 1; do %s; cd sub; done" % unknown
        write(self.r, "notes.txt", SHORT["commit"])
        write(self.out, "notes.txt", LONG["commit"][0])
        a = bash(known.replace("{out}", str(self.out)), self.r, claude_dir(self), timeout=20)
        self.assertIn(LONG["commit"][1], a.deny or "")
        write(self.out, "notes.txt", SHORT["commit"])
        self.assertAllowed(bash(known.replace("{out}", str(self.out)), self.r, claude_dir(self), timeout=20))
        self.assertUnreadable(bash(unknown, self.r, claude_dir(self), timeout=20), UNKNOWN_DIR)

    def test_a_function_defined_in_an_unknown_directory_moves_its_caller(self):  # fix round 2, N3
        self.assertDir('cd "$X"; f() { cd sub; }; cd %s; f; git commit -F notes.txt' % self.r, None)

    def test_what_names_the_command_is_what_moves(self):  # fix round 3, M1
        for cmd in ("for i in 1 2; do git commit -F notes.txt; \\cd sub; done",
                    'for i in 1 2; do git commit -F notes.txt; "cd" sub; done',
                    "for i in 1 2; do git commit -F notes.txt; command -p cd sub; done",
                    "for i in 1 2; do git commit -F notes.txt; f() { cd sub; }; f; done",
                    "while true; do git commit -F notes.txt; f() { cd sub; }; f; done",
                    "for i in 1 2; do git commit -F notes.txt; f; f() { cd sub; }; done"):
            with self.subTest(cmd):
                self.assertDir(cmd, None)
        self.assertDir("for i in 1 2; do git commit -F notes.txt; env cd sub; done", self.r)  # not the builtin

    def test_an_unread_command_keeps_the_directory(self):  # fix round 3 correction: the spec's list is closed
        for cmd in ('for f in a b; do $LINT "$f"; done; git commit -F notes.txt',
                    'for i in 1 2; do git commit -F notes.txt; $X sub; done',
                    'eval "$(ssh-agent)"; git commit -F notes.txt',
                    'for i in 1 2; do eval "$X"; git commit -F notes.txt; done'):
            with self.subTest(cmd):
                self.assertDir(cmd, self.r)

    def test_a_recursive_function_called_elsewhere_is_read(self):  # fix round 3, M2
        cmd = "f() { git commit -F notes.txt; f; }; cd sub; f"
        write(self.r, "notes.txt", SHORT["commit"])
        write(self.r / "sub", "notes.txt", LONG["commit"][0])
        self.assertIn(LONG["commit"][1], bash(cmd, self.r, claude_dir(self)).deny or "")
        write(self.r / "sub", "notes.txt", SHORT["commit"])
        self.assertAllowed(bash(cmd, self.r, claude_dir(self)))
        self.assertAllowed(bash("f() { git commit -m x; f; }; cd sub; f", self.r, claude_dir(self)))

    def test_a_helper_called_many_times_is_read(self):  # fix round 3, M2
        calls = "f a; " * 33
        self.assertDir("f() { echo; }; cd sub; %sgit commit -F notes.txt" % calls, self.r / "sub")
        self.assertDir('f() { echo; }; cd "$(git rev-parse --show-toplevel)"; %sgit commit -F notes.txt' % calls,
                       None)

    def test_eval_runs_in_this_shell(self):  # fix round 3, M3
        self.assertDir("eval 'cd sub'; git commit -F notes.txt", self.r / "sub")
        self.assertDir("eval cd sub; git commit -F notes.txt", self.r / "sub")
        self.assertDir("bash -c 'cd sub'; git commit -F notes.txt", self.r)  # a child moves nothing
        for cmd in ("for i in 1 2; do git commit -F notes.txt; eval 'cd sub'; done",
                    "f() { eval 'cd sub'; }; f; git commit -F notes.txt"):
            with self.subTest(cmd):
                self.assertDir(cmd, None)

    def test_a_function_defined_anywhere_may_be_the_one_called(self):  # fix round 4, findings 1 and 3
        for cmd in ("while f; do git commit -F notes.txt; f() { cd sub; }; done",
                    "until f; do git commit -F notes.txt; f() { cd sub; false; }; done",
                    "for i in 1 2; do git commit -F notes.txt; eval 'f() { cd sub; }; f'; done",
                    "for i in 1 2; do git commit -F notes.txt; eval 'f() { cd sub; }'; f; done",
                    "for i in 1 2; do git commit -F notes.txt; eval \"eval 'f() { cd sub; }'\"; f; done",
                    "while g; do git commit -F notes.txt; f() { cd sub; }; done; g() { f; }",
                    "bash -c 'until f; do git commit -F notes.txt; f() { cd sub; false; }; done'"):
            with self.subTest(cmd):
                self.assertDir(cmd, None)

    def test_a_function_called_through_another_is_read_where_that_is_called(self):  # fix round 4, finding 2
        cmd = "f() { g; }; cd sub; g() { git commit -F notes.txt; }; cd ..; f"
        write(self.r / "sub", "notes.txt", SHORT["commit"])  # g is read where it is defined too
        write(self.r, "notes.txt", LONG["commit"][0])
        self.assertIn(LONG["commit"][1], bash(cmd, self.r, claude_dir(self)).deny or "")
        write(self.r, "notes.txt", SHORT["commit"])
        self.assertAllowed(bash(cmd, self.r, claude_dir(self)))

    def test_a_function_may_call_many_defined_below_it(self):  # fix round 4: a body's first read is no re-read
        calls = "".join("h%d; " % i for i in range(40))
        helpers = "".join("h%d() { :; }; " % i for i in range(40))
        self.assertDir("main() { %sgit commit -F notes.txt; }; %smain" % (calls, helpers), self.r)

    def test_an_eval_a_program_runs_moves_nothing(self):  # fix round 4, finding 4
        for cmd in ("sudo eval 'cd sub'; git commit -F notes.txt", "env eval 'cd sub'; git commit -F notes.txt",
                    "/bin/eval 'cd sub'; git commit -F notes.txt",
                    "for i in 1 2; do git commit -F notes.txt; env eval 'cd sub'; done"):
            with self.subTest(cmd):
                self.assertDir(cmd, self.r)
        self.assertDir("command eval 'cd sub'; git commit -F notes.txt", self.r / "sub")  # the builtin still
        self.assertDir("cd sub && env eval 'git commit -F notes.txt'", self.r / "sub")  # its script is still read

    def test_cd_home(self):
        a = bash("cd ~ && git commit -F notes.txt", self.r, claude_dir(self))
        self.assertUnreadable(a, "/notes.txt: no such file or directory")
        self.assertNotIn(str(self.r), a.deny)

    def test_a_relative_file_after_an_unknown_cd_is_refused(self):  # Go's TestExtractUnreadableBodies row
        a = bash('cd "$X" && gh pr create --body-file rel.md', self.r, claude_dir(self))
        self.assertUnreadable(a, '`gh pr create` --body-file: the file "rel.md" ' + UNKNOWN_DIR)
        self.assertReads(self.r, 'cd "$X" && gh pr create --body-file {dir}/body.md', "pr", "body.md")


class TestWrappers(Base):
    def test_a_wrapped_commit_is_read(self):  # Go's TestReadUnwrapsWrappersAndShells
        r = repo(self)
        for prefix in ("env GIT_AUTHOR_NAME=x", "env -i PATH=/usr/bin", "env -u X", "/usr/bin/env", "sudo -u u",
                       "sudo FOO=1", "timeout 5", "timeout -k 5 30", "nice -n 5", "nohup", "command", "exec",
                       "time", "xargs -n 1", "FOO=1 BAR=2", "sudo -u u env A=1 timeout 5 nice"):
            with self.subTest(prefix):
                self.assertReads(r, prefix + " git commit -m '{text}'", "commit")

    def test_xargs_gives_no_stdin_the_reader_knows(self):
        r = repo(self)
        write(r, "note.md", "done")
        self.assertUnreadable(bash("echo 5 | xargs glab mr note", r, claude_dir(self)), FROM_STDIN)
        self.assertUnreadable(bash("xargs glab mr note 5 < note.md", r, claude_dir(self)), FROM_STDIN)
        self.assertReads(r, "echo 5 | xargs glab mr note -m '{text}'", "comment")

    def test_a_script_built_at_run_time_is_not_read(self):  # situation 3
        r, long = repo(self), LONG["commit"][0]
        for cmd in ('bash -c "$script"', 'eval "$x"', '$GIT commit -m "%s"' % long, '"$D"/git commit -m "%s"' % long,
                    "bash script.sh", "echo 'git commit -m \"%s\"' | sh" % long,
                    "echo x | xargs sh -c 'git commit -m \"%s\"'" % long, "env -S 'git commit -m \"%s\"'" % long,
                    "fish -c 'git commit -m \"%s\"'" % long):
            with self.subTest(cmd[:30]):
                self.assertAllowed(bash(cmd, r, claude_dir(self)))

    def test_a_script_git_runs_is_not_read(self):  # the spec's list is closed; Go reads rebase --exec
        r = repo(self)
        write(r, "note.md", LONG["comment"][0])
        for cmd in ("git rebase --exec 'glab mr note 5' main < note.md",
                    "git rebase -x 'glab mr note 5' main < note.md"):
            with self.subTest(cmd):
                self.assertAllowed(bash(cmd, r, claude_dir(self)))


class TestScripts(Dirs):
    def test_bash_dash_c_is_read(self):  # Go's TestReadUnwrapsWrappersAndShells and TestShellScriptsAndFedShells
        for cmd in ("bash -c 'git commit -m \"{text}\"'", "sh -c \"git commit -m '{text}'\"",
                    "zsh -c 'git commit -m \"{text}\"'", "dash -c 'git commit -m \"{text}\"'",
                    "ksh -c 'git commit -m \"{text}\"'", "/bin/bash -c 'git commit -m \"{text}\"'",
                    "bash -c -- 'git commit -m \"{text}\"'", "bash -xc 'git commit -m \"{text}\"'",
                    "bash -c -o pipefail 'git commit -m \"{text}\"'", "bash -e -c 'git commit -m \"{text}\"' name",
                    "bash --command='git commit -m \"{text}\"'",
                    "eval 'git commit -m \"{text}\"'", "eval git commit -m \"'{text}'\"",
                    "bash -c 'git status; git commit -m \"{text}\"'",
                    "bash -c \"bash -c 'git commit -m \\\"{text}\\\"'\""):
            with self.subTest(cmd[:30]):
                self.assertReads(self.r, cmd, "commit")

    def test_a_script_runs_in_the_callers_directory(self):
        self.assertDir("cd sub && bash -c 'git commit -F notes.txt'", self.r / "sub")
        self.assertDir("cd sub && eval 'git commit -F notes.txt'", self.r / "sub")

    def test_substitutions_are_read_five_deep(self):
        self.assertReads(self.r, "echo \"$(git commit -m '{text}')\"", "commit")
        self.assertReads(self.r, "true $(true $(true $(true $(true $(git commit -m '{text}')))))", "commit")
        self.assertReads(self.r, "diff <(git commit -m '{text}') x", "commit")
        too_deep = "true $(true $(true $(true $(true $(true $(git commit -m '%s'))))))" % LONG["commit"][0]
        assertPastALimit(self, bash(too_deep, self.r, claude_dir(self)))  # fix round 2: never skipped

    def test_eval_scripts_are_read_five_deep(self):  # fix round 4: knowing the functions keeps the walk's limit
        self.assertDir("eval eval eval eval eval git commit -F notes.txt", self.r)
        assertPastALimit(self, bash("eval eval eval eval eval eval git commit -F notes.txt", self.r, claude_dir(self)))

    def test_a_script_reads_the_stdin_it_is_given(self):  # Go's TestStdinSource and the hook's stdin rows
        self.assertReads(self.r, "bash -c 'glab mr note 5' < note.md", "comment", "note.md")
        self.assertReads(self.r, "sh -c 'glab mr note 5' <<'EOF'\n{text}\nEOF", "comment")
        for cmd in ("cat x | bash -c 'glab mr note 5'", "bash -c 'cat x | glab mr note 5'"):
            with self.subTest(cmd):
                self.assertUnreadable(bash(cmd, self.r, claude_dir(self)), FROM_STDIN)
        self.assertAllowed(bash("bash -c 'glab mr note 5'", self.r, claude_dir(self)))


class TestCompoundCommands(Base):
    def test_a_commit_in_a_loop_or_function_is_read(self):
        r = repo(self)
        c = "git commit -m '{text}'"
        for cmd in ("for i in 1; do %s; done", "while true; do %s; break; done", "until false; do %s; done",
                    "for ((i=0; i<1; i++)); do %s; done", "select x in a; do %s; done",
                    "if true; then %s; fi", "if false; then :; else %s; fi", "if false; then :; elif true; then %s; fi",
                    "case a in b) ;; a) %s;; esac", "f() { %s; }", "function f { %s; }", "f() { %s; }; f",
                    "{ %s; }", "( %s )", "! %s", "time %s", "coproc %s", "%s &", "true && %s || false",
                    "[[ -n x ]] && %s"):
            cmd = cmd % c
            with self.subTest(cmd):
                self.assertReads(r, cmd, "commit")

    FILE_ROWS = (  # the text is in note.md
        "{ glab mr note 5; } < note.md",
        "while true; do glab mr note 5; done < note.md",
        "for i in 1; do glab mr note 5; done < note.md",
        "if true; then glab mr note 5; fi < note.md",
        "case a in a) glab mr note 5;; esac < note.md",
        "( glab mr note 5 ) < note.md",
        "{ glab mr note 5 < note.md; } < none.md",
        "{ echo; { glab mr note 5; }; } < note.md",
        "f() { glab mr note 5; }; f < note.md",
        "f() { glab mr note 5; } < note.md; f",
        "f() { g; }; g() { glab mr note 5; }; f < note.md",
        "cat x | { glab mr note 5; } < note.md",
    )
    TEXT_ROWS = (
        "( glab mr note 5 ) <<'EOF'\n{text}\nEOF",
        "for i in 1; do glab mr note 5; done <<< '{text}'",
        "{ glab mr note 5 <<< '{text}'; } < none.md",
        "f() { glab mr note 5; }; f <<'EOF'\n{text}\nEOF",
    )

    def test_an_enclosing_redirect_feeds_stdin(self):  # Go's TestStdinSource, the hook's stdin rows
        r = repo(self)
        for cmd in self.FILE_ROWS:
            with self.subTest(cmd):
                self.assertReads(r, cmd, "comment", "note.md")
        (r / "sub").mkdir()
        self.assertReads(r, "cd sub && { glab mr note 5; } < note.md", "comment", "sub/note.md")
        for cmd in self.TEXT_ROWS:
            with self.subTest(cmd[:30]):
                self.assertReads(r, cmd, "comment")

    def test_the_nearest_source_wins_and_a_pipe_drops_what_came_from_outside(self):
        r = repo(self)
        write(r, "note.md", LONG["comment"][0])
        for cmd in ("{ cat x | glab mr note 5; } < note.md", "cat f | { echo; glab mr note 5; }",
                    "f() { glab mr note 5; }; cat x | f", "while true; do cat x | glab mr note 5; done < note.md"):
            with self.subTest(cmd):
                self.assertUnreadable(bash(cmd, r, claude_dir(self)), FROM_STDIN)

    def test_a_redirect_feeds_only_what_it_encloses(self):
        r = repo(self)
        write(r, "note.md", LONG["comment"][0])
        for cmd in ("{ true; } < note.md; glab mr note 5", "f() { glab mr note 5; }; f",
                    "f() { glab mr note 5; }; true < note.md; f", "{ glab mr note 5; } <<'EOF'\ndone and in QA\nEOF"):
            with self.subTest(cmd):
                self.assertAllowed(bash(cmd, r, claude_dir(self)))

    def test_a_function_that_calls_itself_is_read_in_time(self):  # Go's TestReadFunctionFanOutUnreadable
        r = repo(self)
        write(r, "x", LONG["comment"][0])
        wide = "f() { " + "f; " * 50 + "glab mr note 5; }; f < x"
        mutual = "".join("g%d() { %sglab mr note 5; }; " % (i, ("g%d; " % (i % 5 + 1)) * 50) for i in range(1, 6))
        for cmd in (wide, mutual + "g1 < x"):  # fix round 3: each body is read once per context, in time
            start = time.monotonic()
            a = bash(cmd, r, claude_dir(self))
            self.assertLess(time.monotonic() - start, 5)
            self.assertIn("[comment] 91 words", a.deny or "")

    def test_a_call_reads_every_body_its_name_may_run(self):  # fix round 4, finding 2
        r = repo(self)
        for cmd in ("g() { :; }; f() { g; }; f < note.md; g() { glab mr note 5; }; f < note.md",
                    "f() { g < note.md; }; g() { glab mr note 5; }; f",
                    "for i in 1 2; do f < note.md; f() { glab mr note 5; }; done",
                    "g() { f < note.md; }; for i in 1 2; do g; eval 'f() { glab mr note 5; }'; done"):
            with self.subTest(cmd):
                self.assertReads(r, cmd, "comment", "note.md")

    def test_many_calls_in_one_context_are_read(self):  # fix round 3, M2
        r = repo(self)
        (r / "sub").mkdir()
        cmd = "g() { glab mr note 5; }; cd sub; " + "g; " * 32 + "cd ..; g < note.md"
        self.assertReads(r, cmd, "comment", "note.md")

    def test_running_out_of_re_reads_never_skips_a_call(self):  # fix round 2, N3; contexts since round 3
        r = repo(self)
        write(r, "note.md", LONG["comment"][0])
        cmd = "g() { glab mr note 5; }; " + "".join("cd /d%d; g; " % i for i in range(33)) + "g < note.md"
        assertPastALimit(self, bash(cmd, r, claude_dir(self)))


class TestVariables(Base):
    def test_a_variable_set_to_plain_text_names_the_file(self):
        r, claude = repo(self), claude_dir(self)
        write(r, "notes.txt", "fix: x\n\n" + words(51))
        cmd = "f=%s/notes.txt\ngit commit -F \"$f\"" % r
        self.assertIn("[commit] body is 51 words, max 50", bash(cmd, r, claude).deny)

    def test_where_a_plain_variable_is_read(self):
        r = repo(self)
        (r / "sub").mkdir()
        for cmd in ('f=notes.txt; git commit -F "$f"', 'f=notes.txt && git commit -F "$f"',
                    'f=notes.txt; git commit -F ${f}', "f='notes.txt'; (git commit -F \"$f\")",
                    'f=notes.txt; echo "$(git commit -F "$f")"', 'f="{dir}/notes.txt"; cd /; git commit -F "$f"'):
            with self.subTest(cmd):
                self.assertReads(r, cmd, "commit", "notes.txt")
        self.assertReads(r, 'd=sub; cd "$d" && git commit -F notes.txt', "commit", "sub/notes.txt")
        self.assertReads(r, "m='{text}'; git commit -m \"$m\"", "commit")

    def test_a_setter_bars_only_the_name_it_sets(self):  # fix round 1, F3
        r = repo(self)
        for cmd in ('f=n.txt; export PATH="$PATH:/x"; git commit -F "$f"',
                    'f=n.txt; while IFS= read -r l; do :; done < x; git commit -F "$f"',
                    'f=n.txt; g() { local x="$1"; }; git commit -F "$f"'):
            with self.subTest(cmd):
                self.assertReads(r, cmd, "commit", "n.txt")

    def test_variables_that_do_not_qualify(self):
        r, claude = repo(self), claude_dir(self)
        for cmd in ('f=a; f=b; git commit -F "$f"', 'git commit -F "$f"', 'f=$(mktemp); git commit -F "$f"',
                    'if true; then f=n.txt; fi; git commit -F "$f"', 'f=n.txt; read f; git commit -F "$f"',
                    'f=n.txt || true; git commit -F "$f"', 'for f in n.txt; do git commit -F "$f"; done'):
            with self.subTest(cmd):
                self.assertIn("is named at run time; pass a plain path", bash(cmd, r, claude).deny)

    def test_more_variables_that_do_not_qualify(self):
        r, claude = repo(self), claude_dir(self)
        write(r, "n.txt", "fix: x")
        for cmd in ('git commit -F "$f"; f=n.txt', 'f=n.txt; f+=x; git commit -F "$f"',
                    'f=n.txt; export f; git commit -F "$f"',
                    'f=n.txt; unset f; git commit -F "$f"', 'f=n.txt; eval true; git commit -F "$f"',
                    'f=n.txt; source x.sh; git commit -F "$f"', 'f=n.txt; mapfile f < x; git commit -F "$f"',
                    'f=n.txt; printf -v f x; git commit -F "$f"', 'f=n.txt; declare -n g=f; g=x; git commit -F "$f"',
                    'f=n.txt; : "${f:=x}"; git commit -F "$f"', 'f=n.txt; (( f = 1 )); git commit -F "$f"',
                    'f=n.txt; f() { f=x; }; git commit -F "$f"', 'f=n.txt | true; git commit -F "$f"',
                    'f=n.txt & git commit -F "$f"', 'f=n.txt; git commit -F "$f" | cat',
                    'f=n.txt; { git commit -F "$f"; }', 'f=n.txt; bash -c \'git commit -F "$f"\'',
                    'f=n.txt; $X; git commit -F "$f"', 'f=n.txt; read "$v"; git commit -F "$f"',
                    'IFS=.; f=n.txt; git commit -F $f', 'f="n.txt x"; git commit -F $f',
                    'REPLY=n.txt; read; git commit -F "$REPLY"', 'f=n.txt; getopts ab f; git commit -F "$f"',
                    'IFS=. x=1; f=n.txt; git commit -F $f'):
            with self.subTest(cmd):
                self.assertUnreadable(bash(cmd, r, claude), RUN_TIME_FILE)
