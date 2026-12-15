from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional, Union

import tests.support  # noqa: F401  (puts scripts/ on the path)
from usagelib.transcript import PROMPT, REFUSAL, TOOL_CALL, read_transcript

# Unit: the command's counts can't show which of these shapes was misread.
START = datetime.min.replace(tzinfo=timezone.utc)
WINDOW = datetime(2026, 11, 30, tzinfo=timezone.utc)


def tool_use_line(ts: Optional[str]) -> str:
    """An assistant Bash tool_use; ts is the raw JSON value of timestamp, None for no timestamp key."""
    stamp = "" if ts is None else '"timestamp": %s, ' % ts
    return ('{"type": "assistant", "sessionId": "s1", %s"cwd": "/Users/u/p/app", "message": {"role": "assistant", '
            '"content": [{"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "ls"}}]}}' % stamp)


def user(sec: int, content: str, extra: str = "") -> str:
    return ('{"type":"user","sessionId":"s","timestamp":"2026-12-01T10:00:%02dZ",'
            '"message":{"role":"user","content":%s}%s}' % (sec, content, extra))


class TranscriptShapesTest(unittest.TestCase):
    def write(self, lines: List[Union[str, bytes]]) -> Path:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "s.jsonl"
        path.write_bytes(b"".join((l if isinstance(l, bytes) else l.encode("utf-8")) + b"\n" for l in lines))
        return path

    def test_a_two_megabyte_line(self):
        path = self.write([
            user(0, '"' + "x" * (2 << 20) + '"'),
            '{"type":"assistant","sessionId":"s","timestamp":"2026-12-01T10:00:01Z","message":{"role":"assistant",'
            '"content":[{"type":"tool_use","id":"a","name":"Bash","input":{}}]}}'])
        recs, bad = read_transcript(path, START)
        self.assertEqual((bad, [r.kind for r in recs].count(TOOL_CALL)), (0, 1))

    def test_shapes_that_count_as_unread(self):
        path = self.write([
            user(0, '"plain"', ',"permissionDecision":{"decision":"reject","source":"hook"}'),
            '{"type":"assistant","sessionId":"s","timestamp":"2026-12-01T10:00:01Z","message":{"role":"assistant",'
            '"content":7}}',
            '{"type":"assistant","sessionId":"s","timestamp":"2026-12-01T10:00:02Z","message":{"role":"assistant",'
            '"content":[{"type":"tool_use","id":"k","name":"Skill","input":{"name":"standup"}}]}}'])
        recs, bad = read_transcript(path, START)
        self.assertEqual((bad, [(r.kind, r.tool) for r in recs]), (3, [(TOOL_CALL, "Skill")]))

    def test_what_a_hook_printed_is_no_run(self):
        path = self.write([
            '{"type":"attachment","sessionId":"s","timestamp":"2026-12-01T10:00:00Z","attachment":{"type":'
            '"hook_additional_context","hookName":"SessionStart:startup","hookEvent":"SessionStart","content":["x"]}}',
            '{"type":"attachment","sessionId":"s","timestamp":"2026-12-01T10:00:01Z","attachment":{"type":'
            '"hook_system_message","hookName":"Stop","hookEvent":"Stop","content":"x"}}'])
        self.assertEqual(read_transcript(path, START), ([], 0))

    def test_a_refusal_is_read_from_its_text(self):
        def result(sec: int, tool_use: str, fields: str, extra: str = "") -> str:
            return user(sec, '[{"type":"tool_result","tool_use_id":"%s",%s}]' % (tool_use, fields), extra)
        marked = ',"permissionDecision":{"decision":"reject","source":"hook"}'
        path = self.write([
            result(0, "a", '"is_error":true,"content":[{"type":"text","text":"PreToolUse:Bash hook error: '
                           '[/nix/store/abc-wf/bin/wf hook pre-bash]: task-gate: no"}]'),
            result(1, "b", '"is_error":true,"content":"PreToolUse:Edit hook error: task-flow: ask"', marked),
            result(2, "c", '"is_error":true,"content":"something else"', marked),
            result(3, "d", '"content":"PreToolUse:Bash hook error: task-gate: quoted in a file"'),
            user(4, '"why did PreToolUse:Bash hook error: task-gate: fire?"')])
        recs, bad = read_transcript(path, START)
        self.assertEqual(bad, 1)        # the marked refusal whose text does not parse
        self.assertEqual([(r.line, r.tool, r.rule, r.command) for r in recs if r.kind == REFUSAL], [
            (1, "Bash", "task-gate", "/nix/store/abc-wf/bin/wf hook pre-bash"), (2, "Edit", "task-flow", "")])
        self.assertEqual([r.kind for r in recs].count(PROMPT), 1)

    def test_what_counts_as_a_prompt(self):
        path = self.write([
            user(0, '"fix the build"'),
            user(1, r'"<task-notification>\n<task-id>x</task-id></task-notification>"'),
            user(2, '"look at the hooks"', ',"isSidechain":true'),
            user(3, '"<bash-stdout>ok</bash-stdout><bash-stderr></bash-stderr>"'),
            user(4, '"<bash-stderr>no</bash-stderr>"'),
            user(5, '"<local-command-stdout>done</local-command-stdout>"'),
            user(6, '"<local-command-caveat>Caveat</local-command-caveat>"'),
            user(7, "null"),
            user(8, '""'),
            user(9, '"Base directory for this skill"', ',"isMeta":true'),
            user(10, '"<command-name>/standup</command-name>"', ',"isSidechain":true'),
            user(11, '"and the tests"')])
        recs, bad = read_transcript(path, START)
        self.assertEqual((bad, [(r.kind, r.line) for r in recs]), (0, [(PROMPT, 1), (PROMPT, 12)]))

    def test_timestamps_python_39_cannot_parse_alone(self):   # review focus 1
        stamps = ['"2026-12-01T10:00:00Z"', '"2026-12-01T10:00:00.123456789Z"',
                  '"2026-12-01T11:00:00.5+01:00"', '"not a time"', None]
        path = self.write([tool_use_line(ts) for ts in stamps])      # None: no timestamp key
        recs, bad = read_transcript(path, WINDOW)
        self.assertEqual((len(recs), bad), (5, 0))
        self.assertEqual(recs[0].time, recs[2].time.replace(microsecond=0))
        self.assertIsNotNone(recs[1].time)
        self.assertEqual([r.time for r in recs[3:]], [None, None])

    def test_bytes_that_are_not_utf8_do_not_stop_the_read(self):   # review focus 3
        path = self.write([b'{"type":"user","message":{"content":"caf\xe9 \xff"}}', tool_use_line(None)])
        recs, bad = read_transcript(path, WINDOW)
        self.assertEqual(([r.kind for r in recs], bad), ([PROMPT, TOOL_CALL], 0))


if __name__ == "__main__":
    unittest.main()
