from __future__ import annotations

import subprocess
from datetime import date
from pathlib import Path
from typing import List, Optional, Tuple

from .rules import Rule, load_rules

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


def _branch_exists(root: Path, branch: str) -> Optional[bool]:
    listed = _git(root, "for-each-ref", "--format=%(refname)", "refs/heads/" + branch, "refs/remotes/")
    if listed is None or listed.returncode != 0:
        return None
    refs = listed.stdout.split()
    return any(r == "refs/heads/" + branch or (r.startswith("refs/remotes/") and r.endswith("/" + branch))
               for r in refs)


def _merged_reason(root: Path, branch: str) -> Optional[str]:
    default = default_branch(root)
    if default is None or branch == default:
        return None
    exists = _branch_exists(root, branch)
    if exists is None:
        return None
    if not exists:
        return "branch %s is gone" % branch
    check = _git(root, "merge-base", "--is-ancestor", branch, default)
    if check is not None and check.returncode == 0:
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


def housekeeping(root: Path, today: date) -> Optional[str]:
    """The note for session start, or None when there is nothing to bring up."""
    rules, unreadable = load_rules(root)
    # Tasks 11-12 fill Stale, Duplicates and Long; empty sections are skipped.
    sections: List[Tuple[str, List[str]]] = [
        ("Ended:", [r.rel + ": " + why for r in rules for why in [ended(r, root, today)] if why]),
        ("Stale:", []),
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
