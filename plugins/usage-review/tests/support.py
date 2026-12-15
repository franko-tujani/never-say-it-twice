from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Dict, List, Optional, Tuple

PLUGIN = Path(__file__).resolve().parent.parent
SCRIPTS = PLUGIN / "scripts"
FIXTURE = PLUGIN / "tests" / "fixture"
USAGE_PY = SCRIPTS / "usage.py"
EDIT = "PreToolUse:Edit|Write|MultiEdit|NotebookEdit wf hook pre-edit"

if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))


def claude_dir(case: unittest.TestCase, *parts: str) -> Path:
    """A throwaway Claude folder holding the named parts of tests/fixture, every file modified now."""
    tmp = tempfile.TemporaryDirectory()
    case.addCleanup(tmp.cleanup)
    root = Path(tmp.name)
    for part in parts:
        src, dst = FIXTURE / part, root / part
        if src.is_dir():
            shutil.copytree(str(src), str(dst))
        else:
            shutil.copy(str(src), str(dst))
    for path in root.rglob("*"):
        if path.is_file():
            os.utime(str(path), None)
    return root


def run_usage(args: List[str], claude: Optional[Path],
              env: Optional[Dict[str, str]] = None) -> Tuple[int, str, str]:
    """Run the real usage.py; returns (exit code, stdout, stderr)."""
    full = dict(os.environ)
    full.pop("CLAUDE_CONFIG_DIR", None)
    full.update(env or {})
    cmd = [sys.executable, str(USAGE_PY)] + list(args)
    if claude is not None:
        cmd += ["--claude-dir", str(claude)]
    proc = subprocess.run(cmd, capture_output=True, text=True, env=full)
    return proc.returncode, proc.stdout, proc.stderr


def usage_json(case: unittest.TestCase, claude: Path, *args: str) -> dict:
    code, out, err = run_usage(list(args) + ["--json"], claude)
    case.assertEqual(code, 0, err)
    return json.loads(out)


def row(case: unittest.TestCase, report: dict, key: str) -> dict:
    for h in report["hooks"]:
        if h["key"] == key:
            return h
    case.fail("no row %r in %r" % (key, [h["key"] for h in report["hooks"]]))
    return {}


def write_transcript(claude: Path, session: str, lines: List[dict]) -> Path:
    """Write projects/-p/<session>.jsonl; line n gets the session and, unless it has one, the
    timestamp 2026-12-01T10:00:0<n>Z."""
    path = claude / "projects" / "-p" / (session + ".jsonl")
    path.parent.mkdir(parents=True, exist_ok=True)
    out = []
    for n, line in enumerate(lines, 1):
        full = {"sessionId": session, "timestamp": "2026-12-01T10:00:%02dZ" % n}
        full.update(line)
        out.append(json.dumps(full))
    path.write_text("\n".join(out) + "\n", encoding="utf-8")
    return path


def hook_success(hook_name: str, command: str) -> dict:
    """A transcript line for a hook that ran, as Claude Code writes it."""
    return {"type": "attachment", "attachment": {
        "type": "hook_success", "hookName": hook_name, "hookEvent": hook_name.split(":")[0],
        "command": command, "exitCode": 0, "durationMs": 50}}


def refusal(text: str) -> dict:
    """A transcript line for a tool call a hook refused with this text."""
    return {"type": "user", "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": "t1", "is_error": True, "content": text}]},
        "permissionDecision": {"decision": "reject", "source": "hook"}}
