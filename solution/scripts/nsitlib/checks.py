from __future__ import annotations

import fnmatch
import functools
import json
import os
import re
import subprocess
from difflib import SequenceMatcher
from datetime import date
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from .hookio import data_dir
from .match import command_segments, glob_to_regex
from .checkfiles import CHECKS_DIR, check_problems
from .rules import Rule, _header_end, load_rules
from .state import ProjectState, session_number

NOTE_INTRO = ("nsit housekeeping. Bring these to the person as one proposal early in this session; "
              "change nothing without a yes. If a listed line already says the path is gone, "
              "it is still true, so leave it out of the proposal:")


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


def _on_first_parent_line(root: Path, ref: str, target: str) -> bool:
    """True when ref is a commit of the target's own line (first parents only): a branch that has no work
    of its own yet, or was fast-forwarded. A merge commit brings a branch in as a second parent instead."""
    tip = _git(root, "rev-parse", "--verify", "--quiet", ref)
    line = _git(root, "rev-list", "--first-parent", "--max-count=5000", target)
    if tip is None or line is None or tip.returncode != 0 or line.returncode != 0:
        return True  # can't tell: not for sure
    return tip.stdout.strip() in line.stdout.split()


def _merged_reason(root: Path, branch: str, for_sure: bool = False) -> Optional[str]:
    """Why the branch counts as merged, or None. With for_sure, only a merge git can prove counts: a branch
    that is missing, or has no work of its own, may never have been merged at all."""
    default = default_branch(root)
    if default is None or branch == default:
        return None
    refs = _branch_refs(root, branch)
    if refs is None:
        return None
    if not refs:
        return None if for_sure else "branch %s is gone" % branch
    target = next((r for r in _branch_refs(root, default) or [] if r.startswith("refs/heads/")), None)
    if target is None:
        target = "refs/remotes/origin/" + default
    # a local branch decides alone; otherwise any remote-tracking copy that is merged counts
    candidates = ["refs/heads/" + branch] if "refs/heads/" + branch in refs else refs
    for ref in candidates:
        if _is_ancestor(root, ref, target):
            if not for_sure or not _on_first_parent_line(root, ref, target):
                return "branch %s is merged" % branch
        elif _squashed_into(root, ref, target):
            return "branch %s is merged" % branch
    return None


MAX_SQUASH_FILES = 200


def _squashed_into(root: Path, ref: str, target: str) -> bool:
    """True when every file the branch changed reads the same on the target: a squash merge leaves the
    branch unmerged in git's eyes though its work is all there."""
    base = _git(root, "merge-base", ref, target)
    if base is None or base.returncode != 0 or not base.stdout.strip():
        return False
    changed = _git(root, "-c", "core.quotepath=off", "diff", "--no-renames", "--name-only", "-z",
                   base.stdout.strip(), ref, "--")
    if changed is None or changed.returncode != 0:
        return False
    files = [f for f in changed.stdout.split("\0") if f]
    if not files or len(files) > MAX_SQUASH_FILES:
        return False
    same = _git(root, "--literal-pathspecs", "diff", "--no-renames", "--quiet", target, ref, "--", *files)
    return same is not None and same.returncode == 0


def _date_reason(value: object, today: date) -> Optional[str]:
    try:
        limit = date.fromisoformat(str(value))
    except ValueError:
        return None
    return "date %s has passed" % value if today >= limit else None


def today() -> date:
    """Today's date; the NSIT_TODAY environment variable (YYYY-MM-DD) overrides it in tests."""
    try:
        return date.fromisoformat(os.environ.get("NSIT_TODAY", ""))
    except ValueError:
        return date.today()


def ended(rule: Rule, root: Path, today: date, for_sure: bool = False) -> Optional[str]:
    """Why the rule ended, or None. The first met key of `until` wins. With for_sure, a `merged` branch
    counts only when git can prove the merge: that decides whether a rule still blocks, where a wrong
    "ended" would switch a rule off."""
    for key, value in (rule.until or {}).items():
        reason = None
        if key == "date":
            reason = _date_reason(value, today)
        elif key == "merged" and isinstance(value, str) and value:
            reason = _merged_reason(root, value, for_sure)
        elif key == "exists" and isinstance(value, str) and value:
            reason = "%s exists" % value if (root / value).exists() else None
        elif key == "gone" and isinstance(value, str) and value:
            reason = "%s is gone" % value if not (root / value).exists() else None
        if reason:
            return reason
    return None


# --- stale rules and lines ---------------------------------------------------

