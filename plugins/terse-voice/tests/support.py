from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Tuple

PLUGIN = Path(__file__).resolve().parent.parent
SCRIPT = PLUGIN / "scripts" / "terse-voice.py"


def temp_dir(case: unittest.TestCase) -> Path:
    """A throwaway folder, resolved: macOS's /var is a symlink."""
    tmp = tempfile.TemporaryDirectory()
    case.addCleanup(tmp.cleanup)
    return Path(tmp.name).resolve()


def claude_dir(case: unittest.TestCase, config: Optional[str] = None) -> Path:
    """A throwaway Claude folder; config is the text of terse-voice.json."""
    root = temp_dir(case)
    if config is not None:
        (root / "terse-voice.json").write_text(config, encoding="utf-8")
    return root


def env_for(home: str, claude: Path) -> dict:
    env = dict(os.environ)
    env.update({"CLAUDE_CONFIG_DIR": str(claude), "HOME": home,
                "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"})
    if sys.pycache_prefix:  # Apple's python3 keeps it under $HOME: without it each run compiles the stdlib again
        env["PYTHONPYCACHEPREFIX"] = sys.pycache_prefix
    return env


def _git(cwd: Path, *args: str) -> None:
    env = dict(os.environ, GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_NOSYSTEM="1")
    subprocess.run(["git"] + list(args), cwd=str(cwd), env=env, check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def repo(case: unittest.TestCase, origin: Optional[str] = "git@gitlab.example.com:team/app.git") -> Path:
    """A throwaway git repository with origin set and nothing fetched."""
    root = temp_dir(case)
    _git(root, "init", "-q")
    if origin is not None:
        _git(root, "remote", "add", "origin", origin)
    return root


def run_check(kind: str, text: str, cwd: Path, claude: Path,
              timeout: Optional[float] = None) -> Tuple[int, str, str]:
    """Run the real terse-voice.py check, killed after timeout seconds; returns (exit code, stdout, stderr)."""
    home = tempfile.TemporaryDirectory()
    try:
        env = env_for(home.name, claude)
        proc = subprocess.run([sys.executable, str(SCRIPT), "check", "--kind", kind], input=text.encode("utf-8"),
                              capture_output=True, cwd=str(cwd), env=env, timeout=timeout)
        return proc.returncode, proc.stdout.decode("utf-8"), proc.stderr.decode("utf-8")
    finally:
        home.cleanup()


@dataclass
class Answer:
    code: int
    deny: Optional[str]  # the permissionDecisionReason, None when nothing was printed
    stderr: str


def run_hook(payload: dict, claude: Path, stdin: Optional[str] = None, path: Optional[str] = None,
             timeout: Optional[float] = None) -> Answer:
    """Run the real terse-voice.py hook with payload as JSON on stdin (or stdin as given, verbatim), with
    PATH set to path when given, killed after timeout seconds. Whatever it prints on stdout must be a deny
    answer."""
    home = tempfile.TemporaryDirectory()
    try:
        data = json.dumps(payload) if stdin is None else stdin
        env = env_for(home.name, claude)
        if path is not None:
            env["PATH"] = path
        proc = subprocess.run([sys.executable, str(SCRIPT), "hook"], input=data.encode("utf-8"),
                              capture_output=True, cwd=str(claude), env=env, timeout=timeout)
    finally:
        home.cleanup()
    out, err = proc.stdout.decode("utf-8"), proc.stderr.decode("utf-8")
    deny = None
    if out != "":
        hso = json.loads(out)["hookSpecificOutput"]
        if hso.get("hookEventName") != "PreToolUse" or hso.get("permissionDecision") != "deny":
            raise AssertionError("not a deny answer: %r" % out)
        deny = hso["permissionDecisionReason"]
    return Answer(proc.returncode, deny, err)


def bash(command: str, cwd: Path, claude: Path, session: str = "s1", path: Optional[str] = None,
         timeout: Optional[float] = None) -> Answer:
    """The hook on a Bash call of command, run in cwd; path is the PATH the hook runs with."""
    return run_hook({"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": command},
                     "cwd": str(cwd), "session_id": session}, claude, path=path, timeout=timeout)


def edit(tool: str, path: str, cwd: Path, claude: Path) -> Answer:
    """The hook on an edit tool's call on path: file_path, or notebook_path for NotebookEdit."""
    key = "notebook_path" if tool == "NotebookEdit" else "file_path"
    return run_hook({"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": {key: path},
                     "cwd": str(cwd), "session_id": "s1"}, claude)


def words(n: int) -> str:
    """n plain words, no phrase from any list."""
    return " ".join(["word"] * n)
