"""Check switch isolation and new-game resets on the frozen benchmark."""

import os
from contextlib import ExitStack
from experiments.cuts.bench import engine, request, run, work
import json

rows = list(map(json.loads, (work / "release-depth.jsonl").read_text().splitlines()))[
    :12
]
base = []
for option in (
    None,
    "SKAKS_PIECE_KEYS",
    "SKAKS_ALPHA_REWARDS",
    "SKAKS_KEEP_ORDERING",
    "SKAKS_CUTOFF_HISTORY",
):
    with ExitStack() as stack:
        if option:
            os.environ[option] = "1"
        p = engine(stack, "../learning/trial", False)
        if option:
            del os.environ[option]
        signatures = []
        for row in rows:
            actual = run(p, row["fen"], "depth 8")
            signatures.append((actual["move"], actual["depths"][8]["nodes"]))
            if option is None:
                assert signatures[-1] == (row["move"], row["depths"]["8"]["nodes"])
        if option is None:
            base = signatures
        print(
            option,
            sum(a != b for a, b in zip(base, signatures)),
            "changed cold searches",
        )
        if option == "SKAKS_KEEP_ORDERING":
            assert base == signatures
            for idx in [0, 1, 0]:
                request(
                    p, "position fen " + rows[idx]["fen"] + "\ngo depth 7", "bestmove"
                )
            reset = run(p, rows[0]["fen"], "depth 8")
            assert (reset["move"], reset["depths"][8]["nodes"]) == base[0]
