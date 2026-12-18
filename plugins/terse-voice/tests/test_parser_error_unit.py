"""An exception inside the parser that is not a parse error: no known command causes one, so it is faked."""
from __future__ import annotations

import io
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from voicelib import cli, reader  # noqa: E402
from tests.support import claude_dir, temp_dir  # noqa: E402


class TestAnExceptionInTheParser(unittest.TestCase):
    def test_it_is_one_line_and_exit_1(self):
        payload = {"tool_name": "Bash", "tool_input": {"command": "git commit -m x"},
                   "cwd": str(temp_dir(self)), "session_id": "s1"}
        out, err = io.StringIO(), io.StringIO()
        env = {"CLAUDE_CONFIG_DIR": str(claude_dir(self)), "HOME": str(temp_dir(self))}
        with mock.patch.object(reader, "parse_source", side_effect=RecursionError("maximum recursion depth")):
            code = cli.main(["hook"], io.StringIO(json.dumps(payload)), out, err, env)
        self.assertEqual(code, 1)
        self.assertEqual(out.getvalue(), "")
        self.assertEqual(len(err.getvalue().splitlines()), 1)
        self.assertTrue(err.getvalue().startswith("terse-voice: "), err.getvalue())


if __name__ == "__main__":
    unittest.main()
