"""terse-voice.json in the Claude folder: the rules, and which rule fits a repository.

Ports Go's config.ParseOrigin and Scope.Project, and the hook's repoInScope and splitRepo.
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import List, Mapping, Optional, Tuple

from voicelib.check import PRTemplate, Rule

FILE = "terse-voice.json"
SHAPES = ("type-scope", "key-prefix")

Match = Tuple[str, str]  # (host lower-cased, pathPrefix)
Rules = List[Tuple[List[Match], Rule]]


class ConfigError(Exception):
    """str() names the file and what is wrong, on one line."""


def claude_dir(env: Mapping[str, str]) -> Path:
    """$CLAUDE_CONFIG_DIR, else ~/.claude."""
    custom = env.get("CLAUDE_CONFIG_DIR")
    if custom:
        return Path(custom)
    return Path(os.path.expanduser("~")) / ".claude"


def _names(value: object, where: str) -> Tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ConfigError("%s: %s must be a list of heading names" % (FILE, where))
    return tuple(value)


def _template(value: object, where: str) -> PRTemplate:
    if not isinstance(value, dict):
        raise ConfigError("%s: %s must be an object with prose and steps" % (FILE, where))
    return PRTemplate(prose=_names(value.get("prose", []), where + ".prose"),
                      steps=_names(value.get("steps", []), where + ".steps"))


def _rule(item: object, n: int) -> Tuple[List[Match], Rule]:
    where = "rules[%d]" % n
    if not isinstance(item, dict):
        raise ConfigError("%s: %s must be an object" % (FILE, where))
    raw = item.get("match")
    if not isinstance(raw, list) or not raw:
        raise ConfigError("%s: %s.match must be a list with at least one entry" % (FILE, where))
    matches: List[Match] = []
    for i, m in enumerate(raw):
        host = m.get("host") if isinstance(m, dict) else None
        prefix = m.get("pathPrefix", "") if isinstance(m, dict) else None
        if not isinstance(host, str) or host == "" or not isinstance(prefix, str):
            raise ConfigError("%s: %s.match[%d] needs a host and a pathPrefix that are text" % (FILE, where, i))
        matches.append((host.lower(), prefix))
    shape = item.get("commitSubject", "")
    if shape != "" and shape not in SHAPES:
        raise ConfigError("%s: %s.commitSubject must be type-scope or key-prefix" % (FILE, where))
    template = None
    if "prTemplate" in item:
        template = _template(item["prTemplate"], where + ".prTemplate")
    return matches, Rule(commit_subject=shape, pr_template=template)


def load_rules(claude: Path) -> Rules:
    """The rules of terse-voice.json, in file order; [] when there is no file. Raises ConfigError."""
    path = claude / FILE
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    except (OSError, UnicodeDecodeError) as e:
        raise ConfigError("%s: cannot be read (%s)" % (FILE, type(e).__name__))
    try:
        doc = json.loads(text)
    except (ValueError, RecursionError):
        raise ConfigError("%s: is not valid JSON" % FILE)
    if not isinstance(doc, dict):
        raise ConfigError("%s: must hold a JSON object" % FILE)
    rules = doc.get("rules", [])
    if not isinstance(rules, list):
        raise ConfigError("%s: rules must be a list" % FILE)
    return [_rule(item, n) for n, item in enumerate(rules)]


def parse_origin(url: str) -> Optional[Tuple[str, str]]:
    """(host lower-cased, path without slashes or .git) of a git remote URL: https, ssh:// with a port,
    user:password@ and scp forms. None when it has no host or no path."""
    url = url.strip()
    i = url.find("://")
    if i >= 0:
        after = url[i + 3:]
        j = after.find("/")
        if j < 0:
            return None
        authority, rest = after[:j], after[j + 1:]
        authority = authority[authority.rfind("@") + 1:]
        k = authority.rfind(":")
        if k >= 0:
            authority = authority[:k]
    else:
        j = url.find(":")
        if j < 0:
            return None
        authority, rest = url[:j], url[j + 1:]
        authority = authority[authority.rfind("@") + 1:]
    host = authority.lower()
    path = rest.strip("/")
    if path.endswith(".git"):
        path = path[:-4]
    if path.endswith("/"):
        path = path[:-1]
    if host == "" or path == "":
        return None
    return host, path


def rule_for_origin(rules: Rules, url: str) -> Optional[Rule]:
    """The first rule with a match that fits the origin URL; a .wiki repository fits none."""
    parsed = parse_origin(url)
    if parsed is None or parsed[1].endswith(".wiki"):
        return None
    host, path = parsed
    for matches, rule in rules:
        if any(h == host and path.startswith(p) for h, p in matches):
            return rule
    return None


def _split_repo(value: str) -> Tuple[str, str]:
    """An -R value, owner/repo, host/owner/repo or a URL, as (host, path); the host may be ''."""
    v = value.strip("/")
    if v.endswith(".git"):
        v = v[:-4]
    i = v.find("://")
    if i >= 0:
        host, _, path = v[i + 3:].partition("/")
        return host, path
    parts = v.split("/", 2)
    if len(parts) == 3 and "." in parts[0]:
        return parts[0], parts[1] + "/" + parts[2]
    return "", v


def rule_for_repo(rules: Rules, value: str) -> Optional[Rule]:
    """The first rule that an -R value fits: the host when the value has one, the path always."""
    host, path = _split_repo(value)
    for matches, rule in rules:
        if any((host == "" or host.lower() == h) and path.startswith(p) for h, p in matches):
            return rule
    return None


def origin_of(directory: str) -> Optional[str]:
    """The origin URL of the repository at directory; None on any failure, within 2 seconds."""
    try:
        proc = subprocess.run(["git", "-C", directory, "remote", "get-url", "origin"], capture_output=True,
                              stdin=subprocess.DEVNULL, timeout=2)
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    url = proc.stdout.decode("utf-8", "replace").strip()
    return url or None
