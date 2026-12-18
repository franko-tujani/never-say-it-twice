"""check(): what is wrong with text posted under a person's name, a port of Go's voice.Check.

Every kind gets the shared rules (dashes, AI phrasing). Comment and description add the order words and the
structure limits; pr adds the report-style checks and the template's; commit adds its subject and body.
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
# Go's ^\s*\|?\s*:?-{3,}:?\s*\| with the same verdicts, linear in Python's re as in Go's RE2: the leading
# space stops at a line's end (a match after newlines also matches from the last line's start)
MD_TABLE = re.compile(r"(?m)^[^\S\n]*(?:\|\s*)?:?-{3,}:?\s*\|")
MD_BOLD = re.compile(r"(?m)^\s*([-*]\s+|\d+\.\s+)?\*\*[^*\n]{1,60}\*\*\s*[:.]?")

URL_RE = re.compile(r"https?://\S+")
MENTION_RE = re.compile(r"(^|\s)@[\w.\-]+(?:\s[A-Z]\w+)?")
WORD_RE = re.compile(r"[A-Za-z0-9À-ſ][\w'’\-./]*")
BULLET_RE = re.compile(r"(?m)^\s*([-*•]|\d+[.)])\s+")

# a commit's subject is at most this many characters
SUBJECT_MAX = 72
# a template's steps sections: about 15 short steps
STEPS_LIMIT = 250

# report-style sections that never belong in a PR body
PR_SECTIONS = ["review fixes", "testing", "test plan", "deviations(?: from the spec)?", "what it does",
               "summary", "changes", "overview", "motivation", "background"]

TRAILER_RE = re.compile(r"(?im)^(co-authored-by|signed-off-by):.*$")
RULES_RE = re.compile(r"(?im)^\s*(\*\*|#+\s*)?suggested \.rules additions")
PR_SKIP_LINE = re.compile(r"(?i)^\s*(\[?[A-Z]+-\d+\]?(\(\S+\))?\s*$|https?://\S+\s*$|spec:|\[[A-Z]+-\d+\]:)")
PR_HEADING_RE = re.compile(r"(?im)^\s*(?:#+\s*|\*\*)(" + "|".join(PR_SECTIONS) + r")\b")
NOTES_RE = re.compile(r"(?im)^\s*\*\*notes\*\*\s*$")
BOLD_LINE_RE = re.compile(r"(?m)^\s*\*\*")
DASH_BULLET = re.compile(r"(?m)^\s*[-*]\s")

TYPE_SCOPE_RE = re.compile(r"^[a-z]+(\([^)]+\))?!?: \S")
KEY_PREFIX_RE = re.compile(r"^[A-Z][A-Z0-9]*-\d+: \S")
GENERATED_RE = re.compile(r'^(Merge |Revert "|fixup! |squash! |amend! )')

HTML_COMMENT = re.compile(r"(?s)<!--.*?-->")
CHECKLIST_LINE = re.compile(r"^\s*[-*]\s+\[[ xX]\]\s")
SECTION_HEADING = re.compile(r"(?m)^\s{0,3}#{1,6}\s+(.*?)\s*:?\s*$")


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
    if kind == "commit":
        return problems + check_commit(text, rule)
    if kind == "pr":
        if rule is not None and rule.pr_template is not None:
            split = template_sections(text, rule.pr_template)
            if split is not None:
                return problems + check_template_pr(*split)
        return problems + check_pr(text, flags)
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


def check_commit(text: str, rule: Optional[Rule]) -> List[str]:
    problems: List[str] = []
    subject, _, body = text.strip().partition("\n")
    body = TRAILER_RE.sub("", body)
    if len(subject) > SUBJECT_MAX:
        problems.append("subject is %d chars, max %d" % (len(subject), SUBJECT_MAX))
    if rule is not None and not GENERATED_RE.match(subject):
        if rule.commit_subject == "type-scope":
            if not TYPE_SCOPE_RE.match(subject):
                problems.append("subject must read `type(scope): what`, lowercase (feat(#12): add x)")
        elif rule.commit_subject == "key-prefix":
            if not KEY_PREFIX_RE.match(subject):
                problems.append("subject must read `KEY-1: what` (PROJ-1: add x)")
    n = words(body)
    if n > LIMITS["commit"]:
        problems.append("body is %d words, max %d; keep only the why, in a line or two" % (n, LIMITS["commit"]))
    return problems


def _section_key(name: str) -> str:
    return name.strip().lower()


def template_sections(text: str, t: PRTemplate) -> Optional[Tuple[str, Dict[str, str]]]:
    """Split a PR body that uses the template's headings into its prose (the text before the first heading
    and the prose sections) and each steps section by name; the template's comments and other sections are
    dropped. A section the template does not name counts as prose, heading and all, unless it holds only
    checklist items. None when no heading of the template is there."""
    kind: Dict[str, str] = {}
    for n in t.prose:
        kind[_section_key(n)] = "prose"
    for n in t.steps:
        kind[_section_key(n)] = "steps"
    text = HTML_COMMENT.sub("", text)
    heads = list(SECTION_HEADING.finditer(strip_fences(text)))
    parts = [text[:heads[0].start()] if heads else text]
    steps: Dict[str, str] = {}
    found = False
    for i, h in enumerate(heads):
        name = text[h.start(1):h.end(1)]
        end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
        body = text[h.end():end]
        k = kind.get(_section_key(name))
        if k == "prose":
            found = True
            parts.append(body)
        elif k == "steps":
            found = True
            steps[name] = body
        elif not only_checklist(body):
            parts.append(text[h.start():end])
    if not found:
        return None
    return "\n".join(parts), steps


def only_checklist(body: str) -> bool:
    """Whether every non-blank line of body is a checkbox item."""
    return all(l.strip() == "" or CHECKLIST_LINE.match(l) for l in body.split("\n"))


def strip_fences(text: str) -> str:
    """Blank fenced code blocks, keeping offsets, so a heading inside one is not taken for a section."""
    return FENCE_RE.sub(lambda m: " " * len(m.group(0)), text)


def check_template_pr(prose: str, steps: Dict[str, str]) -> List[str]:
    """The prose as any PR body, each steps section for length (its phrasing is checked with the whole text)."""
    _, flags = normalise(prose)
    problems = check_pr(prose, flags)
    for name in sorted(steps):
        n = words(steps[name])
        if n > STEPS_LIMIT:
            problems.append("%s is %d words, max %d" % (name.lower(), n, STEPS_LIMIT))
    return problems


def check_pr(text: str, flags: Dict[str, bool]) -> List[str]:
    problems: List[str] = []
    prose = RULES_RE.split(text, maxsplit=1)[0]
    kept = [l for l in prose.split("\n") if not PR_SKIP_LINE.match(l)]
    sections = sorted({m.group(1).lower() for m in PR_HEADING_RE.finditer(text)})
    if sections:
        problems.append("report-style sections (" + ", ".join(sections) +
                        "); a PR body is the ticket link plus 2-3 sentences")
    if flags["table"]:
        problems.append("table in a PR body")
    if MD_HEADING.search(strip_code(text)):
        problems.append("markdown headings in a PR body")
    m = NOTES_RE.search(text)
    if m:
        rest = "x" + text[m.end():]
        end = BOLD_LINE_RE.search(rest)
        if end:
            rest = rest[:end.start()]
        if len(DASH_BULLET.findall(rest)) > 2:
            problems.append("more than 2 Notes bullets; keep only what breaks callers or a deploy")
    n = words("\n".join(kept))
    if n > LIMITS["pr"]:
        problems.append("%d words, max %d (link, Spec line, code and .rules suggestions not counted)" % (n, LIMITS["pr"]))
    return problems