MAX_WALKED_FILES = 20000
NODE_MANAGERS = ("npm", "pnpm", "yarn", "bun")
NODE_SHORTCUTS = ("test", "build")  # not `start`: with no start script npm runs `node server.js`
# The package managers' own subcommands: `pnpm outdated` runs no script.
NODE_BUILTINS = {"install", "add", "remove", "i", "ci", "exec", "dlx", "x", "why", "publish",
                 "init", "create", "update", "upgrade", "link", "unlink", "outdated", "audit", "store",
                 "env", "info", "up", "list", "ls", "prune", "dedupe", "rebuild", "import", "patch",
                 "pack", "config", "cache", "login", "logout", "whoami", "version", "versions", "bin",
                 "root", "set", "get", "node", "workspace", "workspaces", "global", "run", "licenses",
                 "fetch", "deploy", "setup", "self-update", "plugin", "npm", "constraints", "explain"}
# every name on a rule line, so `lint fmt:` gives both; `bin/app:` counts too
MAKE_RULE = re.compile(r"^([A-Za-z0-9_./ -]+?)\s*:(?!=)", re.MULTILINE)
MAKE_FLAGS_WITH_VALUE = {"-C", "-f", "-j", "-I", "-o", "-W", "-l", "--jobs", "--directory", "--file"}
MAKEFILE_NAMES = ("Makefile", "makefile", "GNUmakefile")
BACKTICKED = re.compile(r"`([^`\n]+)`")
FILE_EXTENSION = re.compile(r"\.[A-Za-z0-9]{1,6}$")
GLOB_CHARS = "<>*?[{"
COMMON_EXTENSIONS = {"md", "txt", "json", "yaml", "yml", "toml", "js", "ts", "tsx", "jsx", "py", "go",
                     "rs", "rb", "java", "cs", "sh", "sql", "css", "scss", "html", "env", "lock",
                     "cfg", "ini", "xml", "nix"}


@functools.lru_cache(maxsize=8)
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


MAX_MANIFESTS = 200


def _package_scripts(root: Path, files: Optional[List[str]] = None) -> Optional[List[str]]:
    """Script names of every package.json in the project, so a workspace's or a subfolder's scripts count;
    None when there is none to judge by."""
    names = sorted((f for f in (project_files(root) if files is None else files)
                    if f == "package.json" or f.endswith("/package.json")),
                   key=lambda f: (f.count("/"), f))[:MAX_MANIFESTS]  # the root's first
    found: Optional[List[str]] = None
    for name in names:
        try:
            scripts = json.loads((root / name).read_text(encoding="utf-8")).get("scripts")
        except (OSError, ValueError, AttributeError):
            continue
        found = (found or []) + (list(scripts) if isinstance(scripts, dict) else [])
    return found


def _make_targets(root: Path, files: Optional[List[str]] = None) -> Optional[List[str]]:
    """Targets of every makefile in the project (included `.mk` files too); None when there is no makefile
    or one has pattern rules, which can make any target."""
    names = [f for f in (project_files(root) if files is None else files)
             if f.rsplit("/", 1)[-1] in MAKEFILE_NAMES or f.endswith(".mk")][:MAX_MANIFESTS]
    if not any(f.rsplit("/", 1)[-1] in MAKEFILE_NAMES for f in names):
        return None
    targets: List[str] = []
    for name in names:
        try:
            text = (root / name).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for line in MAKE_RULE.findall(text):
            targets += line.split()
    return None if any("%" in t for t in targets) else targets


def _node_script_name(words: List[str]) -> Optional[str]:
    """The package.json script a `npm|pnpm|yarn|bun ...` command runs, or None."""
    if words[0] not in NODE_MANAGERS or len(words) < 2:
        return None
    if words[1] == "run":  # `pnpm run -r build`: the script is the first word that is not a flag
        return next((w for w in words[2:] if not w.startswith("-")), None)
    if words[0] == "bun":  # bun's own commands (`bun test`, `bun i`) are not scripts
        return None
    if words[1] in NODE_SHORTCUTS:
        return words[1]
    if words[0] != "npm" and words[1] not in NODE_BUILTINS and not words[1].startswith("-"):
        return words[1]
    return None


