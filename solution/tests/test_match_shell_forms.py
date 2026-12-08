from __future__ import annotations

import sys
import unittest
from pathlib import Path

import support
from nsitlib import match

ROOT = Path("/project")


def written(command):
    return match.bash_written_paths(command, ROOT, ROOT)


class HeredocTests(unittest.TestCase):
    def test_body_lines_are_not_commands(self):
        self.assertFalse(match.command_matches(["npm test*"], "cat <<EOF > README.md\nnpm test\nEOF"))
        self.assertFalse(match.command_matches(
            ["npm test*"], "git commit -F - <<'EOF'\nfix: flaky suite\n\nnpm test passes again\nEOF"))
        self.assertFalse(match.command_matches(["git push*"], "cat <<-END\n\tgit push is next\n\tEND"))

    def test_commands_around_a_heredoc_still_count(self):
        self.assertTrue(match.command_matches(["npm test*"], "cat <<EOF > notes.md\nhello\nEOF\nnpm test"))
        self.assertTrue(match.command_matches(["git commit*"], "git commit -F - <<EOF\nmessage\nEOF"))

    def test_body_lines_write_nothing(self):
        self.assertEqual(written("cat <<EOF > notes.md\nrm src/checkout/a.ts\nEOF"), ["notes.md"])


class WrapperTests(unittest.TestCase):
    def test_run_glob_sees_through_wrappers(self):
        for command in ["# don't wait for it\nnpm test", "npm  test", "env CI=1 npm test", "command npm test",
                        "time npm test", "(npm test)", "{ npm test; }", "timeout 60 npm test",
                        "if true; then npm test; fi", "nohup npm test &", "sudo -H npm test",
                        "/usr/local/bin/npm test", 'bash -c "npm test"', "sh -c 'cd web && npm test'"]:
            self.assertTrue(match.command_matches(["npm test*"], command), command)

    def test_mentions_are_still_not_runs(self):
        for command in ['echo "npm test"', 'grep "npm test" README.md', "git commit -m 'npm test is green'"]:
            self.assertFalse(match.command_matches(["npm test*"], command), command)

    def test_git_global_options(self):
        self.assertTrue(match.command_matches(["git commit*"], "git -C web commit -m x"))
        self.assertTrue(match.command_matches(["git commit*"], "git -c user.name=x commit -m x"))
        self.assertFalse(match.command_matches(["git commit*"], "git -C web status"))

    def test_segments_keep_their_plain_form(self):
        self.assertEqual(match.command_segments("cd web && npm i"), ["cd web", "npm i"])
        self.assertEqual(match.command_segments("A=1 B='x y' make\nls"), ["make", "ls"])


class WrittenPathTests(unittest.TestCase):
    def test_write_forms(self):
        for command in ["> src/a.ts", "true && > src/a.ts", "if true; then rm src/a.ts; fi",
                        "for f in 1; do rm src/a.ts; done", "env rm src/a.ts", "command rm src/a.ts",
                        "time rm src/a.ts", "git rm src/a.ts", "git rm -f --cached src/a.ts",
                        "echo x \\\n> src/a.ts", 'bash -c "echo x > src/a.ts"']:
            self.assertEqual(written(command), ["src/a.ts"], command)
        self.assertEqual(written("git mv src/a.ts src/z.ts"), ["src/a.ts", "src/z.ts"])

    def test_copy_writes_only_its_destination(self):
        self.assertEqual(written("cp src/checkout/a.ts backup.ts"), ["backup.ts"])
        self.assertEqual(written("cp -r src/checkout copy"), ["copy"])
        self.assertEqual(written("ln -s src/checkout/a.ts link"), ["link"])
        self.assertEqual(written("install -m 644 a.conf etc/a.conf"), ["etc/a.conf"])
        self.assertEqual(written("cp new.ts src/checkout/a.ts"), ["src/checkout/a.ts"])
        self.assertEqual(written("mv src/a.ts b.ts"), ["src/a.ts", "b.ts"])


class PathGlobFormTests(unittest.TestCase):
    def test_a_folder_freezes_what_is_under_it(self):
        for glob in ["src/checkout", "src/checkout/", "./src/checkout/**", "/src/checkout/**", "./src/checkout"]:
            self.assertTrue(match.path_matches([glob], "src/checkout/a.ts"), glob)
            self.assertFalse(match.path_matches([glob], "src/checkout-v2/a.ts"), glob)

    def test_a_file_glob_stays_exact(self):
        self.assertTrue(match.path_matches(["src/a.ts"], "src/a.ts"))
        self.assertFalse(match.path_matches(["src/a.ts"], "src/a.tsx"))
        self.assertFalse(match.path_matches(["src/*.ts"], "src/a/b.ts"))

    @unittest.skipUnless(sys.platform == "darwin", "the default macOS disk ignores letter case")
    def test_letter_case_on_macos(self):
        self.assertTrue(match.path_matches(["src/checkout/**"], "SRC/Checkout/a.ts"))


if __name__ == "__main__":
    unittest.main()
