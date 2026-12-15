from __future__ import annotations

import re
from collections import Counter
from typing import List, Optional, Set

from .approve import Call
from .rules import Rule

HOUSEKEEPING_OPENER = "nsit housekeeping:"
NEW_OPENER = "Keep as a rule:"

_YES = re.compile(r"^\W*(?:yes|y|yep|yeah|ok|okay|sure|do it|go ahead)(?:$|[\s.,!])")
_NOT_YES = re.compile(r"\b(?:no|not|don't|dont|never mind|nevermind|nvm|forget|skip|scratch|undo|wait|actually|stop|"
                      r"cancel|nope|nah|hold on|hang on|later)\b")
_MARKS = re.compile(r"^(?:\s|> |- |\* |\*\*|__)+")  # quote, list and bold marks before a line's words
_CLOSE = r"yes/no[*_`.\s]*$"
# the one-line proposals, whole: a new rule, a block, a check
_ONE_LINE = re.compile(r"^(?:(?P<new>Keep as a rule:)|Turn '.+?' .*\binto a block\b|Back '.+?' .*\bwith a check\b)"
                       r".*" + _CLOSE)
_YES_NO_LINE = re.compile(r"^" + _CLOSE)
_ITEM = re.compile(r"^\s*[-*] ")
_FENCE = re.compile(r"^\s*(```|~~~)")
_QUOTES = str.maketrans({"\u2018": "'", "\u2019": "'"})


def is_yes(prompt: str) -> bool:
    """The message starts with a yes word and holds no question and no word that takes it back."""
    if not isinstance(prompt, str) or "?" in prompt:
        return False
    text = prompt.lower().translate(_QUOTES)
    return bool(_YES.match(text)) and not _NOT_YES.search(text)


def _bare(line: str) -> str:
    return _MARKS.sub("", line.translate(_QUOTES)).rstrip()


def _unfenced(lines: List[str]) -> Set[int]:
    """The indexes of the lines outside fenced code blocks; an unclosed fence runs to the end."""
    kept: Set[int] = set()
    fence = None
    for i, line in enumerate(lines):
        found = _FENCE.match(line)
        if fence is None and found:
            fence = found.group(1)
        elif fence is not None:
            if found and found.group(1) == fence:
                fence = None
        else:
            kept.add(i)
    return kept


def _named(text: str, rel: str) -> bool:
    """The rule's file path appears as a whole path, not as part of a longer one."""
    return re.search(r"(?<![\w./-])%s(?![\w/-]|\.\w)" % re.escape(rel), text) is not None


def _slugs(text: str, rules: List[Rule]) -> List[str]:
    """Existing rules named in text. A slug two rules share is left out: no yes covers it."""
    shared = {slug for slug, n in Counter(r.slug for r in rules).items() if n > 1}
    return sorted({r.slug for r in rules if r.slug not in shared and _named(text, r.rel)})


def read_proposal(message: str, rules: List[Rule]) -> Optional[dict]:
    """What the reply proposed when its last line is a proposal, or closes a housekeeping list; else None.

    A one-line proposal names its rules on that line. Housekeeping is the line `nsit housekeeping:`, then
    only list items, then a last line that is `yes/no` alone; the items name the rules. Nothing may follow,
    not even a code block; a code block before the proposal doesn't count."""
    if not isinstance(message, str):
        return None
    lines = message.splitlines()
    kept = _unfenced(lines)
    filled = [i for i, line in enumerate(lines) if line.strip()]
    if not filled or filled[-1] not in kept:
        return None
    last = _bare(lines[filled[-1]])
    found = _ONE_LINE.match(last)
    if found:
        return {"new": bool(found.group("new")), "drop": False, "slugs": _slugs(last, rules)}
    if not _YES_NO_LINE.match(last):
        return None
    opener = next((i for i in reversed(filled[:-1]) if i in kept and _bare(lines[i]) == HOUSEKEEPING_OPENER), None)
    if opener is None:
        return None
    items = [lines[i] for i in filled if opener < i < filled[-1]]
    if not all(_ITEM.match(line) and not _FENCE.match(_bare(line)) for line in items):
        return None  # only items, and no code block opens among them
    return {"new": False, "drop": True, "slugs": _slugs("\n".join(items), rules)}


def covers(proposal: Optional[dict], approved: bool, call: Call, existing: Set[str]) -> bool:
    """True when the person's yes to this proposal covers this keep or drop call."""
    if not approved or not proposal:
        return False
    slugs = proposal.get("slugs") or []
    if call.verb == "keep":
        if call.slug is None or call.slug not in existing:
            return proposal.get("new") is True
        return call.slug in slugs
    if call.verb == "drop":
        return proposal.get("drop") is True and call.slug in slugs  # only housekeeping deletes
    return False