def _stale_command(words: List[str], segment: str, root: Path) -> Optional[str]:
    """Why a package script or make target the command names is gone, or None."""
    name = _node_script_name(words)
    if name is not None:
        scripts = _package_scripts(root)
        if scripts is not None and not any(fnmatch.fnmatchcase(s, name) for s in scripts):
            return 'command "%s" names no package.json script' % segment
    if words[0] == "make":
        target = _make_target_word(words[1:])
        targets = _make_targets(root) if target is not None else None
        if targets is not None and not any(fnmatch.fnmatchcase(t, target) for t in targets):
            return 'make target "%s" doesn\'t exist' % target
    return None


def _make_target_word(args: List[str]) -> Optional[str]:
    """The first target a `make ...` names: not a flag, not a flag's value (`-j 4`, `-C sub`), not VAR=x."""
    skip = False
    for arg in args:
        if skip:
            skip = False
        elif arg in MAKE_FLAGS_WITH_VALUE:
            skip = True
        elif not arg.startswith("-") and "=" not in arg:
            return arg
    return None


def _stale_segment(segment: str, root: Path) -> Optional[str]:
    words = segment.split()
    if not words:
        return None
    reason = _stale_command(words, segment, root)
    if reason:
        return reason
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
    history: Optional[History] = None
    for glob in rule.paths:
        matcher = glob_to_regex(glob)
        if any(matcher.match(f) for f in files or []):
            continue
        # stale only when git once had files there: a rule for a folder that is still to come,
        # or for a file outside the project, has nothing to be out of date with
        if history is None:
            history = _path_history(root) or {}
        if any(matcher.match(old) for old in history):
            reasons.append('paths "%s" match no file' % glob)
    # a command the rule forbids (breaks-if run) is allowed not to exist: "run make unit, not make test"
    for entry in rule.commands:
        if entry in rule.breaks_run:
            continue
        for segment in command_segments(entry):
            if segment.split()[:1] == ["cd"]:
                break  # what follows runs in another folder: its files and scripts are not judged from here
            reason = _stale_segment(segment, root)
            if reason:
                reasons.append(reason)
    return reasons


# Words that say a path is gone. A weak word counts only right before the token ("has no `x`");
# a strong one counts anywhere in the token's own clause.
WEAK_BEFORE = re.compile(r"\b(?:no longer|no|not|without|instead of)\s*$", re.IGNORECASE)
STRONG = re.compile(r"\b(?:removed|deleted|gone|dropped|replaced|moved|renamed|no longer exists"
                    r"|none yet|not yet|comes? back|will be (?:added|created)|planned)\b", re.IGNORECASE)
CLAUSE_END = ".;:!?\u2014()"


def _says_gone(line: str, token: str) -> bool:
    """Does the line say the path is gone every time it names it?

    Only the token's own clause counts, so text up to the nearest . ; : ! ? \u2014 ( ) on each side.
    Code spans are blanked out first, keeping positions: words inside backticks are names
    (`gone.py` says nothing)."""
    masked = re.sub(r"`[^`]*`", lambda m: " " * len(m.group()), line)
    found = [m.span() for m in re.finditer(re.escape("`" + token + "`"), line)]
    return bool(found) and all(_clause_says_gone(masked, start, end) for start, end in found)


def _clause_says_gone(masked: str, start: int, end: int) -> bool:
    clause_start = max(masked.rfind(c, 0, start) for c in CLAUSE_END) + 1
    ends = [i for i in (masked.find(c, end) for c in CLAUSE_END) if i >= 0]
    before = masked[clause_start:start]
    after = masked[end:min(ends) if ends else len(masked)]
    return bool(WEAK_BEFORE.search(before) or STRONG.search(before) or STRONG.search(after))


def _stale_tokens(path: Path, root: Path, rel: str, skip_header: bool) -> List[Tuple[str, int, str, str]]:
    """(file, line, token, claimed path) of each backticked path that is neither at the root nor next to the file."""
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
                if not claimed or (root / claimed).exists() or (path.parent / claimed).exists():
                    continue
                if not _says_gone(lines[number], token):
                    items.append((rel, number + 1, token, claimed))
    return items


def _path_tails(files: List[str]) -> Set[str]:
    """Every listed file and directory, and each tail of them that starts after a "/".

    `src/a/b.rs` gives `src/a/b.rs`, `a/b.rs`, `b.rs`, and the directories `src/a`, `a`, `src`."""
    tails: Set[str] = set()
    folders: Set[str] = set()
    for f in files:
        parts = f.split("/")
        tails.update("/".join(parts[i:]) for i in range(len(parts)))
        folders.update("/".join(parts[:j]) for j in range(1, len(parts)))
    for folder in folders:
        parts = folder.split("/")
        tails.update("/".join(parts[i:]) for i in range(len(parts)))
    return tails


