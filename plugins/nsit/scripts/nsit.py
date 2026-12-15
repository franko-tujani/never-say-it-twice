from __future__ import annotations

import datetime
import json
import os
import re
import sys
import traceback
from typing import Callable, Dict, List

# the script's real folder: called through a link, or a path with .., a package beside the link never loads
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))

# Only the standard library is imported at module level, so an import error in
# nsitlib (a broken handler module, say) is caught by the fail-open wrapper below.

# CLI verbs: name -> fn(args) -> exit code. A later task registers one with one line.
CLI: Dict[str, Callable[[List[str]], int]] = {}


def cli_broke(args: List[str]) -> int:
    """`nsit.py broke <slug>`: count one break of a rule; at 2 or more, propose a block."""
    from nsitlib import hookio, rules
    if not args:
        sys.stderr.write("usage: nsit.py broke <slug>\n")
        return 1
    rule = rules.find_rule(hookio.cli_project_root(), args[0])
    if rule is None:
        sys.stderr.write("no rule named %s\n" % args[0])
        return 1
    count = rules.bump_broken(rule)
    print("broken: %d" % count)
    if count >= 2:
        print("Propose to the person turning this rule into a block (one-word yes).")
    return 0


CLI["broke"] = cli_broke


def _cell(text: str) -> str:
    return text.replace("|", "\\|")


def _shorten(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit - 1] + "…"


def _paths(paths: List[str], limit: int = 60) -> str:
    """Whole entries up to the limit, then ", +N more"; a first entry over the limit is cut first."""
    shown = ""
    for count, path in enumerate(paths):
        joined = shown + ", " + path if shown else path
        if len(joined) > limit:
            if not shown:
                path = _shorten(path, limit)
                return "%s, +%d more" % (path, len(paths) - 1) if len(paths) > 1 else path
            return "%s, +%d more" % (shown, len(paths) - count)
        shown = joined
    return shown


def _scope(rule) -> str:
    parts = [_paths(rule.paths), _paths(rule.commands)]
    return " · ".join(p for p in parts if p) or "everywhere"


def _ends(rule) -> str:
    return ", ".join("%s: %s" % item for item in (rule.until or {}).items()) or "—"


def cli_list(args: List[str]) -> int:
    """`nsit.py list`: a Markdown table of every rule in .claude/rules/ and .claude/learned/."""
    from nsitlib import checks, hookio, rules
    root = hookio.cli_project_root()
    found, unreadable = rules.load_rules(root)
    if not found:
        print("No rules kept yet.")
    else:
        files = checks.project_files(root) if any(r.paths for r in found) else None
        today = checks.today()
        print("| Rule | Where | Scope | Ends | Broken | Blocked | Check | Flags |")
        print("|---|---|---|---|---|---|---|---|")
        # .claude/rules/ first, then .claude/learned/, the order the files are described in
        for rule in sorted(found, key=lambda r: (r.rel.startswith(".claude/learned/"), r.rel)):
            flags = []
            if checks.ended(rule, root, today):
                flags.append("ended")
            if checks.stale_rule(rule, root, files):
                flags.append("stale")
            cells = [_shorten(re.sub(r"^#+\s+", "", rule.text), 80), rule.rel, _scope(rule), _ends(rule), str(rule.broken),
                     "yes" if rule.block else "no", checks.check_label(rule) or "—", ", ".join(flags)]
            print("| " + " | ".join(_cell(c) for c in cells) + " |")
    if unreadable:
        print("\nUnreadable: " + ", ".join(unreadable))
    return 0


CLI["list"] = cli_list


CHECKABLE_UNTIL = ("date", "merged", "exists", "gone")


def cli_until_check(args: List[str]) -> int:
    """`nsit.py until-check <key> <value>`: would a rule with this `until` still hold today?

    The skill asks before it writes `merged:`, since a branch already merged, or with no commits of
    its own yet, would end the rule at once. Same check SessionStart runs.
    """
    from nsitlib import checks, hookio, rules
    if len(args) != 2 or args[0] not in CHECKABLE_UNTIL:
        sys.stderr.write("usage: nsit.py until-check date|merged|exists|gone <value>\n")
        return 1
    root = hookio.cli_project_root()
    probe = rules.Rule(root, "", "", {"until": {args[0]: args[1]}})
    reason = checks.ended(probe, root, checks.today())
    print("ended: " + reason if reason else "live")
    return 0


CLI["until-check"] = cli_until_check


def cli_keep(args: List[str]) -> int:
    """`nsit.py keep --text ... --why ...`: write a new rule file from flags. A refusal writes nothing."""
    from nsitlib import hookio, keep
    try:
        print(keep.keep(hookio.cli_project_root(), keep.parse_args(args)))
    except keep.Refused as exc:
        sys.stderr.write("%s\n" % exc)
        return 1
    return 0


CLI["keep"] = cli_keep


def cli_drop(args: List[str]) -> int:
    """`nsit.py drop <slug>`: delete a rule file, and its check when no other rule names it."""
    from nsitlib import hookio, keep
    try:
        if len(args) != 1:
            raise keep.Refused("nsit drop: give one rule name")
        print(keep.drop(hookio.cli_project_root(), args[0]))
    except keep.Refused as exc:
        sys.stderr.write("%s\n" % exc)
        return 1
    return 0


CLI["drop"] = cli_drop


def _log_fallback(exc: BaseException, event: str) -> None:
    """Minimal errors.log writer that does not depend on nsitlib. Never raises."""
    try:
        raw = os.environ.get("CLAUDE_PLUGIN_DATA")
        path = raw or os.path.join(os.path.expanduser("~"), ".claude", "plugins", "data", "nsit")
        os.makedirs(path, exist_ok=True)
        stamp = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
        trace = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        with open(os.path.join(path, "errors.log"), "a", encoding="utf-8") as fh:
            fh.write("%s %s\n%s\n" % (stamp, event, trace))
    except BaseException:
        pass


def run_hook(event: str) -> int:
    """Hook path: fails open. Any error is logged, nothing is printed, exit 0."""
    try:
        from nsitlib import hookio
        from nsitlib.events import HANDLERS
    except BaseException as exc:
        _log_fallback(exc, event)
        return 0
    try:
        # Test-only hook: lets tests prove the fail-open wrapper works.
        if os.environ.get("NSIT_TEST_RAISE") == event:
            raise RuntimeError("NSIT_TEST_RAISE for " + event)
        if event not in HANDLERS:
            return 0
        payload = hookio.read_payload(sys.stdin)
        result = HANDLERS[event](payload, hookio.project_root(payload))
        if result is not None:
            sys.stdout.write(json.dumps(result))
    except BaseException as exc:
        hookio.log_error(exc, event)
    return 0


def main(argv: List[str]) -> int:
    name = argv[1] if len(argv) > 1 else ""
    if name in CLI:
        return CLI[name](argv[2:])
    if not name:
        return 0
    return run_hook(name)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
