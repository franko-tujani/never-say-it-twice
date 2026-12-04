from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

# Copied from the `secret_hits` grep in the repo's ./check script. That is POSIX ERE;
# the only change for Python is [[:space:]] -> \s.
PATTERN = re.compile(
    r"sk-(ant-)?[A-Za-z0-9_-]{20,}|(ghp|gho|ghs|ghu|ghr)_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}"
    r"|npm_[A-Za-z0-9]{30,}|AKIA[0-9A-Z]{16}|xox[abprs]-[A-Za-z0-9-]{10,}"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----|[a-z][a-z0-9+.-]*://[^/\s:@]+:[^/\s@]+@"
    r"|[Bb]earer [A-Za-z0-9._~+/-]{20,}"
)

# A value that only points at a secret ($VAR, ${VAR}, <placeholder>, or an already scrubbed one) is not one.
NOT_A_REFERENCE = r"(?![\"']?(?:[$<]|\[secret\]))"

# The secret part: a quoted string up to its closing quote (spaces included), else up to whitespace.
VALUE = r"(?P<value>\"[^\"]*\"?|'[^']*'?|\S+)"

# NAME=value where NAME says it holds a secret.
ASSIGNMENT = re.compile(
    r"\b[A-Z0-9_]*(?:PASS|SECRET|TOKEN|KEY|AUTH|CREDENTIAL)[A-Z0-9_]*=" + NOT_A_REFERENCE + VALUE,
    re.IGNORECASE,
)

# --password/--token/--secret/--api-key as "=value" or " value".
PASSWORD_FLAG = re.compile(r"--(?:password|token|secret|api-key)(?:=|\s+)" + NOT_A_REFERENCE + VALUE)

# mysql-style -p<value>. Only scrub uses it: -p is also port and preserve in docker run and cp,
# so find_secret must not deny a rule file for mentioning those.
ATTACHED_P = re.compile(r"(?<!\S)-p(?=\S)" + NOT_A_REFERENCE + VALUE)

# Order matters for the label: the first shape that matches names the finding.
SHAPES: List[Tuple[str, "re.Pattern[str]"]] = [
    ("a token pattern", PATTERN),
    ("a secret-looking assignment", ASSIGNMENT),
    ("a password flag", PASSWORD_FLAG),
]

MASK = "[secret]"
MIN_ENV_VALUE = 8
EXAMPLE_SUFFIXES = (".example", ".sample", ".template")
INSTRUCTION_FILES = {"CLAUDE.md", ".claude/CLAUDE.md", "CLAUDE.local.md"}
INSTRUCTION_DIRS = (".claude/rules/", ".claude/learned/")


def _env_files(root: Path) -> List[Path]:
    """`.env` and `.env.*` files in root and in each immediate subfolder, minus example files."""
    try:
        folders = [root] + sorted(p for p in root.iterdir() if p.is_dir())
    except OSError:
        return []
    found: List[Path] = []
    for folder in folders:
        try:
            names = sorted(p for p in folder.iterdir() if p.is_file())
        except OSError:
            continue
        found += [p for p in names
                  if (p.name == ".env" or p.name.startswith(".env.")) and not p.name.endswith(EXAMPLE_SUFFIXES)]
    return found


def _file_values(path: Path) -> Set[str]:
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return set()
    values: Set[str] = set()
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):]
        _, sep, value = line.partition("=")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if sep and len(value) >= MIN_ENV_VALUE:
            values.add(value)
    return values


def _env_values_by_file(root: Path) -> Dict[str, Set[str]]:
    by_file: Dict[str, Set[str]] = {}
    for path in _env_files(root):
        by_file.setdefault(path.name, set()).update(_file_values(path))
    return by_file


def env_values(root: Path) -> Set[str]:
    return set().union(*_env_values_by_file(root).values())


def find_secret(text: str, root: Path) -> Optional[str]:
    """A label for the first secret in text, never the value itself."""
    for label, shape in SHAPES:
        if shape.search(text):
            return label
    for name, values in _env_values_by_file(root).items():
        if any(value in text for value in values):
            return "a value from " + name
    return None


def _mask(match: "re.Match[str]") -> str:
    """The match with its secret part replaced: the "value" group if there is one, else all of it."""
    start, end = match.span("value") if "value" in match.re.groupindex else match.span()
    whole = match.group(0)
    return whole[:start - match.start()] + MASK + whole[end - match.start():]


def scrub(text: str, root: Path) -> str:
    for value in sorted(env_values(root), key=len, reverse=True):
        text = text.replace(value, MASK)
    for shape in [shape for _, shape in SHAPES] + [ATTACHED_P]:
        text = shape.sub(_mask, text)
    return text


def is_instruction_file(rel: str) -> bool:
    return rel in INSTRUCTION_FILES or rel.startswith(INSTRUCTION_DIRS)
