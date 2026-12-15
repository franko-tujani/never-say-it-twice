from __future__ import annotations

import shutil
import unittest

from tests.support import SCRIPTS, make_project, run_hook, temp_dir


class FailOpenTest(unittest.TestCase):
    def setUp(self):
        self.project = make_project(self, {"a.txt": "x"}, git=False)
        self.data = temp_dir(self)

    def test_unknown_event_is_silent(self):
        self.assertEqual(run_hook("Nope", {}, self.project, self.data), (0, None, ""))

    def test_handler_exception_logs_and_is_silent(self):
        code, out, _ = run_hook("PreToolUse", {}, self.project, self.data,
                                env={"NSIT_TEST_RAISE": "PreToolUse"})
        self.assertEqual((code, out), (0, None))
        log = self.data / "errors.log"
        self.assertTrue(log.exists())
        self.assertIn("PreToolUse", log.read_text())

    def test_stop_fails_open(self):
        payload = {"session_id": "s1", "hook_event_name": "Stop", "cwd": str(self.project),
                   "stop_hook_active": False, "last_assistant_message": "Done."}
        code, out, _ = run_hook("Stop", payload, self.project, self.data, env={"NSIT_TEST_RAISE": "Stop"})
        self.assertEqual((code, out), (0, None))

    def test_garbage_stdin_is_silent(self):
        code, out, _ = run_hook("PreToolUse", {}, self.project, self.data, stdin="not json")
        self.assertEqual((code, out), (0, None))
        self.assertFalse((self.data / "errors.log").exists())

    def test_import_error_logs_and_is_silent(self):
        scripts = temp_dir(self) / "scripts"
        shutil.copytree(str(SCRIPTS), str(scripts), ignore=shutil.ignore_patterns("__pycache__"))
        (scripts / "nsitlib" / "events.py").write_text("def broken(:\n")
        code, out, err = run_hook("PreToolUse", {}, self.project, self.data,
                                  script=scripts / "nsit.py")
        self.assertEqual((code, out, err), (0, None, ""))
        self.assertIn("SyntaxError", (self.data / "errors.log").read_text())


if __name__ == "__main__":
    unittest.main()
