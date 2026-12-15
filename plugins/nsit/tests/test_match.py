from __future__ import annotations

import os
import unittest

import support
from nsitlib import match


class PathGlobTests(unittest.TestCase):
    def test_double_star(self):
        self.assertTrue(match.path_matches(["src/checkout/**"], "src/checkout/a/b.ts"))
        self.assertFalse(match.path_matches(["src/checkout/**"], "src/checkouts/x.ts"))
        self.assertTrue(match.path_matches(["**/*.sql"], "m.sql"))
        self.assertTrue(match.path_matches(["**/*.sql"], "db/m/1.sql"))

    def test_single_star_stays_in_segment(self):
        self.assertFalse(match.path_matches(["src/*.ts"], "src/a/b.ts"))
        self.assertTrue(match.path_matches(["src/*.ts"], "src/a.ts"))

    def test_brace_alternation(self):
        self.assertTrue(match.path_matches(["src/**/*.{ts,tsx}"], "src/a/b.tsx"))
        self.assertFalse(match.path_matches(["src/**/*.{ts,tsx}"], "src/a/b.js"))


class CommandTests(unittest.TestCase):
    def test_compound_and_env_prefix(self):
        self.assertTrue(match.command_matches(["npm install*"], "cd web && npm install left-pad"))
        self.assertTrue(match.command_matches(["npm test*"], "CI=1 npm test -- --watch=false"))
        self.assertTrue(match.command_matches(["npm test*"], "npm test | tee out.log"))
        self.assertFalse(match.command_matches(["npm test*"], "echo 'npm test'"))

    def test_quotes_hide_separators(self):
        self.assertEqual(match.command_segments('echo "a && b" ; ls'), ['echo "a && b"', "ls"])
        self.assertEqual(match.command_segments('echo "a \\" && b"'), ['echo "a \\" && b"'])
        self.assertEqual(match.command_segments("A=1 B='x y' make\nls"), ["make", "ls"])

    def test_cd_segment_kept(self):
        self.assertEqual(match.command_segments("cd web && npm i"), ["cd web", "npm i"])


class RelToRootTests(unittest.TestCase):
    def test_rel_to_root_symlink_and_outside(self):
        root = support.temp_dir(self)
        (root / "a").mkdir()
        (root / "a" / "b.py").write_text("x")
        link = support.temp_dir(self) / "link"
        os.symlink(str(root), str(link))
        self.assertEqual(match.rel_to_root(str(link / "a" / "b.py"), root), "a/b.py")
        self.assertEqual(match.rel_to_root("a/b.py", link), "a/b.py")
        self.assertIsNone(match.rel_to_root("/etc/hosts", root))
        self.assertIsNone(match.rel_to_root("~/.zshrc", root))
        self.assertIsNone(match.rel_to_root(str(root), root))

    def test_edited_path(self):
        root = support.temp_dir(self)
        self.assertEqual(match.edited_path("Edit", {"file_path": str(root / "x.py")}, root), "x.py")
        self.assertEqual(match.edited_path("NotebookEdit", {"notebook_path": str(root / "n.ipynb")}, root), "n.ipynb")
        self.assertIsNone(match.edited_path("Bash", {"command": "ls"}, root))


class BashWrittenPathsTests(unittest.TestCase):
    def test_bash_written_paths(self):
        root = support.temp_dir(self)
        rows = [
            ("printf 'x' >> src/checkout/page.py", ["src/checkout/page.py"]),
            ("echo hi > /dev/null", []),
            ("cd src && sed -i '' 's/a/b/' checkout/page.py", ["src/checkout/page.py"]),
            ("sed -i.bak 's/a/b/' src/a.py", ["src/a.py"]),
            ("sed -i -e 's/a/b/' src/a.py", ["src/a.py"]),
            ("sed -n 's/a/b/p' src/a.py", []),
            ("perl -pi -e 's/a/b/' src/a.py", ["src/a.py"]),
            ("cat src/checkout/page.py", []),
            ("grep -r total src/checkout", []),
            ("rm -f src/checkout/page.py", ["src/checkout/page.py"]),
            ("sudo /bin/rm src/a.py", ["src/a.py"]),
            ("cmd 2>err.log", ["err.log"]),
            ("cmd 2>&1", []),
            ("echo x >| src/checkout/page.py", ["src/checkout/page.py"]),
            ("echo a || echo b > out.txt", ["out.txt"]),
            ("cmd &> all.log", ["all.log"]),
            ("cmd 1>out.log", ["out.log"]),
            ("cp src/a.py src/b.py", ["src/b.py"]),
            ("echo x | tee -a src/checkout/log.txt", ["src/checkout/log.txt"]),
            ("chmod 644 src/a.py", ["src/a.py"]),
            ("truncate -s 0 src/a.py", ["src/a.py"]),
            ("mv src/a.py src/b.py", ["src/a.py", "src/b.py"]),
            ("git mv src/a.py src/b.py", ["src/a.py", "src/b.py"]),
            ("echo 'unterminated >> src/a.py", []),
        ]
        for command, expected in rows:
            with self.subTest(command=command):
                self.assertEqual(match.bash_written_paths(command, root), expected)

    def test_cd_starts_from_the_payload_cwd(self):
        root = support.temp_dir(self)
        self.assertEqual(match.bash_written_paths("touch a.py", root, root / "src"), ["src/a.py"])
        self.assertEqual(match.bash_written_paths("cd .. && touch a.py", root, root / "src"), ["a.py"])


if __name__ == "__main__":
    unittest.main()