def _claimed_file(token: str, root: Path) -> Optional[str]:
    """The path a backticked token claims to name, or None when it reads as prose or code."""
    if " " in token or "://" in token or token[0] in "-$@~/" or any(c in token for c in GLOB_CHARS + "()="):
        return None
    token = re.split(r"#|:\d", token, maxsplit=1)[0]
    if not token or FILE_EXTENSION.fullmatch(token.rsplit("/", 1)[-1]):
        return None  # nothing, or only an extension such as `.rs`
    ext = FILE_EXTENSION.search(token.rstrip("/") if token.endswith("/") else token)
    extension = ext.group(0)[1:] if ext and not token.endswith("/") else ""
    if "/" not in token:
        return token if extension.lower() in COMMON_EXTENSIONS else None
    first = token.split("/", 1)[0]
    if token.endswith("/") or (extension and re.search("[A-Za-z]", extension)) or (root / first).is_dir():
        return token
    return None


# old path -> (kind, new path, short sha); the newest event of each path
History = Dict[str, Tuple[str, Optional[str], str]]
MAX_HOPS = 10


@functools.lru_cache(maxsize=8)
def _path_history(root: Path) -> Optional[History]:
    """Paths git history shows as deleted or renamed away; None when git can't say."""
    log = _git(root, "-c", "core.quotepath=off", "log", "--diff-filter=DR", "-M",
               "--relative", "--name-status", "--pretty=format:%h", "HEAD", "--")
    if log is None or log.returncode != 0:
        return None
    history: History = {}
    sha = ""
    for line in log.stdout.splitlines():  # newest commit first, so the first event of a path wins
        columns = line.split("\t")
        if len(columns) == 1:
            sha = line.strip() or sha
        elif columns[0] == "D" and len(columns) == 2:
            history.setdefault(columns[1], ("deleted", None, sha))
        elif columns[0].startswith("R") and len(columns) == 3:
            history.setdefault(columns[1], ("moved", columns[2], sha))
    return history


def _last_event(history: History, claimed: str) -> Optional[Tuple[str, str, Optional[str], str]]:
    """(path, kind, new path, sha) of the newest event for a path equal to claimed or ending in /claimed."""
    if claimed in history:
        kind, new, sha = history[claimed]
        return claimed, kind, new, sha
    for old, (kind, new, sha) in history.items():
        if old.endswith("/" + claimed):
            return old, kind, new, sha
    return None


def _history_reason(claimed: str, history: History, tails: Set[str], root: Path) -> Optional[str]:
    """Why a path that is not here is stale, or None when git never had it."""
    event = _last_event(history, claimed)
    if event is None:
        return _folder_reason(claimed, history)
    _, kind, new, sha = event
    for _ in range(MAX_HOPS):
        if kind == "deleted" or new is None:
            return "was deleted (%s)" % sha
        if new in tails or (root / new).exists():
            break
        further = _last_event(history, new)
        if further is None:
            break
        _, kind, next_new, next_sha = further
        if kind == "moved":
            new, sha = next_new, next_sha
        else:
            return "was deleted (%s)" % next_sha
    return "moved to `%s` (%s)" % (new, sha)


def _folder_reason(claimed: str, history: History) -> Optional[str]:
    """Why a folder that is not here is stale: every file git had under it was moved or deleted."""
    under = [(old, event) for old, event in history.items() if ("/" + claimed + "/") in ("/" + old)]
    if not under:
        return None
    sha = under[0][1][2]  # history is newest first
    homes = set()
    for old, (kind, new, _) in under:
        tail = ("/" + old)[("/" + old).index("/" + claimed + "/") + len(claimed) + 1:]  # "/Button.tsx"
        if kind != "moved" or new is None or not new.endswith(tail):
            return "was deleted (%s)" % sha
        homes.add(new[:len(new) - len(tail)])
    return "moved to `%s/` (%s)" % (homes.pop(), sha) if len(homes) == 1 else "was deleted (%s)" % sha


