from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from typing import List

from tests.support import SCRIPT, claude_dir, env_for, repo, run_check, words


class CheckTextCase(unittest.TestCase):
    def problems(self, kind: str, text: str) -> List[str]:
        """The problem lines `check` prints; [] when it says ok."""
        code, out, err = run_check(kind, text, repo(self), claude_dir(self))
        self.assertEqual(err, "")
        if out == "ok\n":
            self.assertEqual(code, 0)
            return []
        self.assertEqual(code, 1, out)
        lines = out.splitlines()
        self.assertEqual(lines[-1], "%d problem(s)" % (len(lines) - 1))
        return [l[2:] for l in lines[:-1]]

    def assertHas(self, problems: List[str], want: str) -> None:
        self.assertTrue(any(want in p for p in problems), "%r not in %r" % (want, problems))

    def assertHasNot(self, problems: List[str], want: str) -> None:
        self.assertFalse(any(want in p for p in problems), "%r in %r" % (want, problems))


class TestTheCommand(CheckTextCase):
    def test_a_long_comment_lists_its_problem(self):
        code, out, _ = run_check("comment", words(91), repo(self), claude_dir(self))
        self.assertEqual((code, out), (1, "- 91 words, max 90\n1 problem(s)\n"))

    def test_a_short_comment_is_ok(self):
        self.assertEqual(run_check("comment", "@sam done, in QA.", repo(self), claude_dir(self))[:2], (0, "ok\n"))

    def test_an_unknown_kind_is_usage(self):
        code, out, err = run_check("essay", "x", repo(self), claude_dir(self))
        self.assertEqual((code, out), (64, ""))
        self.assertIn("usage: terse-voice.py check --kind comment|description|pr|commit < draft", err)

    def test_a_call_without_kind_or_command_is_usage(self):
        cwd, claude = repo(self), claude_dir(self)
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        for args in (["check"], ["check", "--kind"], ["check", "--kind", "comment", "extra"], [], ["nope"]):
            proc = subprocess.run([sys.executable, str(SCRIPT)] + args, input=b"x", capture_output=True,
                                  cwd=str(cwd), env=env_for(home.name, claude))
            self.assertEqual((proc.returncode, proc.stdout), (64, b""), args)
            self.assertIn(b"usage: terse-voice.py check --kind", proc.stderr, args)

    def test_output_cut_short_is_no_traceback(self):
        text = "done — in QA, we leverage a robust and seamless fix, make sure it ships asap"
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        proc = subprocess.Popen([sys.executable, str(SCRIPT), "check", "--kind", "comment"],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                cwd=str(repo(self)), env=env_for(home.name, claude_dir(self)))
        proc.stdin.write(text.encode("utf-8"))
        proc.stdin.close()
        proc.stdout.readline()
        proc.stdout.close()
        err = proc.stderr.read()
        proc.stderr.close()
        proc.wait()
        self.assertNotIn(b"Traceback", err)


class TestCleanTextsPass(CheckTextCase):
    def test_clean_texts_pass(self):
        for kind, text in (
            ("comment", "@sam the metadata is done and in QA. Could you check the open questions?"),
            ("description", "Follow-up to PROJ-1.\n- retry policy: waits on the hub\n- docs: done"),
            ("pr", "[PROJ-1](https://example.atlassian.net/browse/PROJ-1)\n\n"
                   "Adds a metadata endpoint. Callers see a list of stakes."),
            ("commit", "feat(#101): add the metadata endpoint\n\nA retried grant can award twice."),
        ):
            self.assertEqual(self.problems(kind, text), [], kind)


class TestLimits(CheckTextCase):
    def test_comment_and_description_limits(self):
        for kind, limit in (("comment", 90), ("description", 120)):
            self.assertEqual(self.problems(kind, words(limit)), [], kind)
            over = self.problems(kind, words(limit + 1))
            self.assertEqual(len(over), 1, kind)
            self.assertIn("max", over[0])

    def test_code_links_and_mentions_are_not_counted(self):
        text = "```\n" + words(200) + "\n```\n`" + words(50) + "` https://example.com/word @sam Jones short"
        self.assertEqual(self.problems("comment", text), [])


