from __future__ import annotations

import os
import time
import unittest

from tests.support import make_project, run_hook, temp_dir

DAY = 24 * 60 * 60


class PruneSessionsTest(unittest.TestCase):
    def test_prune_old_sessions(self):
        project = make_project(self, {"a.txt": "x"})
        data = temp_dir(self)
        sessions = data / "sessions"
        sessions.mkdir()
        old, new = sessions / "old.json", sessions / "new.json"
        old.write_text("{}")
        new.write_text("{}")
        now = time.time()
        os.utime(str(old), (now - 8 * DAY, now - 8 * DAY))
        os.utime(str(new), (now - 1 * DAY, now - 1 * DAY))

        code, out, _ = run_hook("SessionStart", {"session_id": "s1"}, project, data)

        self.assertEqual(code, 0)
        self.assertFalse(old.exists())
        self.assertTrue(new.exists())


class FingerprintTest(unittest.TestCase):
    def test_fingerprint_key_composition(self):
        from nsitlib.state import fingerprint
        self.assertEqual(fingerprint("cd web && npm install x"), "npm install")
        self.assertEqual(fingerprint("CI=1 npm test -- --watch"), "npm test")
        self.assertEqual(fingerprint("cd web"), "cd web")
        self.assertEqual(fingerprint("bun run test -- money"), "bun run test")
        self.assertEqual(fingerprint("python3 -m unittest discover"), "python3 -m unittest")
        self.assertEqual(fingerprint("cargo run --release"), "cargo run")
        self.assertEqual(fingerprint(""), "")


if __name__ == "__main__":
    unittest.main()
