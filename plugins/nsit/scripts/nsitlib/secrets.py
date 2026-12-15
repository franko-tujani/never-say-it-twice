from __future__ import annotations

import re
import shlex
import sys
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

# The usual token shapes: API keys, GitHub and npm tokens, AWS key ids, Slack tokens, private key
# headers, URLs carrying a user and password, bearer tokens.
PATTERN = re.compile(
    r"sk-(ant-)?[A-Za-z0-9_-]{20,}|(ghp|gho|ghs|ghu|ghr)_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}"
    r"|npm_[A-Za-z0-9]{30,}|AKIA[0-9A-Z]{16}|xox[abprs]-[A-Za-z0-9-]{10,}"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----|[a-z][a-z0-9+.-]*://[^/\s:@]+:[^/\s@]+@"
    r"|[Bb]earer [A-Za-z0-9._~+/-]{20,}"
)

# Token shapes of vendors that list does not have: Stripe, a JWT, Google, GitLab, Vault.
MORE_TOKENS = re.compile(
    r"sk_(?:live|test)_[A-Za-z0-9]{16,}"
    r"|eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"
    r"|AIza[0-9A-Za-z_-]{35}|glpat-[A-Za-z0-9_-]{20,}|hvs\.[A-Za-z0-9_-]{20,}"
)

# A value that only points at a secret ($VAR, ${VAR}, <placeholder>, or an already scrubbed one) is not one.
NOT_A_REFERENCE = r"(?![\"']?(?:[$<]|\[secret\]))"

# The secret part: a quoted string up to its closing quote (spaces included), else up to whitespace.
VALUE = r"(?P<value>\"[^\"]*\"?|'[^']*'?|\S+)"

# NAME=value where NAME says it holds a secret. Scrub uses this broad form, in any case.
SECRET_NAME = r"\b[A-Z0-9_]*(?:PASS|SECRET|TOKEN|KEY|AUTH|CREDENTIAL)[A-Z0-9_]*="
ASSIGNMENT = re.compile(SECRET_NAME + NOT_A_REFERENCE + VALUE, re.IGNORECASE)

# The guard's narrower form, so rule files can mention flags like AUTH_MODE=mock or author=name:
# an UPPERCASE name and a value of 8 or more characters that is not a number.
# A value that is a path (`~/.config/...`, `/run/...`, `./keys`) says where a secret lives; it is not one.
NOT_A_POINTER = r"(?![\"']?(?:[$<~/]|\./|\[secret\]))"
GUARD_ASSIGNMENT = re.compile(
    SECRET_NAME + NOT_A_POINTER + r"(?![\"']?[\d.]+[\"']?(?!\S))"
    + r"(?P<value>\"[^\"]{8,}\"?|'[^']{8,}'?|\S{8,})"
)

# The same in the spellings of JSON, YAML and TOML: "apiKey": "...", db_password: ..., password = "...".
LOOSE_ASSIGNMENT = re.compile(
    r"[\"']?\b[A-Za-z0-9_-]{0,40}(?:passw(?:or)?d|passwd|secret|token|api[_-]?key|credential)[A-Za-z0-9_-]{0,40}[\"']?"
    r"\s*[:=]\s*[\"']?(?P<value>[^\s\"',;`]{8,})", re.IGNORECASE)
REFERS_ELSEWHERE = re.compile(r"env|[(){}\[\]*:/]", re.IGNORECASE)
LONG_VALUE = 16


def _loose_secret(text: str) -> bool:
    """A lowercase-style assignment whose value reads like a secret, not like a name or a pointer:
    upper case, lower case and digits together, or 16 or more letters and digits in one run.
    `expires30d`, `my-app-secret-v2` and `https://...` are ordinary words in a rule file."""
    for match in LOOSE_ASSIGNMENT.finditer(text):
        value = match.group("value")
        if value[0] in "$<~/[" or value.startswith("./") or REFERS_ELSEWHERE.search(value):
            continue
        digit, lower, upper = (any(test(c) for c in value) for test in (str.isdigit, str.islower, str.isupper))
        if digit and lower and upper:
            return True
        if digit and (lower or upper) and len(value) >= LONG_VALUE and "-" not in value and "_" not in value:
            return True
    return False


# --password/--token/--secret/--api-key as "=value" or " value".
PASSWORD_FLAG = re.compile(r"--(?:password|token|secret|api-key)(?:=|\s+)" + NOT_A_REFERENCE + VALUE)

# mysql-style -p<value>. Only scrub uses it: -p is also port and preserve in docker run and cp,
# so find_secret must not deny a rule file for mentioning those.
ATTACHED_P = re.compile(r"(?<!\S)-p(?=\S)" + NOT_A_REFERENCE + VALUE)

