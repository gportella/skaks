from collections import Counter
import json
from pathlib import Path
from statistics import median
import sys

work = Path(__file__).resolve().parents[2] / "build/cuts"


def load(name, mode):
    rows = list(
        map(json.loads, (work / f"{name}-{mode}.jsonl").read_text().splitlines())
    )
    assert len(rows) == len(set(r["fen"] for r in rows)) == 100
    return rows


for name in sys.argv[1:] or ["release", "sable"]:
    rows = load(name, "depth")
    stats = load("metered" if name == "sable" else name, "stats")
    equal = (work / f"{name}-equal.jsonl").exists()
    timed = (
        load(name, "equal" if equal else "time")
        if equal or name in ("release", "sable")
        else rows
    )
    assert (
        [r["fen"] for r in rows]
        == [r["fen"] for r in timed]
        == [r["fen"] for r in stats]
    )
    diff = sum(
        a["move"] != b["move"] or a["depths"]["8"]["nodes"] != b["depths"]["8"]["nodes"]
        for a, b in zip(rows, stats)
    )
    last = [
        [v for v in r["depths"].values() if not equal or v["time"] <= 150][-1]
        for r in timed
    ]
    print(
        name,
        "timed med wall ms, depth, sel, nps",
        median(r["ms"] for r in timed),
        *[median(x[k] for x in last) for k in ("depth", "seldepth", "nps")],
    )
    print(
        "D8 mismatch",
        diff,
        "nodes/depth",
        [median(r["depths"][str(i)]["nodes"] for r in rows) for i in range(1, 9)],
    )
    print(
        "growth",
        median(
            (r["depths"]["8"]["nodes"] / r["depths"]["5"]["nodes"]) ** (1 / 3)
            for r in rows
        ),
        "median d8 internal ms",
        median(r["depths"]["8"]["time"] for r in rows),
    )
    total = sum(r["depths"]["8"]["nodes"] for r in rows)
    c = Counter()
    for r in stats:
        c.update(r["stats"])
    print("total nodes", total, "q", c["q_nodes"], "eval", c["eval_calls"])
    if name in ("release", "sable"):
        actual = load("count", "stats") if name == "release" else stats
        assert all(
            a["fen"] == b["fen"]
            and a["move"] == b["move"]
            and a["depths"]["8"]["nodes"] == b["depths"]["8"]["nodes"]
            for a, b in zip(rows, actual)
        )
        calls = sum(
            row["stats"]["nnue_calls" if name == "release" else "eval_calls"]
            for row in actual
        )
        ms = sum(row["depths"]["8"]["time"] for row in rows)
        print(
            "network calls",
            calls,
            "D8 engine ms",
            ms,
            "calls per search second",
            round(calls * 1000 / ms),
        )
    else:
        baseline = load("release", "depth")
        print(
            "different moves",
            sum(r["move"] != b["move"] for r, b in zip(rows, baseline)),
        )
    print(
        "q%,first%,tt hit%,tt cutoff%,LMR retry%, eval/position",
        *[
            round(100 * a / b, 2)
            for a, b in [
                (c["q_nodes"], total),
                (c["first_cutoffs"], c["move_cutoffs"]),
                (c["tt_hits"], c["tt_probes"]),
                (c["tt_cutoffs"], c["tt_probes"]),
                (
                    c["lmr_researches"]
                    + c["lmr_cut_researches"]
                    + c["lmr_other_researches"],
                    c["lmr_probes"] + c["lmr_cut_probes"] + c["lmr_other_probes"],
                ),
            ]
        ],
        c["eval_calls"] / 100,
    )
