from __future__ import annotations

import json
import os
import tempfile
import shutil
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

FENCE = "---"
KEY_LINE = re.compile(r"^([A-Za-z0-9_-]+):\s*(.*)$")
ITEM_LINE = re.compile(r"^\s*-\s+(.*)$")


class HeaderError(ValueError):
    pass


# --- parsing ---------------------------------------------------------------

def _header_end(lines: List[str]) -> Optional[int]:
    """Index of the closing fence line, or None when the text has no header."""
    if not lines or lines[0].lstrip("\ufeff").rstrip() != FENCE:  # a byte-order mark may come first
        return None
    for i in range(1, len(lines)):
        if lines[i].rstrip() == FENCE:
            return i
    return None


def _split_top(text: str) -> List[str]:
    """Split on commas that are outside quotes and brackets."""
    parts, depth, quote, start, escaped = [], 0, "", 0, False
    for i, ch in enumerate(text):
        if escaped:
            escaped = False
        elif quote:
            escaped = ch == "\\" and quote == '"'
            quote = "" if ch == quote else quote
        elif ch in "\"'":
            quote = ch
        elif ch in "[{":
            depth += 1
        elif ch in "]}":
            depth -= 1
        elif ch == "," and depth == 0:
            parts.append(text[start:i])
            start = i + 1
    parts.append(text[start:])
    return [p.strip() for p in parts if p.strip()]


def _strip_comment(text: str) -> str:
    """Drop a trailing ' # comment': a # after whitespace, outside quotes."""
    quote, escaped = "", False
    for i, ch in enumerate(text):
        if escaped:
            escaped = False
        elif quote:
            escaped = ch == "\\" and quote == '"'
            quote = "" if ch == quote else quote
        elif ch in "\"'":
            quote = ch
        elif ch == "#" and (i == 0 or text[i - 1].isspace()):
            return text[:i].rstrip()
    return text


def _scalar(text: str) -> Any:
    text = text.strip()
    if text[:1] in ("[", "{"):
        raise HeaderError("nested value not supported: " + text)
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        if text[0] == '"' and "\\" in text:
            try:
                return json.loads(text)  # \" and \\ as json.dumps writes them
            except ValueError:
                pass  # not valid escapes (a Windows path): keep the text as it is
        return text[1:-1]
    if text in ("true", "false"):
        return text == "true"
    if re.fullmatch(r"-?\d+", text):
        return int(text)
    return text


def _flow_list(text: str) -> List[Any]:
    if not text.endswith("]"):
        raise HeaderError("unclosed list: " + text)
    return [_scalar(item) for item in _split_top(text[1:-1])]


def _flow_map(text: str) -> Dict[str, Any]:
    if not text.endswith("}"):
        raise HeaderError("unclosed map: " + text)
    result = {}
    for entry in _split_top(text[1:-1]):
        key, sep, value = entry.partition(":")
        if not sep:
            raise HeaderError("map entry without ':': " + entry)
        value = value.strip()
        result[key.strip()] = _flow_list(value) if value.startswith("[") else _scalar(value)
    return result


def _value(text: str) -> Any:
    text = text.strip()
    if text.startswith("["):
        return _flow_list(text)
    if text.startswith("{"):
        return _flow_map(text)
    return _scalar(text) if text else ""


def parse_header(text: str) -> Tuple[dict, str]:
    """Split a rule file into (header fields, body). No header gives ({}, text)."""
    lines = text.splitlines(keepends=True)
    end = _header_end(lines)
    if end is None:
        return {}, text
    fields: Dict[str, Any] = {}
    key, in_list = None, False
    for line in lines[1:end]:
        bare = line.strip()
        if not bare or bare.startswith("#"):
            continue
        item = ITEM_LINE.match(line.rstrip("\r\n"))
        if item and in_list:
            fields[key].append(_scalar(_strip_comment(item.group(1))))
            continue
        match = KEY_LINE.match(line.rstrip("\r\n"))
        if not match:
            raise HeaderError("cannot read line: " + bare)
        key = match.group(1)
        try:
            fields[key] = _value(_strip_comment(match.group(2)))
        except HeaderError as exc:
            raise HeaderError("%s (line: %s)" % (exc, bare))
        in_list = fields[key] == ""
        if in_list:  # "key:" with nothing after it starts a block list
            fields[key] = []
    return fields, "".join(lines[end + 1:])


# --- rules -----------------------------------------------------------------

