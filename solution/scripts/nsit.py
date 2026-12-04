from __future__ import annotations

import json
import os
import sys
from typing import Callable, Dict, List

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from nsitlib import hookio  # noqa: E402
from nsitlib.events import HANDLERS  # noqa: E402

# CLI verbs: name -> fn(args) -> exit code. A later task registers one with one line.
CLI: Dict[str, Callable[[List[str]], int]] = {}


def run_hook(event: str) -> int:
    """Hook path: fails open. Any error is logged, nothing is printed, exit 0."""
    try:
        # Test-only hook: lets tests prove the fail-open wrapper works.
        if os.environ.get("NSIT_TEST_RAISE") == event:
            raise RuntimeError("NSIT_TEST_RAISE for " + event)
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
    if name in HANDLERS or os.environ.get("NSIT_TEST_RAISE") == name:
        return run_hook(name)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
