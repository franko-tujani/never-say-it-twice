"""check(): what is wrong with text posted under a person's name, a port of Go's voice.Check.

Kinds comment and description get every shared rule plus the order words and the structure limits; pr and
commit get the shared rules only (dashes, AI phrasing).
"""
from __future__ import annotations

import html
import json
import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Pattern, Set, Tuple

# the word ceilings per kind; a commit's is the body's
LIMITS = {"comment": 90, "description": 120, "pr": 120, "commit": 50}


@dataclass(frozen=True)
class PRTemplate:
    prose: Tuple[str, ...]
    steps: Tuple[str, ...]


@dataclass(frozen=True)
class Rule:
    commit_subject: str = ""  # "", "type-scope" or "key-prefix"
    pr_template: Optional[PRTemplate] = None


AI_TELLS = [
    r"i'?d be happy to", r"happy to help", r"(it'?s|it is) worth noting", r"worth noting",
    r"it is important to note", r"importantly,", r"additionally,", r"furthermore",
    r"moreover", r"in summary", r"to summari[sz]e", r"in conclusion", r"key takeaways?",
    r"comprehensive", r"robust", r"leverag(e|es|ed|ing)", r"seamless(ly)?", r"delve",
    r"utili[sz]e", r"streamline", r"crucial", r"hope this helps",
    r"let me know if you have any (other |further )?questions", r"great question",
    r"thanks for the investigation", r"it would help a lot", r"does that work for you",
    r"in order to", r"generated with claude", r"co-authored-by",
]

# order words turn a request to a colleague into an order
ORDER_WORDS = [r"chase", r"make sure", r"please ensure", r"need you to", r"asap", r"you must", r"you need to"]

# a character that cannot touch a phrase for it to be found as a word
NOT_WORD = r"[^\w-]"


def _whole(p: str) -> Pattern:
    return re.compile(r"(?i)(?:^|" + NOT_WORD + r")(" + p + r")(?:" + NOT_WORD + r"|\Z)")


TELL_RE = [_whole(p) for p in AI_TELLS]
ORDER_RE = [_whole(p) for p in ORDER_WORDS]

FENCE_RE = re.compile(r"(?s)```.*?```")
PRE_RE = re.compile(r"(?is)<pre>.*?</pre>")
INLINE_CODE_RE = re.compile(r"(?is)`[^`\n]*`|<code>.*?</code>")

DASH_RE = re.compile(r"—|\s–\s")
HTML_HEADING = re.compile(r"(?i)<h[1-6][ >]")
HTML_TABLE = re.compile(r"(?i)<table")
HTML_BOLD = re.compile(r"(?i)(<p>|<li>(<p>)?)\s*<strong>[^<]{1,60}</strong>\s*(:|</p>)")
MENTION_SPAN = re.compile(r'(?s)<span[^>]*data-type="mention"[^>]*>.*?</span>')
BLOCK_END = re.compile(r"(?i)</(p|li|h[1-6]|tr)>|<br\s*/?>")
LIST_ITEM = re.compile(r"(?i)<li[^>]*>")
ANY_TAG = re.compile(r"<[^>]+>")
MD_HEADING = re.compile(r"(?m)^\s{0,3}#{1,6}\s")
MD_TABLE = re.compile(r"(?m)^\s*\|?\s*:?-{3,}:?\s*\|")
MD_BOLD = re.compile(r"(?m)^\s*([-*]\s+|\d+\.\s+)?\*\*[^*\n]{1,60}\*\*\s*[:.]?")

URL_RE = re.compile(r"https?://\S+")
MENTION_RE = re.compile(r"(^|\s)@[\w.\-]+(?:\s[A-Z]\w+)?")
WORD_RE = re.compile(r"[A-Za-z0-9À-ſ][\w'’\-./]*")
BULLET_RE = re.compile(r"(?m)^\s*([-*•]|\d+[.)])\s+")