def stale_lines(root: Path, rules: Optional[List[Rule]] = None,
                files: Optional[List[str]] = None) -> List[str]:
    """Backticked paths in CLAUDE.md and rule bodies that git history shows were moved or deleted.

    A path counts as present when it is at the root, next to the file that names it, or is the
    tail of a project file or directory: `lib.rs` for `app/src/lib.rs`. A path that is not present
    is reported only if it was once in the repo; with no git history nothing is reported."""
    if rules is None:
        rules = load_rules(root)[0]
    missing: List[Tuple[str, int, str, str]] = []
    for rel in ("CLAUDE.md", ".claude/CLAUDE.md"):
        missing += _stale_tokens(root / rel, root, rel, skip_header=False)
    for rule in rules:
        missing += _stale_tokens(rule.path, root, rule.rel, skip_header=True)
    if not missing:
        return []
    history = _path_history(root)
    if history is None:
        return []
    tails = _path_tails(project_files(root) if files is None else files)
    items: List[str] = []
    for rel, line, token, claimed in missing:
        claimed = _strip_dot_slash(claimed).rstrip("/")
        if claimed in tails:
            continue
        why = _history_reason(claimed, history, tails, root)
        item = "%s:%d: `%s` %s" % (rel, line, token, why)
        if why and item not in items:
            items.append(item)
    return items


def _strip_dot_slash(path: str) -> str:
    return path[2:] if path.startswith("./") else path


SHELL_FENCES = ("", "bash", "sh", "shell", "console")
TRAILING_COMMENT = re.compile(r"\s+#.*$")
CLAUDE_MD_FILES = ("CLAUDE.md", ".claude/CLAUDE.md")


def claude_md_commands(root: Path, rel: str) -> List[Tuple[int, str]]:
    """(1-based line, command) of each command a CLAUDE.md writes.

    Commands are inline code spans of two or more words outside fences, and each line inside an
    untagged, bash, sh, shell or console fence. A leading `$ ` and a trailing ` # comment` are dropped."""
    try:
        lines = (root / rel).read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return []
    found: List[Tuple[int, str]] = []
    fence: Optional[str] = None
    for number, line in enumerate(lines, 1):
        stripped = line.strip()
        if stripped.startswith("```"):
            fence = None if fence is not None else stripped[3:].strip().lower()
            continue
        if fence is None:
            texts = BACKTICKED.findall(line)
        elif fence in SHELL_FENCES:
            texts = [stripped]
        else:
            continue
        for text in texts:
            text = TRAILING_COMMENT.sub("", text.strip())
            if text.startswith("$ "):
                text = text[2:].strip()
            if len(text.split()) >= 2:
                found.append((number, text))
    return found


def stale_command_lines(root: Path) -> List[str]:
    """Package scripts and make targets that commands in CLAUDE.md name but the project lacks."""
    items: List[str] = []
    for rel in CLAUDE_MD_FILES:
        for number, command in claude_md_commands(root, rel):
            for segment in command_segments(command):
                words = segment.split()
                if not words or any(c in segment for c in GLOB_CHARS):
                    continue
                if any("/" in w or FILE_EXTENSION.search(w) for w in words[1:]):
                    continue
                reason = _stale_command(words, segment, root)
                item = "%s:%d: %s" % (rel, number, reason)
                if reason and item not in items:
                    items.append(item)
    return items


# --- duplicates and length ---------------------------------------------------

MIN_LINE = 20
SIMILAR = 0.85
MAX_PAIRS = 10
LENGTH_GAP = 0.74
LONG_LINES = 200
BULLET = re.compile(r"^\s*(?:[-*+]|\d+\.)\s+")


