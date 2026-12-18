"""The hook on texts that come from heredocs, here-strings, files and stdin.

Ports Go's TestHeredocAndFileBodies (hook and voice), TestExtractUnreadableBodies, TestExtractStdinPosts,
TestVoiceReadsExactnessFromTheShell and TestVoiceReadsGlabDescriptionFilesAndStdinPosts through the real
hook. A text is shown to be read by a long version refused with its word count and a short one allowed.
Rows that need compound commands, functions, nested scripts or cd are Task 5's.
"""
from __future__ import annotations

import json
import unittest
from pathlib import Path

from tests.support import Answer, bash, claude_dir, repo, temp_dir, words

ALLOWED = (0, None, "")
LONG = {
    "pr": (words(121), "[pr] 121 words, max 120"),
    "comment": (words(91), "[comment] 91 words, max 90"),
    "description": (words(121), "[description] 121 words, max 120"),
    "commit": ("fix: x\n\n" + words(51), "[commit] body is 51 words, max 50"),
}
SHORT = {"pr": "done", "comment": "done", "description": "done", "commit": "fix: x"}
FROM_STDIN = "the text comes from stdin, which cannot be read exactly (a pipe, or a heredoc with substitutions)"


def write(folder: Path, name: str, text: str) -> None:
    (folder / name).write_text(text, encoding="utf-8")


def adf(text: str) -> dict:
    """An Atlassian document of one paragraph."""
    return {"type": "doc", "content": [{"type": "paragraph", "content": [{"type": "text", "text": text}]}]}


class Base(unittest.TestCase):
    def assertAllowed(self, a: Answer, what: str = "") -> None:
        self.assertEqual((a.code, a.deny, a.stderr), ALLOWED, what)

    def assertUnreadable(self, a: Answer, why: str) -> None:
        """Refused as a text that cannot be read, naming why."""
        self.assertEqual((a.code, a.stderr), (0, ""))
        self.assertTrue((a.deny or "").startswith("terse-voice: the text "), a.deny)
        self.assertIn("; blocking to be safe. Put it in a file or a quoted heredoc.", a.deny)
        self.assertIn(why, a.deny)

    def assertReads(self, r: Path, cmd: str, kind: str, name: str = "") -> None:
        """cmd posts the text it is given: in the file name when there is one, else in place of {text}.
        The long text is refused with its count, the short one allowed."""
        for text, want in ((LONG[kind][0], LONG[kind][1]), (SHORT[kind], None)):
            if name:
                write(r, name, text)
            line = cmd.replace("{dir}", str(r)).replace("{text}", text)
            a = bash(line, r, claude_dir(self))
            if want is None:
                self.assertAllowed(a, line[:60])
            else:
                self.assertIn(want, a.deny or "", line[:60])