@dataclass
class Rule:
    path: Path
    rel: str
    slug: str
    fields: dict = field(default_factory=dict)
    body: str = ""
    body_line: int = 1  # line number in the file where the body starts

    def _list(self, value: Any) -> List[str]:
        return list(value) if isinstance(value, list) else []

    @property
    def paths(self) -> List[str]:
        return self._list(self.fields.get("paths"))

    @property
    def commands(self) -> List[str]:
        return self._list(self.fields.get("commands"))

    def _breaks(self, kind: str) -> List[str]:
        breaks = self.fields.get("breaks-if")
        return self._list(breaks.get(kind)) if isinstance(breaks, dict) else []

    @property
    def breaks_run(self) -> List[str]:
        return self._breaks("run")

    @property
    def breaks_edit(self) -> List[str]:
        return self._breaks("edit")

    @property
    def has_check(self) -> bool:
        """The rule has a check key, usable or not: such a rule is judged by its check, never by edit globs."""
        breaks = self.fields.get("breaks-if")
        return isinstance(breaks, dict) and "check" in breaks

    @property
    def breaks_check(self) -> Optional[str]:
        """File name of the check under .claude/checks/, or None when the rule names none."""
        breaks = self.fields.get("breaks-if")
        name = breaks.get("check") if isinstance(breaks, dict) else None
        if not isinstance(name, str):
            return None
        name = os.path.basename(name)
        return name if name.endswith(".py") else None

    @property
    def backed_by(self) -> Optional[str]:
        """The project file that checks this rule (`backed-by:`), or None."""
        value = self.fields.get("backed-by")
        return value if isinstance(value, str) and value else None

    @property
    def until(self) -> Optional[dict]:
        value = self.fields.get("until")
        return value if isinstance(value, dict) else None

    @property
    def broken(self) -> int:
        value = self.fields.get("broken")
        return value if isinstance(value, int) and not isinstance(value, bool) else 0

    @property
    def block(self) -> bool:
        value = self.fields.get("block")  # `True` and `yes` are how YAML habits spell it
        return value is True or (isinstance(value, str) and value.lower() in ("true", "yes", "on"))

    @property
    def text(self) -> str:
        for line in self.body.splitlines():
            if line.strip():
                return line.strip()
        return ""

    @property
    def why(self) -> str:
        for line in self.body.splitlines():
            if line.startswith("Why:"):
                return line[len("Why:"):].strip()
        return ""


def load_rules(root: Path) -> Tuple[List[Rule], List[str]]:
    """Rules from .claude/rules/**/*.md and .claude/learned/*.md, plus the rel of unreadable files."""
    files = list((root / ".claude" / "rules").glob("**/*.md"))
    files += (root / ".claude" / "learned").glob("*.md")
    found, unreadable = [], []
    for path in sorted(files):
        rel = path.relative_to(root).as_posix()
        try:
            text = path.read_text(encoding="utf-8")
            fields, body = parse_header(text)
        except (HeaderError, UnicodeDecodeError, OSError):  # OSError: a folder, a dangling link, no permission
            unreadable.append(rel)
            continue
        found.append(Rule(path, rel, path.stem, fields, body, text.count("\n") - body.count("\n") + 1))
    found.sort(key=lambda r: r.rel)
    return found, sorted(unreadable)


def find_rule(root: Path, slug: str) -> Optional[Rule]:
    for rule in load_rules(root)[0]:
        if rule.slug == slug:
            return rule
    return None


# --- rewriting -------------------------------------------------------------

def _format(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, list):
        return "[" + ", ".join(_quoted(v) for v in value) + "]"
    if isinstance(value, dict):  # one level: a flow map with strings always quoted
        return "{ " + ", ".join("%s: %s" % (k, _quoted(v) if isinstance(v, str) else _format(v))
                                for k, v in value.items()) + " }"
    text = str(value)
    if re.search(r"[:#\[{]", text) or text != text.strip() or not text:
        return _quoted(text)
    return text


def _quoted(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)  # Željko stays Željko, not \u017deljko


PLAIN_NAME = re.compile(r"[\w .-]+")  # \w: letters of any script, digits, _


def said_by(name: str) -> str:
    """The said-by value as written: unquoted when plain, quoted otherwise."""
    plain = PLAIN_NAME.fullmatch(name) and name == name.strip() and _scalar(name) == name
    return name if plain else _quoted(name)


BLOCK_LISTS = ("paths", "commands")  # written one item per line, as a person writes them


def set_fields(rule: Rule, *, body: Optional[str] = None, **updates: Any) -> None:
    """Rewrite only the given keys' header lines (and the body, when given); everything else stays byte for byte."""
    lines = rule.path.read_text(encoding="utf-8").splitlines(keepends=True)
    end = _header_end(lines)
    if end is None:
        lines.insert(0, FENCE + "\n")
        lines.insert(1, FENCE + "\n")
        end = 1
    for name, value in updates.items():
        key = name.replace("_", "-")
        if key in BLOCK_LISTS and isinstance(value, list):
            new = "%s:\n%s" % (key, "".join("  - %s\n" % _quoted(item) for item in value))
        elif key == "said-by" and isinstance(value, str):
            new = "said-by: %s\n" % said_by(value)
        else:
            new = "%s: %s\n" % (key, _format(value))
        at = next((i for i in range(1, end) if KEY_LINE.match(lines[i]) and lines[i].split(":")[0] == key), None)
        if at is None:
            lines.insert(end, new)
            end += 1
            continue
        last = at + 1
        while last < end and ITEM_LINE.match(lines[last]):  # a block list owns its item lines
            last += 1
        lines[at:last] = [new]
        end -= last - at - 1
    if body is not None:
        lines[end + 1:] = [body]
    # written to a temp file of its own beside the real file (a link is followed) and moved over it, so a hook
    # reading at the same moment never sees half a rule and two writers never share a temp file
    target = os.path.realpath(str(rule.path))
    handle, temp = tempfile.mkstemp(dir=os.path.dirname(target), prefix=".nsit-", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write("".join(lines))
        shutil.copymode(target, temp)
        os.replace(temp, target)
    except BaseException:
        try:
            os.unlink(temp)
        except OSError:
            pass
        raise
    rule.fields.update({k.replace("_", "-"): v for k, v in updates.items()})
    if body is not None:
        rule.body = body


def bump_broken(rule: Rule) -> int:
    count = rule.broken + 1
    set_fields(rule, broken=count)
    return count
