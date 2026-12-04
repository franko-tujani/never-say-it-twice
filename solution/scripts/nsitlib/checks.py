from __future__ import annotations

import fnmatch
import json
import os
import re
import subprocess
from datetime import date
from pathlib import Path
from typing import List, Optional, Tuple

from .match import command_segments, glob_to_regex
from .rules import Rule, _header_end, load_rules

NOTE_INTRO = ("nsit housekeeping. Bring these to the person as one proposal early in this session; "
              "change nothing without a yes:")


def _git(root: Path, *args: str) -> Optional[subprocess.CompletedProcess]:
    """Run git in root; None when git is missing, slow or fails to start."""
    try:
        return subprocess.run(["git", *args], cwd=str(root), capture_output=True,
                              text=True, timeout=2)
    except Exception:
        return None


def default_branch(root: Path) -> Optional[str]:
    """The branch origin points at, else main, else master, else None."""
    head = _git(root, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
    if head is not None and head.returncode == 0 and head.stdout.strip():
        return head.stdout.strip().split("/", 1)[-1]
    for name in ("main", "master"):
        found = _git(root, "rev-parse", "--verify", "--quiet", "refs/heads/" + name)
        if found is not None and found.returncode == 0:
            return name
    return None


def _branch_refs(root: Path, branch: str) -> Optional[List[str]]:
    """Full refs of the branch: the local one, and the remote-tracking ones. None when git fails."""
    listed = _git(root, "for-each-ref", "--format=%(refname)", "refs/heads/" + branch, "refs/remotes/")
    if listed is None or listed.returncode != 0:
        return None
    refs = []
    for ref in listed.stdout.split():
        remote_part = ref[len("refs/remotes/"):] if ref.startswith("refs/remotes/") else None
        if ref == "refs/heads/" + branch or (remote_part is not None
                                             and remote_part.partition("/")[2] == branch):
            refs.append(ref)
    return refs


def _is_ancestor(root: Path, ref: str, target: str) -> bool:
    check = _git(root, "merge-base", "--is-ancestor", ref, target)
    return check is not None and check.returncode == 0


def _merged_reason(root: Path, branch: str) -> Optional[str]:
    default = default_branch(root)
    if default is None or branch == default:
        return None
    refs = _branch_refs(root, branch)
    if refs is None:
        return None
    if not refs:
        return "branch %s is gone" % branch
    target = next((r for r in _branch_refs(root, default) or [] if r.startswith("refs/heads/")), None)
    if target is None:
        target = "refs/remotes/origin/" + default
    # a local branch decides alone; otherwise any remote-tracking copy that is merged counts
    candidates = ["refs/heads/" + branch] if "refs/heads/" + branch in refs else refs
    if any(_is_ancestor(root, ref, target) for ref in candidates):
        return "branch %s is merged" % branch
    return None


def _date_reason(value: object, today: date) -> Optional[str]:
    try:
        limit = date.fromisoformat(str(value))
    except ValueError:
        return None
    return "date %s has passed" % value if today >= limit else None


def ended(rule: Rule, root: Path, today: date) -> Optional[str]:
    """Why the rule ended, or None. The first met key of `until` wins."""
    for key, value in (rule.until or {}).items():
        reason = None
        if key == "date":
            reason = _date_reason(value, today)
        elif key == "merged" and isinstance(value, str) and value:
            reason = _merged_reason(root, value)
        elif key == "exists" and isinstance(value, str) and value:
            reason = "%s exists" % value if (root / value).exists() else None
        elif key == "gone" and isinstance(value, str) and value:
            reason = "%s is gone" % value if not (root / value).exists() else None
        if reason:
            return reason
    return None


# --- stale rules and lines ---------------------------------------------------

MAX_WALKED_FILES = 20000
NODE_MANAGERS = ("npm", "pnpm", "yarn")
NODE_SHORTCUTS = ("test", "start", "build")
NODE_BUILTINS = {"install", "add", "remove", "i", "ci", "exec", "dlx", "x", "why", "publish",
                 "init", "create", "update", "upgrade", "link"}
MAKE_TARGET = re.compile(r"^([A-Za-z0-9_.-]+)\s*:(?!=)", re.MULTILINE)
BACKTICKED = re.compile(r"`([^`\n]+)`")
FILE_EXTENSION = re.compile(r"\.[A-Za-z0-9]{1,6}$")
GLOB_CHARS = "<>*?[{"
COMMON_EXTENSIONS = {"md", "txt", "json", "yaml", "yml", "toml", "js", "ts", "tsx", "jsx", "py", "go",
                     "rs", "rb", "java", "cs", "sh", "sql", "css", "scss", "html", "env", "lock",
                     "cfg", "ini", "xml"}


def project_files(root: Path) -> List[str]:
    """Relative POSIX paths of the project's files: git's view, else a capped walk."""
    listed = _git(root, "ls-files", "-z", "-co", "--exclude-standard")
    if listed is not None and listed.returncode == 0:
        return [f for f in listed.stdout.split("\0") if f]
    found: List[str] = []
    for folder, dirs, names in os.walk(str(root)):
        dirs[:] = [d for d in dirs if d not in (".git", "node_modules")]
        for name in names:
            found.append((Path(folder) / name).relative_to(root).as_posix())
        if len(found) >= MAX_WALKED_FILES:
            break
    return found


def _package_scripts(root: Path) -> Optional[List[str]]:
    """Script names of the root package.json; None when there is none to judge by."""
    try:
        scripts = json.loads((root / "package.json").read_text(encoding="utf-8")).get("scripts")
    except (OSError, ValueError, AttributeError):
        return None
    return list(scripts) if isinstance(scripts, dict) else []


def _node_script_name(words: List[str]) -> Optional[str]:
    """The package.json script a `npm|pnpm|yarn ...` command runs, or None."""
    if words[0] not in NODE_MANAGERS or len(words) < 2:
        return None
    if words[1] == "run":
        return words[2] if len(words) > 2 else None
    if words[1] in NODE_SHORTCUTS:
        return words[1]
    if words[0] != "npm" and words[1] not in NODE_BUILTINS and not words[1].startswith("-"):
        return words[1]
    return None


def _stale_segment(segment: str, root: Path) -> Optional[str]:
    words = segment.split()
    if not words:
        return None
    name = _node_script_name(words)
    if name is not None:
        scripts = _package_scripts(root)
        if scripts is not None and not any(fnmatch.fnmatchcase(s, name) for s in scripts):
            return 'command "%s" names no package.json script' % segment
    if words[0] == "make" and (root / "Makefile").is_file():
        target = next((w for w in words[1:] if not w.startswith("-") and "=" not in w), None)
        if target is not None:
            targets = MAKE_TARGET.findall((root / "Makefile").read_text(encoding="utf-8", errors="replace"))
            if not any(fnmatch.fnmatchcase(t, target) for t in targets):
                return 'make target "%s" doesn\'t exist' % target
    script = None
    if words[0].startswith("./"):
        script = words[0]
    elif words[0] in ("bash", "python3") and len(words) > 1 and not words[1].startswith("-"):
        script = words[1]
    if script and not any(c in script for c in GLOB_CHARS) and not (root / script).exists():
        return 'file "%s" doesn\'t exist' % script
    return None


def stale_rule(rule: Rule, root: Path, files: Optional[List[str]] = None) -> List[str]:
    """Reasons the rule's paths or commands point at things that no longer exist."""
    reasons = []
    if rule.paths and files is None:
        files = project_files(root)
    for glob in rule.paths:
        matcher = glob_to_regex(glob)
        if not any(matcher.match(f) for f in files or []):
            reasons.append('paths "%s" match no file' % glob)
    for entry in rule.commands + rule.breaks_run:
        for segment in command_segments(entry):
            reason = _stale_segment(segment, root)
            if reason:
                reasons.append(reason)
    return reasons


def _stale_tokens(path: Path, root: Path, rel: str, skip_header: bool) -> List[str]:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return []
    start = 0
    if skip_header:
        end = _header_end(lines)
        start = end + 1 if end is not None else 0
    items, in_fence = [], False
    for number in range(start, len(lines)):
        if lines[number].lstrip().startswith("```"):
            in_fence = not in_fence
        elif not in_fence:
            for token in BACKTICKED.findall(lines[number]):
                claimed = _claimed_file(token, root)
                if claimed and not (root / claimed).exists() and not (path.parent / claimed).exists():
                    items.append("%s:%d: `%s` doesn't exist" % (rel, number + 1, token))
    return items


def _claimed_file(token: str, root: Path) -> Optional[str]:
    """The path a backticked token claims to name, or None when it reads as prose or code."""
    if " " in token or "://" in token or token[0] in "-$@~/" or any(c in token for c in GLOB_CHARS + "()="):
        return None
    token = re.split(r"#|:\d", token, maxsplit=1)[0]
    if not token:
        return None
    ext = FILE_EXTENSION.search(token.rstrip("/") if token.endswith("/") else token)
    extension = ext.group(0)[1:] if ext and not token.endswith("/") else ""
    if "/" not in token:
        return token if extension.lower() in COMMON_EXTENSIONS else None
    first = token.split("/", 1)[0]
    if token.endswith("/") or (extension and re.search("[A-Za-z]", extension)) or (root / first).is_dir():
        return token
    return None


def stale_lines(root: Path, rules: Optional[List[Rule]] = None) -> List[str]:
    """Backticked paths in CLAUDE.md and rule bodies that name no file."""
    if rules is None:
        rules = load_rules(root)[0]
    items: List[str] = []
    for rel in ("CLAUDE.md", ".claude/CLAUDE.md"):
        items += _stale_tokens(root / rel, root, rel, skip_header=False)
    for rule in rules:
        items += _stale_tokens(rule.path, root, rule.rel, skip_header=True)
    return items


def housekeeping(root: Path, today: date) -> Optional[str]:
    """The note for session start, or None when there is nothing to bring up."""
    rules, unreadable = load_rules(root)
    # Task 12 fills Duplicates and Long; empty sections are skipped.
    files = project_files(root) if any(r.paths for r in rules) else None
    stale = [r.rel + ": " + why for r in rules for why in stale_rule(r, root, files)]
    sections: List[Tuple[str, List[str]]] = [
        ("Ended:", [r.rel + ": " + why for r in rules for why in [ended(r, root, today)] if why]),
        ("Stale:", stale + stale_lines(root, rules)),
        ("Duplicates:", []),
        ("Long:", []),
        ("Unreadable:", ["%s: header can't be read" % rel for rel in unreadable]),
    ]
    lines = [NOTE_INTRO]
    for title, items in sections:
        if items:
            lines.append(title)
            lines += ["- " + item for item in items]
    return "\n".join(lines) if len(lines) > 1 else None