class TestHeredocAndFileBodies(Base):
    """Go's TestHeredocAndFileBodies, the hook's and voice's."""

    FILE_ROWS = (  # the text is in body.md
        ("gh pr create --body-file {dir}/body.md", "pr"),
        ("gh pr create -F body.md", "pr"),
        ("gh pr create --body-file=body.md", "pr"),
        ("gh pr comment 5 -F body.md", "comment"),
        ("git commit -F body.md", "commit"),
        ("acli jira workitem create --description-file body.md", "description"),
        ("acli jira workitem comment update --body-adf body.md", "comment"),
    )
    TEXT_ROWS = (
        ("gh pr create --body-file - <<'EOF'\n{text}\nEOF", "pr"),
        ("gh pr comment 5 --body-file - <<'EOF'\n{text}\nEOF", "comment"),
        ("gh pr create -F - <<< '{text}'", "pr"),
        ("git commit -F - <<'EOF'\n{text}\nEOF", "commit"),
        ("glab issue note 12 -m \"$(cat <<'EOF'\n{text}\nEOF\n)\"", "comment"),
    )

    def test_files_are_read(self):
        r = repo(self)
        for cmd, kind in self.FILE_ROWS:
            with self.subTest(cmd):
                self.assertReads(r, cmd, kind, "body.md")

    def test_heredocs_and_here_strings_are_read(self):
        r = repo(self)
        for cmd, kind in self.TEXT_ROWS:
            with self.subTest(cmd[:30]):
                self.assertReads(r, cmd, kind)

    def test_a_commit_from_a_heredoc_is_checked_for_phrasing(self):  # Go's TestVoiceChecksCommitMessages row
        a = bash("git commit -F - <<'EOF'\nfix(#101): x\n\nIt's worth noting this.\nEOF", repo(self), claude_dir(self))
        self.assertIn("stock AI phrasing", a.deny or "")

    def test_a_json_body_gives_its_description(self):
        r = repo(self)
        cmd = "acli jira workitem create --from-json create.json"
        for description in (adf, str):  # rich text, read through the check as ADF; plain text
            for text, want in ((words(121), "[description] 121 words, max 120"), ("adf text", None)):
                write(r, "create.json", json.dumps({"summary": "Add a thing", "description": description(text)}))
                a = bash(cmd, r, claude_dir(self))
                if want is None:
                    self.assertAllowed(a)
                else:
                    self.assertIn(want, a.deny or "")
        write(r, "create.json", json.dumps({"summary": "Only a title"}))
        self.assertAllowed(bash(cmd, r, claude_dir(self)))

    def test_a_json_body_that_is_not_json_is_refused(self):
        r = repo(self)
        write(r, "bad.json", '{"summary"')
        a = bash("acli jira workitem create --from-json bad.json", r, claude_dir(self))
        self.assertUnreadable(a, "`acli jira workitem create` --from-json: the file is not a JSON object (")
        write(r, "bad.json", '["description"]')
        a = bash("acli jira workitem create --from-json bad.json", r, claude_dir(self))
        self.assertUnreadable(a, "the file is not a JSON object (it is an array)")

    def test_the_skills_heredoc_form_is_read(self):
        cmd = "git commit -m \"$(cat <<'EOF'\nfix: x\n\n%s\nEOF\n)\"" % words(51)
        self.assertIn("[commit] body is 51 words, max 50", bash(cmd, repo(self), claude_dir(self)).deny or "")
        cmd = "git commit -m \"$(cat - <<'EOF'\nfix: x\n\n%s\nEOF\n)\"" % words(51)
        self.assertIn("[commit] body is 51 words, max 50", bash(cmd, repo(self), claude_dir(self)).deny or "")
        cmd = "git commit -m \"$(cat <<'EOF'\nfix: x\n\nwhy\nEOF\n)\""
        self.assertAllowed(bash(cmd, repo(self), claude_dir(self)))

    def test_only_the_whole_word_is_the_heredoc_exception(self):
        r, claude = repo(self), claude_dir(self)
        for cmd in ("git commit -m \"fix: $(cat <<'EOF'\nx\nEOF\n)\"",  # other text around it
                    "git commit -m $(cat <<'EOF'\nfix: x\nEOF\n)",  # not double-quoted
                    "git commit -m \"$(cat <<EOF\nfix: $x\nEOF\n)\"",  # a body that is not exact
                    "git commit -m \"$(cat <<'EOF' | tr a b\nfix: x\nEOF\n)\""):  # not cat alone
            with self.subTest(cmd[:40]):
                self.assertUnreadable(bash(cmd, r, claude), "is built at run time")

    def test_an_unquoted_heredoc_is_exact_only_without_substitutions(self):
        r, claude = repo(self), claude_dir(self)
        ok = "glab mr note 5 <<EOF\ncosts \\$5, done\nEOF"
        self.assertIsNone(bash(ok, r, claude).deny)
        long = "glab mr note 5 <<EOF\ncosts \\$5 \\`x\\` %s\nEOF" % words(91)
        self.assertIn("words, max 90", bash(long, r, claude).deny or "")
        bad = "glab mr note 5 <<EOF\n$(date) done\nEOF"
        self.assertIn("cannot be read exactly", bash(bad, r, claude).deny or "")

    def test_a_tab_stripped_heredoc_is_read(self):
        cmd = "glab mr note 5 <<-'EOF'\n\t%s\n\tEOF" % words(91)
        self.assertIn("[comment] 91 words, max 90", bash(cmd, repo(self), claude_dir(self)).deny or "")

    def test_a_message_file_that_is_not_utf8_is_checked(self):  # review focus 2
        r = repo(self)
        (r / "notes.txt").write_bytes(b"fix: caf\xe9\n\n" + words(51).encode())
        a = bash("git commit -F notes.txt", r, claude_dir(self))
        self.assertIn("[commit] body is 51 words, max 50", a.deny or "")
        self.assertEqual(a.stderr, "")

    def test_a_relative_file_is_read_from_the_commands_directory(self):
        r = repo(self)  # the hook itself runs in the Claude folder; the payload's cwd is r
        write(r, "notes.txt", LONG["commit"][0])
        self.assertIn(LONG["commit"][1], bash("git commit -F notes.txt", r, claude_dir(self)).deny or "")
        write(r, "notes.txt", "fix: x")
        self.assertAllowed(bash("git commit -F notes.txt", r, claude_dir(self)))

    def test_a_missing_file_is_refused(self):
        r = repo(self)
        a = bash("gh pr comment 5 -F missing.md", r, claude_dir(self))
        self.assertUnreadable(a, "`gh pr comment` -F: the file %s/missing.md cannot be read: "  # Go's os.ReadFile error
                                 "open %s/missing.md: no such file or directory" % (r, r))
        write(r, "missing.md", "done")
        self.assertAllowed(bash("gh pr comment 5 -F missing.md", r, claude_dir(self)))

    def test_a_folder_named_as_a_file_is_refused(self):
        r = repo(self)
        (r / "notes").mkdir()
        self.assertUnreadable(bash("git commit -F notes", r, claude_dir(self)), "the file %s/notes cannot be read" % r)

    def test_a_pipe_into_a_note_is_refused(self):
        r, claude = repo(self), claude_dir(self)
        a = bash("cat f | glab mr note 5", r, claude)
        self.assertUnreadable(a, "`glab mr note`: " + FROM_STDIN + "; use a quoted heredoc, a file redirect or -m")
        self.assertAllowed(bash("cat f | glab mr note 5 -m done", r, claude))
        self.assertIn("[comment] 91 words", bash("cat f | glab mr note 5 -m '%s'" % words(91), r, claude).deny or "")


