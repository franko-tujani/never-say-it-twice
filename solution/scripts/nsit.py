from __future__ import annotations

import datetime
import json
import os
import sys
import traceback
from typing import Callable, Dict, List

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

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
    rule = rules.find_rule(hookio.project_root({}), args[0])
    if rule is None:
        sys.stderr.write("no rule named %s\n" % args[0])
        return 1
    count = rules.bump_broken(rule)
    print("broken: %d" % count)
    if count >= 2:
        print("Propose to the person turning this rule into a block (one-word yes).")
    return 0


CLI["broke"] = cli_broke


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
