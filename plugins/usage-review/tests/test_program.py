from __future__ import annotations

import unittest

import tests.support  # noqa: F401  (puts scripts/ on the path)
from usagelib.transcript import program

# Unit: a hook's key is built from this, and a count can't show which word was dropped.
PAIRS = [
    ("/nix/store/abc-wf/bin/wf hook pre-bash", "wf hook pre-bash"),
    ('python3 "${CLAUDE_PLUGIN_ROOT}/hooks/pretooluse.py"', "python3 pretooluse.py"),
    ("'/Users/u/.claude/hooks/x/prompt.sh'", "prompt.sh"),
    ("/nix/store/x-check-gh-names/bin/check-gh-names", "check-gh-names"),
    ('command -v python3 >/dev/null 2>&1 || exit 0; python3 "${CLAUDE_PLUGIN_ROOT}/hooks/nsit.py" PostToolUse',
     "command -v python3 || exit 0; python3 nsit.py PostToolUse"),
    ("lint > /tmp/out 2> /dev/null < in >>log", "lint"),
    ('echo ">" x', "echo > x"),
]


class ProgramTest(unittest.TestCase):
    def test_a_command_is_reduced_to_its_program_and_arguments(self):
        for command, want in PAIRS:
            self.assertEqual(program(command), want, command)


if __name__ == "__main__":
    unittest.main()