class TestAFileTheCommandWrites(Base):
    """The hook reads files before the command runs, so a file the same command writes is refused, whatever
    it holds now; a write to another file leaves the post's file read."""

    WRITTEN = "is written by this command, and the hook reads files before it runs; write it in an earlier call"

    def test_a_heredoc_written_file_is_refused_even_when_a_short_one_is_there(self):
        r = repo(self)
        write(r, "body.md", "done")  # stale and short: read now, it would pass
        cmd = "cat > %s/body.md <<'EOF'\n%s\nEOF\ngh pr create --body-file %s/body.md" % (r, words(121), r)
        self.assertUnreadable(bash(cmd, r, claude_dir(self)),
                              "`gh pr create` --body-file: the file %s/body.md %s" % (r, self.WRITTEN))
        self.assertAllowed(bash("gh pr create --body-file %s/body.md" % r, r, claude_dir(self)))  # its twin

    def test_a_file_named_by_a_variable_is_refused(self):
        r = repo(self)
        write(r, "msg.txt", "fix: x")
        cmd = "F=%s/msg.txt; cat > \"$F\" <<'EOF'\nfix: x\n\n%s\nEOF\ngit commit -F \"$F\"" % (r, words(51))
        self.assertUnreadable(bash(cmd, r, claude_dir(self)), "the file %s/msg.txt %s" % (r, self.WRITTEN))
        self.assertAllowed(bash("F=%s/msg.txt; git commit -F \"$F\"" % r, r, claude_dir(self)))

    def test_every_write_redirect_counts(self):
        r = repo(self)
        write(r, "notes.txt", "fix: x")
        for write_it in ("printf x >> notes.txt &&", "printf x > notes.txt;", "printf x >| notes.txt;",
                         "printf x &> notes.txt;", "printf x &>> notes.txt;", "printf x 2> notes.txt;",
                         "printf x >& notes.txt;", "true <> notes.txt;", "{ printf x; } > notes.txt;",
                         "f() { printf x; } > notes.txt; f;",
                         "(cd /; printf x > %s/notes.txt);" % r, "bash -c 'printf x > notes.txt';"):
            with self.subTest(write_it):
                a = bash(write_it + " git commit -F notes.txt", r, claude_dir(self))
                self.assertUnreadable(a, "the file %s/notes.txt %s" % (r, self.WRITTEN))

    def test_a_write_after_the_post_counts_too(self):
        r = repo(self)
        write(r, "notes.txt", "fix: x")
        a = bash("git commit -F notes.txt && printf x > notes.txt", r, claude_dir(self))
        self.assertUnreadable(a, "the file %s/notes.txt %s" % (r, self.WRITTEN))

    def test_a_stdin_file_the_command_writes_is_refused(self):
        r = repo(self)
        write(r, "note.md", "done")
        a = bash("printf x > note.md; glab mr note 5 < note.md", r, claude_dir(self))
        self.assertUnreadable(a, "`glab mr note` (stdin): the file %s/note.md %s" % (r, self.WRITTEN))
        self.assertAllowed(bash("glab mr note 5 < note.md", r, claude_dir(self)))

    def test_a_write_to_another_file_still_reads(self):
        r = repo(self)
        for cmd in ("cat > other.md <<'EOF'\nx\nEOF\ngh pr create --body-file body.md",
                    "gh pr create --body-file body.md > out.txt 2>&1",
                    "printf x > \"$(mktemp)\"; gh pr create --body-file %s/body.md" % r,
                    "printf x > \"$OUT\"; gh pr create --body-file body.md"):
            with self.subTest(cmd[:40]):
                self.assertReads(r, cmd, "pr", "body.md")

    def test_a_relative_write_in_an_unknown_directory_is_not_compared(self):
        r = repo(self)
        write(r, "body.md", "done")
        cmd = "cd \"$D\" && printf x > body.md; gh pr create --body-file %s/body.md" % r
        self.assertAllowed(bash(cmd, r, claude_dir(self)))


