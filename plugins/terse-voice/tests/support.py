from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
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


def run_check(kind: str, text: str, cwd: Path, claude: Path) -> Tuple[int, str, str]:
    """Run the real terse-voice.py check; returns (exit code, stdout, stderr)."""
    home = tempfile.TemporaryDirectory()
    try:
        env = env_for(home.name, claude)
        proc = subprocess.run([sys.executable, str(SCRIPT), "check", "--kind", kind], input=text.encode("utf-8"),
                              capture_output=True, cwd=str(cwd), env=env)
        return proc.returncode, proc.stdout.decode("utf-8"), proc.stderr.decode("utf-8")
    finally:
        home.cleanup()


def words(n: int) -> str:
    """n plain words, no phrase from any list."""
    return " ".join(["word"] * n)
