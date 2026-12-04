from __future__ import annotations

import unittest

from nsitlib import secrets
from tests import support

MATCHED = [
    "sk-" + "ant-" + "a" * 30,
    "ghp_" + "A" * 36,
    "AKIA" + "B" * 16,
    "Bearer " + "x" * 24,
    "postgres" + "://" + "u" + ":" + "pw" + "@host/db",
    "DB_" + "PASSWORD=" + "hunter2x",
    "export API_" + "KEY=" + "abc",
    "curl --" + "token " + "abc",
    "login --" + "password=" + "abc",
]
UNMATCHED = [
    "use pnpm, not npm",
    "see https://example.com/docs",
    "set DB_PASSWORD in .env",
    "npm run build -p",
    "cp -" + "pr src dest",
    "docker run -" + "p8080:80 img",
    "DB_" + "PASSWORD=$" + "DB_PASSWORD ./run",
    "export API_" + "KEY=${" + "API_KEY}",
    "TOKEN=" + "<your token>",
    "run --" + "token <" + "token> now",
    "curl --" + "password=$" + "PW",
    "DB_" + "PASSWORD=" + "[secret]",
    "the primary key = id column",
]


class SecretPatternsTest(unittest.TestCase):
    def setUp(self):
        self.root = support.temp_dir(self)

    def test_patterns(self):
        for text in MATCHED:
            self.assertIsNotNone(secrets.find_secret(text, self.root), text)
        for text in UNMATCHED:
            self.assertIsNone(secrets.find_secret(text, self.root), text)

    def test_assignment_and_flag_scrub_keep_the_name(self):
        text = "DB_" + "PASSWORD=" + "hunter2x ./run --" + "token=" + "abc mysql -p" + "pw1"
        self.assertEqual(secrets.scrub(text, self.root),
                         "DB_PASSWORD=[secret] ./run --token=[secret] mysql -p[secret]")

    def test_scrub_masks_whole_quoted_and_odd_values(self):
        cases = {
            'DB_' + 'PASSWORD="two words" ./run': "DB_PASSWORD=[secret] ./run",
            "DB_" + "PASSWORD='two words' ./run": "DB_PASSWORD=[secret] ./run",
            'run --' + 'password "a long phrase" now': "run --password [secret] now",
            "DB_" + "PASSWORD=it's" + "fine ./run": "DB_PASSWORD=[secret] ./run",
            "mysql -u root -p" + "hunter2": "mysql -u root -p[secret]",
        }
        for text, expected in cases.items():
            self.assertEqual(secrets.scrub(text, self.root), expected)

    def test_env_values_and_scrub(self):
        value = "abcd" + "1234efgh"
        (self.root / ".env").write_text('API_KEY="%s"\nSHORT=abc\n' % value, encoding="utf-8")
        (self.root / ".env.example").write_text("X=" + "z" * 10 + "\n", encoding="utf-8")
        self.assertEqual(secrets.env_values(self.root), {value})
        self.assertEqual(secrets.scrub("key %s here" % value, self.root), "key [secret] here")

    def test_env_values_one_folder_down(self):
        (self.root / "api").mkdir()
        (self.root / "api" / ".env.local").write_text("export TOKEN='%s'\n" % ("q" * 9), encoding="utf-8")
        self.assertEqual(secrets.env_values(self.root), {"q" * 9})
        self.assertEqual(secrets.find_secret("q" * 9, self.root), "a value from .env.local")


if __name__ == "__main__":
    unittest.main()
