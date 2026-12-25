"""Reproduce the original search against the current quiescence API."""

from pathlib import Path
import subprocess as sp

root = Path(__file__).resolve().parents[2]
revision = "3b1b8fde59ed7810f7623f506fb1eed340998ff4"


def source(path):
    code = sp.check_output(["git", "show", revision + ":" + path], cwd=root, text=True)
    if path == "src/search.cpp":
        # Before the change the caller passed misses only. A null pointer
        # on a hit triggers the old second lookup.
        code = code.replace(
            "budget.entry_tt_miss = entry_tt_miss;",
            "const TranspositionEntry miss{}; budget.entry_tt = entry_tt_miss ? &miss : nullptr;",
        )
    return code
