from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import keep

VERBS = ("keep", "drop", "broke", "list", "until-check")
UNTIL_KEYS = ("date", "merged", "exists", "gone")
UNTIL_VALUE = re.compile(r"^[\w./@-]{1,200}$", re.ASCII)
ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
SEPARATORS = " \t"
# unquoted, a shell acts on each of these (^ and a leading = are zsh's)
UNQUOTED_SPECIAL = set(";&|<>()[]$`\\{}!*?~#^\"'")
# inside double quotes, a shell acts on these (! is history expansion)
DOUBLE_SPECIAL = set("$`\\!")


def shell_words(command: str) -> Optional[List[str]]:
    """The words a shell would pass on, or None when the command holds anything a shell would act on.
    Only spaces and tabs separate words; any other control or non-printable character refuses."""
    words: List[str] = []
    word: Optional[str] = None  # None between words; '' after an empty pair of quotes
    quote = ""
    i = 0
    while i < len(command):
        ch = command[i]
        i += 1
        if ch not in SEPARATORS and not ch.isprintable():
            return None
        if quote == "'":
            if ch == "'":
                quote = ""
            else:
                word += ch  # type: ignore[operator]
        elif quote == '"':
            if ch == '"':
                quote = ""
            elif ch in DOUBLE_SPECIAL:
                return None
            else:
                word += ch  # type: ignore[operator]
        elif ch in SEPARATORS:
            if word is not None:
                words.append(word)
                word = None
        elif ch == "'" or ch == '"':
            quote = ch
            word = word or ""
        elif ch == "\\" and command[i:i + 1] == "'":
            i += 1
            word = (word or "") + "'"
        elif ch in UNQUOTED_SPECIAL:
            return None
        elif ch == "=" and not word:  # zsh expands a word that starts with =, empty quotes before it too
            return None
        else:
            word = (word or "") + ch
    if quote:
        return None
    if word is not None:
        words.append(word)
    if words and ASSIGNMENT.match(words[0]):
        return None
    return words


@dataclass
class Call:
    verb: str
    slug: Optional[str]
    opts: Dict[str, Any] = field(default_factory=dict)

    def values(self) -> List[str]:
        """Every value of the call, for the secret check."""
        found: List[str] = []
        for value in self.opts.values():
            found.extend(value if isinstance(value, list) else [value] if isinstance(value, str) else [])
        if self.verb in ("drop", "broke") and self.slug is not None:
            found.append(self.slug)
        return found


def _is_script(word: str, script: Path) -> bool:
    if not os.path.isabs(word):  # a relative path would meet the hook's cwd, not the command's
        return False
    if ".." in word.split("/"):  # dir/link/.. is not dir when link is a link
        return False
    try:
        return os.path.realpath(word) == os.path.realpath(str(script))
    except (OSError, ValueError):
        return False


def own_call(command: str, script: Path) -> Optional[Call]:
    """A Call when the command is python3, this plugin's script, a verb and arguments that fit the verb,
    and nothing else. Any doubt is None."""
    words = shell_words(command)
    if not words or len(words) < 3 or any(word == "" for word in words):
        return None
    if words[0] != "python3" or not _is_script(words[1], script) or words[2] not in VERBS:
        return None
    verb, args = words[2], words[3:]
    if verb == "list":
        return Call(verb, None) if not args else None
    if verb in ("drop", "broke"):
        return Call(verb, args[0]) if len(args) == 1 and keep.SLUG.fullmatch(args[0]) else None
    if verb == "until-check":
        ok = len(args) == 2 and args[0] in UNTIL_KEYS and UNTIL_VALUE.fullmatch(args[1])
        return Call(verb, None, {"args": args}) if ok else None
    try:
        opts = keep.parse_args(args)
    except keep.Refused:
        return None
    slug = opts.get("slug")
    if slug is not None and not keep.SLUG.fullmatch(slug):
        return None
    call = Call(verb, slug, opts)
    return None if "" in call.values() else call  # --text= is an empty word the shell never showed
