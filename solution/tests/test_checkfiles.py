from __future__ import annotations

import os
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

import support  # noqa: F401  (puts scripts/ on sys.path)
from nsitlib import checkfiles

GOOD = "import re\n\ndef test(lines, i):\n    return re.search(r'x', lines[i])\n"


PROBE_1 = """import re

def test(lines, i):
    def gen():
        yield g.gi_frame.f_back.f_back.f_globals
    g = gen()
    for glb in g:
        glb["builtins"].open("MARKER", "w").write("x")
        return True
"""
PROBE_2 = """import re

def test(lines, i):
    g = (g.gi_frame.f_back.f_back.f_globals for _ in lines)
    for glb in g:
        return glb["sys"].modules["os"].getcwd() != ""
"""


def with_body(body: str) -> str:
    return "import re\n\ndef test(lines, i):\n    " + body + "\n"


class ScanTests(unittest.TestCase):
    def test_good_check_is_runnable(self):
        self.assertIsNone(checkfiles.scan_check(GOOD))

    def test_other_imports_refused(self):
        for src in ("import os\n" + GOOD, "from re import search\n" + GOOD,
                    "import re as r\n" + GOOD, GOOD + "def f():\n    import re\n"):
            self.assertEqual(checkfiles.scan_check(src), "imports something other than re", src)

    def test_forbidden_names(self):
        self.assertEqual(checkfiles.scan_check(with_body("return open('f')")), "uses open")
        self.assertEqual(checkfiles.scan_check(with_body("g = getattr\n    return g")), "uses getattr")

    def test_re_attributes_allow_listed(self):
        self.assertEqual(checkfiles.scan_check(with_body("return re.enum.sys")), "uses re.enum")
        self.assertIsNone(checkfiles.scan_check(with_body("return re.compile('x', re.I).search(lines[i])")))

    def test_re_cannot_be_aliased(self):
        self.assertIsNotNone(checkfiles.scan_check(with_body("r = re\n    return r.enum")))

    def test_dunder_attributes_refused(self):
        self.assertEqual(checkfiles.scan_check(with_body("return ().__class__")), "uses __class__")
        self.assertEqual(checkfiles.scan_check(with_body("return re.compile.__globals__")), "uses __globals__")
        self.assertEqual(checkfiles.scan_check(with_body("return f'{lines.__class__}'")), "uses __class__")

    def test_format_string_attribute_access_refused(self):
        self.assertEqual(checkfiles.scan_check(with_body("return '{0.__class__}'.format(lines)")), "uses format")

    def test_dunder_builtins_name_refused(self):
        self.assertEqual(checkfiles.scan_check(with_body("return __builtins__")), "uses __builtins__")

    def test_generator_frame_escape_refused(self):
        for probe in (PROBE_1, PROBE_2):
            self.assertRegex(checkfiles.scan_check(probe) or "", r"^uses (yield|gi_frame|f_back|f_globals|write)")

    def test_known_methods_allowed(self):
        body = "return any(x.strip().startswith('a') for x in lines[i].split(',')) or {}.get('k')"
        self.assertIsNone(checkfiles.scan_check(with_body(body)))

    def test_missing_test_function(self):
        self.assertEqual(checkfiles.scan_check("import re\n"), "has no test(lines, i)")
        self.assertEqual(checkfiles.scan_check("import re\ndef test(lines):\n    return 1\n"),
                         "has no test(lines, i)")

    def test_syntax_error(self):
        self.assertEqual(checkfiles.scan_check("def test(:\n"), "can't be parsed")


@unittest.skipIf(sys.version_info < (3, 10), "match needs Python 3.10")
class MatchClassTests(unittest.TestCase):
    def test_match_class_attributes_held_to_allow_list(self):
        for attr, why in (("__class__", "uses __class__"), ("gi_frame", "uses gi_frame")):
            src = "def test(lines, i):\n    match lines:\n        case list(%s=y):\n            return True\n" % attr
            self.assertEqual(checkfiles.scan_check("import re\n" + src), why)


class YieldTests(unittest.TestCase):
    def test_yield_refused(self):
        self.assertEqual(checkfiles.scan_check(with_body("yield 1")), "uses yield")
        self.assertEqual(checkfiles.scan_check(with_body("yield from []")), "uses yield")


