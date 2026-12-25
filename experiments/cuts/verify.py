"""Reproduce the trial and control with the integrated single-PV switch."""

from contextlib import ExitStack
import json
import os
from bench import work, engine, run

with ExitStack() as stack:
    for mode, name in [("0", "release"), ("1", "quiet")]:
        os.environ["SKAKS_QUIET_SCOUT"] = mode
        p = engine(stack, "../release/src/skaks", False)
        rows = list(
            map(json.loads, (work / f"{name}-depth.jsonl").read_text().splitlines())
        )
        assert len(rows) == 100
        for row in rows:
            actual = run(p, row["fen"], "depth 8")
            assert actual["move"] == row["move"], row["fen"]
            for d, entry in row["depths"].items():
                assert actual["depths"][int(d)]["nodes"] == entry["nodes"], (
                    row["fen"],
                    d,
                )
        print(name, len(rows), "positions matched", flush=True)
