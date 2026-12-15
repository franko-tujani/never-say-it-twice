from __future__ import annotations

import os
import re
import subprocess
import tempfile
from datetime import date
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from . import checks
from .checkfiles import CHECKS_DIR, scan_check
from .rules import Rule, _format, _quoted, load_rules, said_by, set_fields
from .secrets import find_secret, secret_reason

# flag name -> how many values it takes: one, many (repeats) or none
FLAGS: Dict[str, str] = {
    "text": "one", "why": "one", "until": "one", "backed-by": "one", "slug": "one", "check": "one",
    "paths": "many", "commands": "many", "breaks-edit": "many", "breaks-run": "many",
    "global": "none", "block": "none",
}
SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,60}$")
UNTIL_KEYS = ("date", "merged", "exists", "gone", "when")
LINE_BREAK = re.compile(r"[\n\r\x0b\x0c\x1c-\x1e\x85\u2028\u2029]")  # what str.splitlines() splits on
CHECK_TEMPLATE = "import re\n\n\ndef test(lines, i):\n    %s\n"


class Refused(Exception):
    """The reason a call writes nothing: one line, printed to stderr."""


def parse_args(args: List[str]) -> Dict[str, Any]:
    opts: Dict[str, Any] = {}
    i = 0
    while i < len(args):
        arg = args[i]
        i += 1
        if not arg.startswith("--"):
            raise Refused("nsit keep: unexpected word; every value follows a --flag")
        name, eq, value = arg[2:].partition("=")
        kind = FLAGS.get(name)
        if kind is None:
            raise Refused("nsit keep: unknown flag; the flags are --" + ", --".join(FLAGS))
        if kind == "none":
            if eq:
                raise Refused("nsit keep: --%s takes no value" % name)
            opts[name] = True
            continue
        if not eq:
            if i >= len(args) or (args[i].startswith("--") and args[i][2:].partition("=")[0] in FLAGS):
                raise Refused("nsit keep: --%s needs a value" % name)
            value = args[i]
            i += 1
        if kind == "many":
            opts.setdefault(name, []).append(value)
        elif name in opts:
            raise Refused("nsit keep: --%s given twice" % name)
        else:
            opts[name] = value
    return opts


def _values(opts: Dict[str, Any]) -> List[str]:
    found: List[str] = []
    for value in opts.values():
        found.extend(value if isinstance(value, list) else [value] if isinstance(value, str) else [])
    return found


