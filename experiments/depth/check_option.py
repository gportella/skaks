"""Verify the UCI switch against both individual search flags together."""

import os
import re
import sys
from contextlib import ExitStack
from pathlib import Path

from experiments.cuts.bench import engine, request


def probe(flags, options):
    with ExitStack() as stack:
        for key in ("SKAKS_ROOT_LMR", "SKAKS_QUIET_SCOUT"):
            os.environ.pop(key, None)
            if flags:
                os.environ[key] = "1"
        p = engine(stack, Path(sys.argv[1]).resolve(), False)
        for value in options:
            request(
                p, f"setoption name Fast Root Search value {value}\nisready", "readyok"
            )
        lines = request(p, "ucinewgame\nposition startpos\ngo depth 9", "bestmove")
        last = next(
            line for line in reversed(lines) if line.startswith("info depth 9 ")
        )
        return int(re.search(r"\bnodes (\d+)", last)[1]), lines[-1].split()[1]


base = probe(False, [])
enabled = probe(True, [])
assert base != enabled, (base, enabled)
assert probe(False, ["true"]) == enabled
assert probe(False, ["true", "false"]) == base
print("Default and reset", base, "enabled", enabled)