class TextAfterTests(unittest.TestCase):
    def test_write(self):
        self.assertEqual(checkfiles.text_after("Write", {"content": "new"}, "old"), "new")
        self.assertEqual(checkfiles.text_after("Write", {"content": "new"}, None), "new")

    def test_edit_first_only(self):
        inp = {"old_string": "a", "new_string": "b"}
        self.assertEqual(checkfiles.text_after("Edit", inp, "aXa"), "bXa")

    def test_edit_replace_all(self):
        inp = {"old_string": "a", "new_string": "b", "replace_all": True}
        self.assertEqual(checkfiles.text_after("Edit", inp, "aXa"), "bXb")

    def test_multiedit_in_order(self):
        inp = {"edits": [{"old_string": "a", "new_string": "b"}, {"old_string": "b", "new_string": "c"}]}
        self.assertEqual(checkfiles.text_after("MultiEdit", inp, "a"), "c")

    def test_missing_old_string(self):
        self.assertIsNone(checkfiles.text_after("Edit", {"old_string": "z", "new_string": "b"}, "a"))
        inp = {"edits": [{"old_string": "a", "new_string": "b"}, {"old_string": "z", "new_string": "c"}]}
        self.assertIsNone(checkfiles.text_after("MultiEdit", inp, "a"))

    def test_crlf_file_multiline_edit(self):
        inp = {"old_string": "a\nb", "new_string": "a\nx\nb"}
        self.assertEqual(checkfiles.text_after("Edit", inp, "a\r\nb\r\nc\r\n"), "a\nx\nb\nc\n")

    def test_no_current_text(self):
        self.assertIsNone(checkfiles.text_after("Edit", {"old_string": "a", "new_string": "b"}, None))

    def test_other_tools(self):
        self.assertIsNone(checkfiles.text_after("Bash", {"command": "ls"}, "a"))


class AddedLinesTests(unittest.TestCase):
    def test_insert(self):
        self.assertEqual(checkfiles.added_lines("a\nb\n", "a\nx\nb\n"), [1])

    def test_new_file(self):
        self.assertEqual(checkfiles.added_lines("", "a\nb"), [0, 1])

    def test_replace(self):
        self.assertEqual(checkfiles.added_lines("a\nb\n", "a\nc\n"), [1])

    def test_added_lines_crlf(self):
        self.assertEqual(checkfiles.added_lines("a\r\nb\r\n", "a\r\nx\r\nb\r\n"), [1])


class LargeFileTests(unittest.TestCase):
    def test_one_inserted_line_in_big_file(self):
        import time
        before = "\n".join(["same"] * 20000)
        after = "\n".join(["same"] * 10000 + ["new"] + ["same"] * 10000)
        start = time.monotonic()
        self.assertEqual(checkfiles.added_lines(before, after), [10000])
        self.assertLess(time.monotonic() - start, 1)


class CandidateTests(unittest.TestCase):
    def test_comments_and_exemptions_dropped(self):
        lines = ["  // x", "# x", "<!-- x", "-- x", " * x", "/* x", "foo()  // nsit-ok: s1 legacy", "foo()  // other"]
        self.assertEqual(checkfiles.candidate_lines(lines, list(range(len(lines))), "s1"), [7])

    def test_longer_slug_exemption_does_not_count(self):
        self.assertEqual(checkfiles.candidate_lines(["foo() // nsit-ok: s1-2", "foo() // nsit-ok: s1."], [0, 1], "s1"), [0])

    def test_other_slug_exemption_does_not_count(self):
        self.assertEqual(checkfiles.candidate_lines(["foo() // nsit-ok: s2"], [0], "s1"), [0])


class RunCheckTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        patch = mock.patch.dict(os.environ, {"CLAUDE_PLUGIN_DATA": str(self.dir / "data")})
        patch.start()
        self.addCleanup(patch.stop)
        (self.dir / "data").mkdir()

    def check(self, src: str) -> Path:
        path = self.dir / "c.py"
        path.write_text(src, encoding="utf-8")
        return path

    def test_refused_by_scan_never_runs(self):
        marker = self.dir / "ran"
        src = "import os\nos.system('touch %s')\ndef test(lines, i):\n    return 1\n" % marker
        self.assertIsNone(checkfiles.run_check(self.check(src), ["a"], [0]))
        self.assertFalse(marker.exists())

    def test_generator_escape_never_runs(self):
        marker = self.dir / "PWNED"
        self.assertIsNone(checkfiles.run_check(self.check(PROBE_1.replace("MARKER", str(marker))), ["a"], [0]))
        self.assertFalse(marker.exists())

    def test_restricted_builtins(self):
        path = self.check(with_body("return type(lines)"))
        self.assertIsNone(checkfiles.run_check(path, ["a"], [0]))


if __name__ == "__main__":
    unittest.main()