def slug_from_text(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", re.sub(r"['`]", "", text.lower())).strip("-")
    if len(slug) > 40:
        cut = slug[:41]
        slug = cut[:40] if cut[40] == "-" or "-" not in cut else cut[:cut.rindex("-")]
    return slug.strip("-") or "rule"


def _taken(root: Path, slug: str, with_check: bool = False) -> bool:
    if any(rule.slug == slug for rule in load_rules(root)[0]):
        return True
    if with_check and (root / CHECKS_DIR / (slug + ".py")).exists():  # an orphan check: the slug moves on
        return True
    return any((root / ".claude" / folder / (slug + ".md")).exists() for folder in ("rules", "learned"))


def _user_name(root: Path) -> str:
    try:
        done = subprocess.run(["git", "config", "user.name"], cwd=str(root), capture_output=True,
                              text=True, timeout=2)
        name = done.stdout.strip() if done.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError, UnicodeDecodeError):
        name = ""
    return name if name and not LINE_BREAK.search(name) else "the user"


def _until(root: Path, raw: str) -> Dict[str, str]:
    key, eq, value = raw.partition("=")
    if key not in UNTIL_KEYS or not eq or not value.strip():
        raise Refused("nsit keep: --until is date=, merged=, exists=, gone= or when=, then a value")
    if key == "date":
        try:
            date.fromisoformat(value)
        except ValueError:
            raise Refused("nsit keep: --until date= needs YYYY-MM-DD")
    probe = Rule(root, "", "", {"until": {key: value}})
    reason = checks.ended(probe, root, checks.today())
    if reason:
        hint = "; use when= for a condition git can't see" if key == "merged" else ""
        raise Refused("nsit keep: --until %s would end the rule at once (%s)%s" % (raw, reason, hint))
    return {key: value}


def _write(path: Path, text: str) -> None:
    """Temp file beside the target, then os.replace: a hook never reads half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temp = tempfile.mkstemp(dir=str(path.parent), prefix=".nsit-", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write(text)
        mask = os.umask(0)
        os.umask(mask)
        os.chmod(temp, 0o666 & ~mask)
        os.replace(temp, str(path))
    except BaseException:
        try:
            os.unlink(temp)
        except OSError:
            pass
        raise


def _header(fields: Dict[str, Any]) -> str:
    lines = ["---"]
    for key, value in fields.items():
        if key in ("paths", "commands"):
            lines.append("%s:" % key)
            lines.extend("  - %s" % _quoted(item) for item in value)
        elif key == "said-by":
            lines.append("said-by: " + said_by(value))
        elif key == "said-on":
            lines.append("said-on: " + value)
        else:
            lines.append("%s: %s" % (key, _quoted(value) if isinstance(value, str) else _format(value)))
    lines.append("---")
    return "\n".join(lines) + "\n"


def _find(root: Path, slug: str) -> Optional[Rule]:
    """The one rule `rules.find_rule` would find; two with the same file name are refused."""
    found = [rule for rule in load_rules(root)[0] if rule.slug == slug]
    if len(found) > 1:
        raise Refused("nsit: several rules are named %s; rename one first" % slug)
    return found[0] if found else None


def _vet(root: Path, opts: Dict[str, Any]) -> None:
    """Refuse a value that holds a line break, is empty or holds a secret."""
    for value in _values(opts):
        if LINE_BREAK.search(value):
            raise Refused("nsit keep: a value holds a line break; give one line per flag")
        if not value.strip():
            raise Refused("nsit keep: a value is empty")
    text = (opts.get("text") or "").strip()
    if text.startswith("Why:") or text.startswith("---"):
        raise Refused("nsit keep: --text must not start with 'Why:' or '---'")
    for value in _values(opts):
        label = find_secret(value, root)
        if label:
            raise Refused(secret_reason(label))


def _check_source(opts: Dict[str, Any], breaks_edit: List[str]) -> Optional[str]:
    check: Optional[str] = opts.get("check")
    if check is None:
        return None
    if not breaks_edit:
        raise Refused("nsit keep: --check needs --breaks-edit")
    source = CHECK_TEMPLATE % check.strip()
    problem = scan_check(source)
    if problem:
        raise Refused("nsit keep: the check %s" % problem)
    return source


def _check_block(block: bool, breaks_edit: List[str], breaks_run: List[str], backed_by: Optional[str]) -> None:
    if block and not (breaks_edit or breaks_run):
        raise Refused("nsit keep: --block needs --breaks-edit or --breaks-run, something to match")
    if block and backed_by:
        raise Refused("nsit keep: a rule backed by a project file stays unblocked")


def keep(root: Path, opts: Dict[str, Any]) -> str:
    """Make a new rule, or change the one --slug names, and return the line to print.
    Every refusal comes before any write."""
    _vet(root, opts)
    slug = opts.get("slug")
    if slug is not None:
        if not SLUG.fullmatch(slug):
            raise Refused("nsit keep: --slug is lower-case letters, digits and '-', starting with a letter or digit")
        rule = _find(root, slug)
        if rule is not None:
            return _change(root, rule, opts)
        if _taken(root, slug):
            raise Refused("nsit keep: %s exists but is not a rule nsit can read" % slug)
    return _make(root, opts)


def _make(root: Path, opts: Dict[str, Any]) -> str:
    text = (opts.get("text") or "").strip()
    why = (opts.get("why") or "").strip()
    if not text or not why:
        raise Refused("nsit keep: a new rule needs --text and --why")
    check: Optional[str] = opts.get("check")
    slug = opts.get("slug")
    if slug is None:
        base = slug_from_text(text)
        slug, n = base, 2
        while _taken(root, slug, check is not None):
            slug = "%s-%d" % (base, n)
            n += 1

    paths, commands = opts.get("paths", []), opts.get("commands", [])
    breaks_edit, breaks_run = opts.get("breaks-edit", []), opts.get("breaks-run", [])
    block = bool(opts.get("block"))
    source = _check_source(opts, breaks_edit)
    if source is not None and (root / CHECKS_DIR / (slug + ".py")).exists():
        raise Refused("nsit keep: %s/%s.py exists" % (CHECKS_DIR, slug))
    _check_block(block, breaks_edit, breaks_run, opts.get("backed-by"))

    breaks: Dict[str, Any] = {}
    if breaks_edit:
        breaks["edit"] = breaks_edit
    if breaks_run:
        breaks["run"] = breaks_run
    if check is not None:
        breaks["check"] = slug + ".py"
    fields: Dict[str, Any] = {}
    for key, value in (("paths", paths), ("commands", commands), ("breaks-if", breaks),
                       ("until", _until(root, opts["until"]) if "until" in opts else {}),
                       ("backed-by", opts.get("backed-by"))):
        if value:
            fields[key] = value
    fields.update({"said-by": _user_name(root), "said-on": checks.today().isoformat(), "broken": 0, "block": block})

    folder = "rules" if paths or opts.get("global") or not commands else "learned"
    rule_path = root / ".claude" / folder / (slug + ".md")
    check_path = root / CHECKS_DIR / (slug + ".py")
    body = "%s\nWhy: %s\n" % (text, why)
    _write_with_check(check_path, source, lambda: _write(rule_path, _header(fields) + body))
    return "kept: " + rule_path.relative_to(root).as_posix()


def _write_with_check(check_path: Path, source: Optional[str], write: Callable[[], None]) -> None:
    """Write the check first, then the rule; when the rule write fails, take the check back."""
    new_file = source is not None and not check_path.exists()
    if source is not None:
        _write(check_path, source)
    try:
        write()
    except BaseException:
        if new_file:  # an overwritten check stays: the rule still names it
            try:
                check_path.unlink()
            except OSError:
                pass
        raise


def _change(root: Path, rule: Rule, opts: Dict[str, Any]) -> str:
    """Change the given parts of an existing rule; every other line stays as it is."""
    if "global" in opts:
        raise Refused("nsit keep: --global only places a new rule; %s exists" % rule.rel)
    if not any(name in opts for name in FLAGS if name != "slug"):
        raise Refused("nsit keep: nothing to change; give --text, --why, --paths, --breaks-edit, --block ...")
    updates: Dict[str, Any] = {}
    body: Optional[str] = None
    if "text" in opts or "why" in opts:
        if _more_than_rule_and_why(rule.body):
            raise Refused("nsit keep: %s has more than the rule and its why; change it by hand" % rule.rel)
        text = (opts.get("text") or rule.text).strip()
        why = (opts.get("why") or rule.why).strip()
        body = text + "\n" + ("Why: %s\n" % why if why else "")
    if "text" in opts:
        updates["said_by"] = _user_name(root)
        updates["said_on"] = checks.today().isoformat()
    for name in ("paths", "commands"):
        if name in opts:
            updates[name] = opts[name]

    old = rule.fields.get("breaks-if")
    breaks: Dict[str, Any] = dict(old) if isinstance(old, dict) else {}
    for flag, key in (("breaks-edit", "edit"), ("breaks-run", "run")):
        if flag in opts:
            breaks[key] = opts[flag]
    source = _check_source(opts, _list_of(breaks, "edit"))
    slug = rule.slug
    check_path = root / CHECKS_DIR / (slug + ".py")
    if source is not None:
        if check_path.exists() and not _own_check(root, rule):
            raise Refused("nsit keep: %s/%s.py exists" % (CHECKS_DIR, slug))
        breaks["check"] = slug + ".py"
    if breaks != (old if isinstance(old, dict) else {}):
        updates["breaks_if"] = breaks
    backed_by = opts.get("backed-by") or rule.backed_by
    block = bool(opts.get("block"))
    _check_block(block or (rule.block and "backed-by" in opts), _list_of(breaks, "edit"), _list_of(breaks, "run"),
                 backed_by)
    if block:
        updates["block"] = True
    if "backed-by" in opts:
        updates["backed_by"] = opts["backed-by"]
    if "until" in opts:  # the new end condition replaces the old one
        updates["until"] = _until(root, opts["until"])

    _write_with_check(check_path, source, lambda: set_fields(rule, body=body, **updates))
    return "changed: " + rule.rel


def _more_than_rule_and_why(body: str) -> bool:
    """The body has a non-blank line besides its first line (the rule) and its first Why: line."""
    lines = body.splitlines()
    filled = [i for i, line in enumerate(lines) if line.strip()]
    why = next((i for i in filled if lines[i].startswith("Why:")), None)
    return any(i not in (filled[0], why) for i in filled)


def _own_check(root: Path, rule: Rule) -> bool:
    """The rule names <slug>.py and no other rule does: the file is the rule's to replace."""
    name = rule.slug + ".py"
    return rule.breaks_check == name and not any(
        other.rel != rule.rel and other.breaks_check == name for other in load_rules(root)[0])


def _list_of(breaks: Dict[str, Any], key: str) -> List[str]:
    value = breaks.get(key)
    return value if isinstance(value, list) else []


def drop(root: Path, slug: str) -> str:
    """Delete the rule with this slug, and its check when no other rule names it."""
    if not SLUG.fullmatch(slug):
        raise Refused("nsit drop: the name is lower-case letters, digits and '-'")
    rule = _find(root, slug)
    if rule is None:
        raise Refused("nsit drop: no rule has that name")
    name = rule.breaks_check
    shared = any(other.rel != rule.rel and other.breaks_check == name for other in load_rules(root)[0])
    check_path = root / CHECKS_DIR / name if name else None
    remove_check = check_path is not None and not shared and check_path.is_file() and not check_path.is_symlink()
    rule.path.unlink()
    if not remove_check:
        return "dropped: " + rule.rel
    check_path.unlink()
    return "dropped: %s and %s/%s" % (rule.rel, CHECKS_DIR, name)