def strip_code(text: str) -> str:
    text = FENCE_RE.sub(" ", text)
    text = PRE_RE.sub(" ", text)
    return INLINE_CODE_RE.sub("CODE", text)


def adf_text(node: object, out: List[str], kinds: Set[str]) -> None:
    """Collect the text of an Atlassian Document Format tree and the node types in it; a mention is left
    out. Fields are read as the document lists them: text, then content, then the rest by name."""
    if isinstance(node, dict):
        t = node.get("type")
        if isinstance(t, str) and t != "":
            kinds.add(t)
            if t == "mention":
                return
        s = node.get("text")
        if isinstance(s, str):
            out.append(s)
        if "content" in node:
            adf_text(node["content"], out, kinds)
        for k in sorted(k for k in node if k not in ("text", "content")):
            adf_text(node[k], out, kinds)
    elif isinstance(node, list):
        for v in node:
            adf_text(v, out, kinds)


def normalise(raw: str) -> Tuple[str, Dict[str, bool]]:
    """The plain text of raw (markdown, Jira HTML or ADF as JSON) and the structures it has: heading,
    table, bold-label."""
    flags = {"heading": False, "table": False, "bold-label": False}
    t = raw.strip()
    if t.startswith("{"):
        try:
            doc = json.loads(t)
        except (ValueError, RecursionError):
            doc = None
        else:
            parts: List[str] = []
            kinds: Set[str] = set()
            adf_text(doc, parts, kinds)
            flags["heading"] = "heading" in kinds
            flags["table"] = "table" in kinds
            return "\n".join(parts), flags
    text = raw
    flags["heading"] = bool(HTML_HEADING.search(text))
    flags["table"] = bool(HTML_TABLE.search(text))
    flags["bold-label"] = bool(HTML_BOLD.search(text))
    text = MENTION_SPAN.sub(" ", text)
    text = BLOCK_END.sub("\n", text)
    text = LIST_ITEM.sub("\n- ", text)
    text = html.unescape(ANY_TAG.sub("", text))
    flags["heading"] = flags["heading"] or bool(MD_HEADING.search(strip_code(text)))
    flags["table"] = flags["table"] or bool(MD_TABLE.search(text))
    flags["bold-label"] = flags["bold-label"] or bool(MD_BOLD.search(text))
    return text, flags


def words(text: str) -> int:
    """The words of text, leaving out code, links and @mentions."""
    text = URL_RE.sub(" ", strip_code(text))
    text = MENTION_RE.sub(" ", text)
    return len(WORD_RE.findall(text))


def find(res: List[Pattern], text: str) -> List[str]:
    """The phrases found in text as whole words, one per pattern, sorted, each once."""
    hits = set()
    for r in res:
        m = r.search(text)
        if m:
            hits.add(m.group(1).lower())
    return sorted(hits)


def check(kind: str, text: str, rule: Optional[Rule]) -> List[str]:
    """What is wrong with text as a post of kind (comment, description, pr or commit); [] when it passes."""
    text, flags = normalise(text)
    prose = strip_code(text)
    problems: List[str] = []
    if DASH_RE.search(prose):
        problems.append("em/en dash used as punctuation; use a comma, colon or full stop")
    hits = find(TELL_RE, prose)
    if hits:
        problems.append("stock AI phrasing: " + ", ".join(hits))
    if kind not in ("comment", "description"):
        return problems
    hits = find(ORDER_RE, prose)
    if hits:
        problems.append("sounds like an order (" + ", ".join(hits) + "); ask with a plain 'could you ...?'")
    if flags["heading"]:
        problems.append("headings")
    if flags["table"]:
        problems.append("table")
    if flags["bold-label"]:
        problems.append("bold section labels (**What happened:** style)")
    n = len(BULLET_RE.findall(text))
    if n > 5:
        problems.append("%d bullets, max 5" % n)
    n = words(text)
    if n > LIMITS[kind]:
        problems.append("%d words, max %d" % (n, LIMITS[kind]))
    return problems