class TestCommentShape(CheckTextCase):
    def test_structures_are_named(self):
        for want, text in (
            ("headings", "## Status\nDone"),
            ("table", "| a | b |\n| --- | --- |\n| 1 | 2 |"),
            ("bold section", "**What happened:** it broke"),
            ("6 bullets", "- a\n- b\n- c\n- d\n- e\n- f"),
        ):
            self.assertHas(self.problems("comment", text), want)

    def test_five_bullets_pass(self):
        self.assertEqual(self.problems("comment", "- a\n- b\n- c\n- d\n- e"), [])


class TestDashAndAITells(CheckTextCase):
    def test_dashes(self):
        self.assertHas(self.problems("comment", "done — in QA"), "dash")
        self.assertHas(self.problems("comment", "done – in QA"), "dash")
        self.assertHasNot(self.problems("comment", "1–2 is fine"), "dash")

    def test_the_dash_message_is_go_s(self):
        self.assertEqual(self.problems("comment", "done — in QA"),
                         ["em/en dash used as punctuation; use a comma, colon or full stop"])

    def test_stock_phrasing(self):
        for s in ("It's worth noting that it works", "We leverage the hub", "A robust fix", "Hope this helps",
                  "Co-Authored-By: someone"):
            self.assertHas(self.problems("comment", s), "stock AI phrasing")

    def test_the_tells_are_listed_sorted_once(self):
        self.assertEqual(self.problems("comment", "A robust fix, and robust again. Hope this helps"),
                         ["stock AI phrasing: hope this helps, robust"])

    def test_words_that_merely_contain_a_tell(self):
        self.assertHasNot(self.problems("comment", "the robustness test and a self-leveraged x"),
                          "stock AI phrasing")

    def test_code_is_stripped(self):
        self.assertHasNot(self.problems("comment", "use `robust` here"), "stock AI phrasing")


class TestOrderWords(CheckTextCase):
    def test_comments_and_descriptions(self):
        for kind in ("comment", "description"):
            self.assertHas(self.problems(kind, "@sam make sure it ships asap"),
                           "sounds like an order (asap, make sure)")

    def test_not_pr_or_commit(self):
        for kind in ("pr", "commit"):
            self.assertHasNot(self.problems(kind, "feat: make sure it ships"), "order")

    def test_a_polite_ask(self):
        self.assertEqual(self.problems("comment", "could you check this?"), [])


class TestHTMLAndADF(CheckTextCase):
    def test_html(self):
        self.assertHas(self.problems("comment", "<h2>Status</h2><p>done</p>"), "headings")
        self.assertHas(self.problems("comment", "<p><strong>What happened:</strong></p><p>x</p>"), "bold section")
        self.assertEqual(self.problems("comment", '<p>a&amp;b <span data-type="mention">@Some One</span></p>'), [])

    def test_adf(self):
        adf = ('{"type":"doc","content":[{"type":"heading","content":[{"type":"text","text":"Status"}]},'
               '{"type":"paragraph","content":[{"type":"mention","attrs":{"text":"@Some One"}},'
               '{"type":"text","text":" ' + words(100) + '"}]}]}')
        p = self.problems("comment", adf)
        self.assertHas(p, "headings")
        self.assertHas(p, "words, max 90")
        self.assertEqual(self.problems(
            "comment", '{"type":"doc","content":[{"type":"paragraph","content":[{"type":"text","text":"done"}]}]}'),
            [])

    def test_broken_json_is_text(self):
        self.assertEqual(self.problems("comment", '{"not":"json'), [])


if __name__ == "__main__":
    unittest.main()
