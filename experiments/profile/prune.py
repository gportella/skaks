"""Measure tree size and move changes against the PGO control positions."""

from contextlib import ExitStack
from pathlib import Path
import json
import os
import statistics
from experiments.cuts.bench import engine, request, run

rows = [a for a, b in json.loads(Path("build/profile/paired.json").read_text())]
flags = ["LOWER_RFP", "DEEPER_LMP", "DEEPER_FUTILITY"]
for mode in ["control", *flags, "window", "all"]:
    with ExitStack() as stack:
        for flag in flags:
            os.environ["SKAKS_" + flag] = str(int(mode in (flag, "all")))
        p = engine(stack, "../learning/prune", False)
        if mode in ("window", "all"):
            request(
                p,
                "setoption name aspiration_window_initial value 50\nisready",
                "readyok",
            )
        results = [run(p, r["fen"], "depth 9") for r in rows]
        ratios = [
            r["depths"][9]["nodes"] / a["depths"]["9"]["nodes"]
            for r, a in zip(results, rows)
        ]
        changes = sum(r["move"] != a["move"] for r, a in zip(results, rows))
        if mode == "control":
            assert not changes and set(ratios) == {1}
        print(
            mode,
            "nodes",
            sum(r["depths"][9]["nodes"] for r in results),
            "median ratio",
            round(statistics.median(ratios), 4),
            "changed",
            changes,
            flush=True,
        )
        Path("build/profile/" + mode + ".json").write_text(json.dumps(results))
