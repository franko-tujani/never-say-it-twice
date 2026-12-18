"""terse-voice.py: the entry point of the terse-voice plugin. It calls voicelib.cli.main; nothing else."""
import io
import os
import sys

# the script's real folder: called through a link, a package beside the link never loads
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
sys.dont_write_bytecode = True

from voicelib import cli  # noqa: E402

if __name__ == "__main__":
    stdin = io.TextIOWrapper(sys.stdin.buffer, encoding="utf-8", errors="replace")
    sys.exit(cli.main(sys.argv[1:], stdin, sys.stdout, sys.stderr, os.environ))
