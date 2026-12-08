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
    "db_" + "password=" + "hunter2x",  # lowercase too, when the value has letters and digits
    "export API_" + "KEY=" + "abc" + "12345xyz",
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
    "AUTH_" + "MODE=" + "mock",
    "SKIP_" + "PASSWORD_CHECK=" + "1",
    "author=" + "franko",
    "primary_" + "key=" + "id",
    "monkey=" + "banana",
    "API_" + "KEY=" + "abc",
    "TIMEOUT_" + "TOKEN=" + "123456789",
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

    def test_scrub_keeps_the_broad_assignment_match(self):
        self.assertEqual(secrets.scrub("db_" + "password=" + "abc ./run", self.root),
                         "db_password=[secret] ./run")

    def test_scrub_masks_curl_ssh_and_secret_set_credentials(self):
        cases = {
            "curl -u admin:" + "pw1 x": "curl -u [secret] x",
            "curl --user 'admin:" + "pw 1' x": "curl --user [secret] x",
            'curl -H "X-Api-' + 'Key: abc1" x': 'curl -H "X-Api-Key: [secret]" x',
            "curl --header Cookie:" + "sid=abc1 x": "curl --header Cookie:[secret] x",
            'curl -H "Accept: text/plain" x': 'curl -H "Accept: text/plain" x',
            "sshpass -p " + "pw1 ssh host": "sshpass -p [secret] ssh host",
            "gh secret set FOO --body " + "val1": "gh secret set FOO --body [secret]",
            "vault kv put secret/x --value=" + "val1": "vault kv put secret/x --value=[secret]",
            "curl --data " + "a=1 x": "curl --data a=1 x",
        }
        for text, expected in cases.items():
            self.assertEqual(secrets.scrub(text, self.root), expected)

    def test_env_value_inline_comment_dropped(self):
        value = "abcd" + "1234efgh"
        (self.root / ".env").write_text("A=%s  # live key\nB='%s' # quoted\n" % (value, value + "Q"),
                                        encoding="utf-8")
        self.assertEqual(secrets.env_values(self.root), {value, value + "Q"})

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
