"""Child process for a check file: python3 -I checkrun.py, with {"source", "lines", "indexes"} on stdin. Source is what checkfiles.scan_check passed."""
import builtins
import json
import re
import sys

try:  # memory cap; macOS often refuses RLIMIT_AS, then the 2 s limit is all there is
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (512 << 20, 512 << 20))
except Exception:
    pass


def only_re(name, *args, **kwargs):
    if name != "re":
        raise ImportError(name)
    return re


names = "len range any all enumerate min max str int bool isinstance list tuple set dict sorted reversed zip abs"
allowed = {name: getattr(builtins, name) for name in names.split()}
allowed["__import__"] = only_re

if __name__ == "__main__":
    data = json.load(sys.stdin)
    scope = {"__builtins__": allowed}
    exec(compile(data["source"], "check", "exec"), scope)
    hits = [i for i in data["indexes"] if scope["test"](data["lines"], i)]
    print(json.dumps({"hits": hits}))