class TestExtractUnreadableBodies(Base):
    """Go's TestExtractUnreadableBodies, with the refusals of the hook's TestHeredocAndFileBodies."""

    def test_what_cannot_be_read_is_refused_and_says_why(self):
        r = repo(self)
        rows = (
            ('glab issue note 1 -m "$MSG"', '`glab issue note` -m: the text "$MSG" is built at run time'),
            ('glab issue note 1 -m "$(date)"', '"$(date)" is built at run time'),
            ("glab issue note 1 -m", "`glab issue note` -m: the flag has no value that can be read"),
            ("gh pr create --body-file missing.md", "the file %s/missing.md cannot be read" % r),
            ('gh pr create --body-file "$F"',
             '`gh pr create` --body-file: the file "$F" is named at run time; pass a plain path'),
            ("echo x | gh pr create --body-file -",
             "`gh pr create` --body-file: " + FROM_STDIN + "; use a quoted heredoc or a file"),
            ("echo done | gh pr comment 5 -F -", "`gh pr comment` -F: " + FROM_STDIN),
            ("gh pr create -F - <<EOF\nhi $(date)\nEOF", "`gh pr create` -F: " + FROM_STDIN),
            ("acli jira workitem create --from-json -", "`acli jira workitem create` --from-json: " + FROM_STDIN),
            ("git commit -F - < notes.txt", "`git commit` -F: " + FROM_STDIN),
        )
        for cmd, why in rows:
            with self.subTest(cmd):
                self.assertUnreadable(bash(cmd, r, claude_dir(self)), why)

    def test_an_exact_word_is_text(self):
        r = repo(self)
        for cmd in ("glab issue note 101 -m 'use $(pwd)'", "glab issue note 1 -m 'costs $5 and `x`'",
                    "glab issue note 1 -m 'a ${VAR} b'", "glab issue note 1 -m \\$HOME"):
            with self.subTest(cmd):
                self.assertAllowed(bash(cmd, r, claude_dir(self)))

    def test_a_variable_body_is_refused_outside_a_repository(self):  # Go's out-of-scope "$MSG" row, reversed
        a = bash('gh pr comment 1 --body "$MSG"', temp_dir(self), claude_dir(self))
        self.assertUnreadable(a, '`gh pr comment` --body: the text "$MSG" is built at run time')

    def test_a_folder_that_cannot_be_known_does_not_refuse_a_plain_note(self):  # the hook's cd row, reversed
        self.assertAllowed(bash('cd "$(mktemp -d)" && glab issue note 12 -m done', repo(self), claude_dir(self)))


class TestVoiceReadsExactnessFromTheShell(Base):
    def test_exact_words_pass_and_run_time_words_are_refused(self):
        r = repo(self)
        self.assertAllowed(bash("glab issue note 101 -m 'use $(pwd)'", r, claude_dir(self)))
        self.assertAllowed(bash("glab issue note 101 -m 'a ${VAR} b'", r, claude_dir(self)))
        for cmd in ('glab issue note 101 -m "`cat /x`"', 'glab issue note 101 -m "$1"',
                    'glab issue note 101 -m "$@"', 'glab issue note 101 -m "$?"'):
            with self.subTest(cmd):
                self.assertUnreadable(bash(cmd, r, claude_dir(self)), "built at run time")