def _normalise(text: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", "", text.lower()).split())


def _claude_md_candidates(root: Path, rel: str) -> List[Tuple[str, str]]:
    """(label, normalised text) of each prose line of a CLAUDE.md.

    Not prose: fenced code, headings, HTML comments and table rows."""
    try:
        lines = (root / rel).read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return []
    found, in_fence = [], False
    for number, line in enumerate(lines, 1):
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
        elif not in_fence and not line.lstrip().startswith(("#", "<!--", "|")):
            text = BULLET.sub("", line).strip()
            if len(text) >= MIN_LINE:
                found.append(("%s:%d" % (rel, number), _normalise(text)))
    return found


def _rule_candidate(rule: Rule) -> Optional[Tuple[str, str]]:
    """The rule's text, labelled with its line number in the file."""
    text = BULLET.sub("", rule.text).strip()
    if len(text) < MIN_LINE:
        return None
    offset = next(i for i, line in enumerate(rule.body.splitlines()) if line.strip())
    return "%s:%d" % (rule.rel, rule.body_line + offset), _normalise(text)


SMALL_WORDS = {"the", "a", "an", "to", "of", "and", "or", "in", "on", "for", "is", "are", "be", "with",
               "please", "always", "must", "should", "do", "it", "that", "this"}


def _differ_in_a_word(a: str, b: str) -> bool:
    """Two lines that differ in a word that carries meaning (`unit` or `e2e`) say different things."""
    return bool((set(a.split()) ^ set(b.split())) - SMALL_WORDS)


def duplicates(root: Path, rules: List[Rule]) -> List[str]:
    """Pairs of near-identical lines across CLAUDE.md files and rule texts, at most ten."""
    candidates = [c for rel in ("CLAUDE.md", ".claude/CLAUDE.md") for c in _claude_md_candidates(root, rel)]
    candidates += [c for c in map(_rule_candidate, rules) if c]
    pairs: List[str] = []
    for i, (label_a, a) in enumerate(candidates):
        matcher = SequenceMatcher(None)
        matcher.set_seq2(a)  # seq2 is the one SequenceMatcher indexes, so set it once per outer line
        for label_b, b in candidates[i + 1:]:
            if min(len(a), len(b)) < LENGTH_GAP * max(len(a), len(b)):
                continue  # ratio <= 2*min/(la+lb), which cannot reach 0.85 at this length gap
            matcher.set_seq1(b)
            if (matcher.real_quick_ratio() >= SIMILAR and matcher.quick_ratio() >= SIMILAR
                    and matcher.ratio() >= SIMILAR and not _differ_in_a_word(a, b)):
                pairs.append("%s \u2248 %s" % (label_a, label_b))
                if len(pairs) == MAX_PAIRS:
                    return pairs
    return pairs


def long_claude_md(root: Path) -> List[str]:
    """One item per CLAUDE.md of more than 200 lines."""
    items = []
    for rel in ("CLAUDE.md", ".claude/CLAUDE.md"):
        try:
            count = len((root / rel).read_text(encoding="utf-8").splitlines())
        except (OSError, UnicodeDecodeError):
            continue
        if count > LONG_LINES:
            items.append("%s: %s has %d lines (over %d); propose moving scoped parts into rule files"
                         % (rel, rel, count, LONG_LINES))
    return items


def check_label(rule: Rule) -> str:
    """The file that checks the rule: its `backed-by`, else its agent check under .claude/checks/, else ''."""
    if rule.backed_by:
        return rule.backed_by
    return CHECKS_DIR + "/" + rule.breaks_check if rule.breaks_check else ""


def _backed(rule: Rule) -> str:
    label = check_label(rule)
    return "; backed by " + label if label else ""


UNUSED_SESSIONS = 20
UNUSED_DAYS = 14


def unused_rules(root: Path, rules: List[Rule], today: date) -> List[str]:
    """Scoped rules with no hit in the last 20 sessions that were said at least 14 days ago.

    Says nothing until 20 sessions have been recorded; global rules load every session, so never count."""
    project = ProjectState.load(data_dir(), root)
    n = session_number(project)
    since = (project.counts.get("sessions") or {}).get("since")
    if not isinstance(since, int) or n - since < UNUSED_SESSIONS:
        return []
    items = []
    for rule in rules:
        if not (rule.paths or rule.commands):
            continue
        try:
            said = date.fromisoformat(str(rule.fields.get("said-on")))
        except ValueError:
            continue
        hit = (project.counts.get("hit:" + rule.slug) or {}).get("session")
        recent = isinstance(hit, int) and n - hit < UNUSED_SESSIONS
        if not recent and (today - said).days >= UNUSED_DAYS:
            items.append("%s: no use in the last %d sessions%s" % (rule.rel, UNUSED_SESSIONS, _backed(rule)))
    return items


def housekeeping(root: Path, today: date) -> Optional[str]:
    """The note for session start, or None when there is nothing to bring up."""
    rules, unreadable = load_rules(root)
    files = project_files(root) if any(r.paths for r in rules) else None
    stale = [r.rel + ": " + why for r in rules for why in stale_rule(r, root, files)]
    sections: List[Tuple[str, List[str]]] = [
        ("Ended:", [r.rel + ": " + why + _backed(r) for r in rules for why in [ended(r, root, today)] if why]),
        ("Stale:", stale + stale_lines(root, rules, files) + stale_command_lines(root)),
        ("Duplicates:", duplicates(root, rules)),
        ("Long:", long_claude_md(root)),
        ("Unused:", unused_rules(root, rules, today)),
        ("Unreadable:", ["%s: header can't be read" % rel for rel in unreadable] + check_problems(root, rules)),
    ]
    lines = [NOTE_INTRO]
    for title, items in sections:
        if items:
            lines.append(title)
            lines += ["- " + item for item in items]
    return "\n".join(lines) if len(lines) > 1 else None