# More scrub-only shapes, for credentials in commands that get stored when they fail.
# curl -u user:password, --user 'user:password'
USER_PASSWORD = re.compile(r"(?<!\S)(?:-u\s*|--user(?:=|\s+))(?P<value>\"[^\"]*:[^\"]*\"|'[^']*:[^']*'|[^\s\"']*:\S+)")
# -H "X-Api-Key: value": a header whose name says key, token, auth, secret or cookie
SECRET_HEADER = re.compile(
    r"(?<!\S)(?:-H|--header)(?:=|\s*)(?P<quote>[\"'])?[\w-]*(?:key|token|auth|secret|cookie)[\w-]*:\s*"
    r"(?P<value>(?(quote)[^\"']*|\S+))", re.IGNORECASE)
# sshpass -p value
SSHPASS = re.compile(r"\bsshpass\s+(?:\S+\s+)*?-p\s+" + NOT_A_REFERENCE + VALUE)
# --body/--data/--value value, used only when the command mentions a secret (gh secret set, vault)
SECRET_VALUE_FLAG = re.compile(r"--(?:body|data|value)(?:=|\s+)" + NOT_A_REFERENCE + VALUE)
MENTIONS_SECRET = re.compile(r"\bsecrets?\b", re.IGNORECASE)

# The guard's shapes. Order matters for the label: the first shape that matches names the finding.
SHAPES: List[Tuple[str, "re.Pattern[str]"]] = [
    ("a token pattern", PATTERN),
    ("a token pattern", MORE_TOKENS),
    ("a secret-looking assignment", GUARD_ASSIGNMENT),
    ("a password flag", PASSWORD_FLAG),
]

# Scrub masks more than the guard denies: a stored command may only lose detail.
SCRUB_SHAPES = [PATTERN, MORE_TOKENS, ASSIGNMENT, PASSWORD_FLAG, ATTACHED_P, USER_PASSWORD, SECRET_HEADER, SSHPASS]

MASK = "[secret]"
MIN_ENV_VALUE = 8
EXAMPLE_SUFFIXES = (".example", ".sample", ".template")
INSTRUCTION_FILES = {"CLAUDE.md", ".claude/CLAUDE.md", "CLAUDE.local.md"}
INSTRUCTION_DIRS = (".claude/rules/", ".claude/learned/", ".claude/checks/")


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
        if value[:1] in ("\"", "'"):
            end = value.find(value[0], 1)
            value = value[1:end] if end > 0 else value[1:]
        else:
            value = re.split(r"\s#", value, maxsplit=1)[0].strip()  # an inline comment is not the value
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


def secret_reason(label: str) -> str:
    return "nsit: remove the secret value (%s); describe where it lives instead." % label


def find_secret(text: str, root: Path) -> Optional[str]:
    """A label for the first secret in text, never the value itself."""
    for label, shape in SHAPES:
        if shape.search(text):
            return label
    if _loose_secret(text):
        return "a secret-looking assignment"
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
    mentions_secret = MENTIONS_SECRET.search(text) is not None  # before "[secret]" masks appear
    for value in sorted(env_values(root), key=len, reverse=True):
        text = text.replace(value, MASK)
    for shape in SCRUB_SHAPES:
        text = shape.sub(_mask, text)
    if mentions_secret:
        text = SECRET_VALUE_FLAG.sub(_mask, text)
    return text


ENV_FILE_WORD = re.compile(r"(?:^|/)\.env(?:\.[\w.-]+)?$")


READS_FILES = {"cat", "cp", "mv", "grep", "egrep", "rg", "sed", "awk", "head", "tail", "sort", "cut", "tr",
               "paste", "less", "more", "install", "ln", "dd", "source", ".", "tee", "xargs"}


def names_env_file(segment: str) -> bool:
    """True when one command reads an .env file (not an example one): `cat .env`, `grep KEY web/.env`.
    Its values could then be copied without ever appearing in the command. `echo ... .env` only says the name."""
    try:
        words = shlex.split(segment)
    except ValueError:
        words = segment.split()
    if not words or words[0].rsplit("/", 1)[-1] not in READS_FILES:
        return False
    return any(ENV_FILE_WORD.search(w) and not w.endswith(EXAMPLE_SUFFIXES) for w in words[1:])


_LOWER_FILES = {f.lower() for f in INSTRUCTION_FILES}


def is_instruction_file(rel: str) -> bool:
    if sys.platform == "darwin":  # the default macOS disk ignores letter case: claude.md is CLAUDE.md
        rel = rel.lower()
        return rel in _LOWER_FILES or rel.startswith(INSTRUCTION_DIRS)
    return rel in INSTRUCTION_FILES or rel.startswith(INSTRUCTION_DIRS)