class TestExtractStdinPosts(Base):
    """Go's TestExtractStdinPosts and TestVoiceReadsGlabDescriptionFilesAndStdinPosts, the rows a plain
    command holds."""

    FILE_ROWS = (  # the text is in note.md
        ("glab mr note create 5 < note.md", "comment"),
        ("glab mr note create 5 < {dir}/note.md", "comment"),
        ("glab mr note 5 < note.md", "comment"),
        ("glab issue note 5 < note.md", "comment"),
        ("glab issue note create 5 < note.md", "comment"),
        ("glab mr note update 9 5 < note.md", "comment"),
        ("glab mr note draft create 5 < note.md", "comment"),
        ("glab mr note draft update 7 5 < note.md", "comment"),
        ("glab mr note 5 0< note.md", "comment"),
        ("glab mr update 5 --description-file note.md", "pr"),
        ("glab mr create --assignee me --title t --description-file note.md", "pr"),
        ("glab issue create --title t --description-file note.md", "description"),
        ("glab issue update 3 --description-file note.md", "description"),
    )
    TEXT_ROWS = (
        ("glab mr note create 5 <<'EOF'\n{text}\nEOF", "comment"),
        ("glab mr note create 5 <<< '{text}'", "comment"),
        ("glab mr note create 5 --description-file - <<'EOF'\n{text}\nEOF", "comment"),
        ("glab mr note create 5 -m '{text}'", "comment"),
        ("glab mr note 5 <<'EOF' | tee out.txt\n{text}\nEOF", "comment"),
        ("glab mr note 5 < none.md <<'EOF'\n{text}\nEOF", "comment"),  # the last source wins
    )

    def test_stdin_is_read(self):
        r = repo(self)
        for cmd, kind in self.FILE_ROWS:
            with self.subTest(cmd):
                self.assertReads(r, cmd, kind, "note.md")
        for cmd, kind in self.TEXT_ROWS:
            with self.subTest(cmd[:40]):
                self.assertReads(r, cmd, kind)

    def test_stdin_that_cannot_be_read_is_refused(self):
        r = repo(self)
        rows = (
            ("cat x | glab mr note 5", FROM_STDIN),
            ("cat x | glab issue note 5", FROM_STDIN),
            ("cat x | glab mr note draft create 5", FROM_STDIN),
            ("cat x | cat | glab mr note create 5", FROM_STDIN),
            ("cat x |& glab mr note create 5", FROM_STDIN),
            ("glab mr note create 5 <<EOF\nhi $(date)\nEOF", FROM_STDIN),
            ('glab mr note 5 <<< "$x"', "`glab mr note`: " + FROM_STDIN),
            ('glab mr note create 5 < "$F" | cat',
             '`glab mr note create` (stdin): the file "$F" is named at run time; pass a plain path'),
            ('glab mr note create 5 < "$F"', "run time"),
            ("glab mr note create 5 < missing.md",
             "`glab mr note create` (stdin): the file %s/missing.md cannot be read" % r),
        )
        for cmd, why in rows:
            with self.subTest(cmd):
                self.assertUnreadable(bash(cmd, r, claude_dir(self)), why)

    def test_no_stdin_source_or_a_help_request_posts_nothing(self):
        r = repo(self)
        for cmd in ("glab mr note 5", "glab issue note 5", "glab mr note create 5", "glab mr note --help",
                    "glab mr note 5 --help", "glab issue note --help", "glab mr note 5 -h",
                    "glab issue note 5 --attach shot.png", "glab mr note draft frob 5", "cat x | glab mr note list 5",
                    "cat x; glab mr note 5", "cat x && glab mr note 5", "cat x | glab mr note 5 --help",
                    "cat x | glab issue note 5 -h", "glab mr note 5 3<<'EOF'\n%s\nEOF" % words(91),
                    "glab mr note 5 <&3", "cat x | glab mr note draft delete 7 5",
                    "cat x | glab mr note resolve abc 5", "cat x | glab mr note draft publish 5"):
            with self.subTest(cmd[:40]):
                self.assertAllowed(bash(cmd, r, claude_dir(self)))


if __name__ == "__main__":
    unittest.main()
