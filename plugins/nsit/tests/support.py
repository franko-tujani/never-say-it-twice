from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Dict, List, Optional, Tuple

SOLUTION = Path(__file__).resolve().parent.parent
SCRIPTS = SOLUTION / "scripts"
NSIT = SCRIPTS / "nsit.py"

if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))


def temp_dir(case: unittest.TestCase) -> Path:
    tmp = tempfile.TemporaryDirectory()
    case.addCleanup(tmp.cleanup)
    return Path(tmp.name).resolve()


def make_project(case: unittest.TestCase, files: Dict[str, str], git: bool = True) -> Path:
    """Temp project dir with the given files; with git=True, committed on main."""
    root = temp_dir(case)
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    if git:
        def run(*args: str) -> None:
            subprocess.run(["git", "-c", "commit.gpgsign=false", *args], cwd=str(root),
                           check=True, capture_output=True)
        run("init", "-b", "main")
        run("config", "user.name", "Test Person")
        run("config", "user.email", "test@example.com")
        run("add", "-A")
        run("commit", "--allow-empty", "-m", "init")
    return root


def _env(project: Path, data: Path, extra: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    env = dict(os.environ)
    env["CLAUDE_PROJECT_DIR"] = str(project)
    env["CLAUDE_PLUGIN_DATA"] = str(data)
    env.pop("NSIT_TEST_RAISE", None)
    env.pop("CLAUDE_CODE_SESSION_ATTENDED", None)
    if extra:
        env.update(extra)
    return env


def run_hook(event: str, payload: dict, project: Path, data: Path,
             env: Optional[Dict[str, str]] = None,
             stdin: Optional[str] = None,
             script: Optional[Path] = None) -> Tuple[int, Optional[dict], str]:
    proc = subprocess.run(
        [sys.executable, str(script or NSIT), event],
        input=json.dumps(payload) if stdin is None else stdin,
        capture_output=True, text=True, env=_env(project, data, env), cwd=str(project),
    )
    out = proc.stdout.strip()
    return proc.returncode, (json.loads(out) if out else None), proc.stderr


def settle_proposal(data: Path, session: str = "s1", seconds: float = 3) -> None:
    """Move the noted proposal's time back, as if the person read it for a few seconds before the yes."""
    path = data / "gate" / (session + ".json")
    state = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(state.get("proposed_at"), (int, float)):
        state["proposed_at"] -= seconds
        path.write_text(json.dumps(state), encoding="utf-8")


def run_cli(args: List[str], project: Path, data: Path, cwd: Optional[Path] = None,
            script: Optional[str] = None) -> Tuple[int, str, str]:
    """Run a CLI verb in the project; with cwd, run it there with CLAUDE_PROJECT_DIR unset."""
    env = _env(project, data)
    if cwd is not None:
        env.pop("CLAUDE_PROJECT_DIR")
    proc = subprocess.run(
        [sys.executable, script or str(NSIT), *args],
        capture_output=True, text=True, env=env, cwd=str(cwd or project),
    )
    return proc.returncode, proc.stdout, proc.stderr
