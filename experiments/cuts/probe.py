"""Measure the TT handoff using interleaved depth-eight searches."""

from bench import work, run, engine
from contextlib import ExitStack
from statistics import median
import json
import random

with ExitStack() as stack:
    engines = [engine(stack, name, False) for name in ("preprobe", "reuse")]
    inputs = list(
        map(json.loads, (work / "release-depth.jsonl").read_text().splitlines())
    )
    timings = [[[] for _ in engines] for row in inputs]
    for repeat in range(4):
        for i, row in enumerate(inputs):
            for j in (0, 1) if (repeat + i) % 2 == 0 else (1, 0):
                actual = run(engines[j], row["fen"], "depth 8")
                assert row["move"] == actual["move"]
                for d, entry in row["depths"].items():
                    assert actual["depths"][int(d)]["nodes"] == entry["nodes"]
                timings[i][j].append(actual["ms"])
    (work / "probe.json").write_text(json.dumps(timings))
    savings = [100 * (1 - median(b) / median(a)) for a, b in timings]
    rng = random.Random(2222)
    resamples = sorted(
        median(rng.choices(savings, k=len(inputs))) for _ in range(10000)
    )
    print("Paired median saving (%)", median(savings), resamples[250], resamples[9749])
