"""Compare the same depth and window counters on identical positions."""

import json
import os
from contextlib import ExitStack
from statistics import median
from .measure import launch, search, work, positions

modes = {
    "base": None,
    "window": "TREE_WINDOW",
    "no_check": "TREE_NO_CHECK",
    "reduce": "TREE_REDUCE",
    "combined": "TREE_COMBINED",
    "sable": None,
}


def measure():
    rows = []
    ref = [r for r in json.loads((work / "cold.json").read_text()) if r["depth"] == 12]
    with ExitStack() as stack:
        engines = {}
        for name, flag in modes.items():
            for opt in filter(None, modes.values()):
                os.environ.pop(opt, None)
            if flag:
                os.environ[flag] = "1"
            engines[name] = launch(stack, "sable" if name == "sable" else "skaks")
        for fen, prev in zip(positions, ref, strict=True):
            assert fen == prev["fen"]
            row = {n: search(p, "fen " + fen, 12) for n, p in engines.items()}
            for n, control in (("sable", "stable"), ("base", "original")):
                assert all(row[n][k] == prev[control][k] for k in ("nodes", "move")), (
                    n,
                    fen,
                    row[n],
                )
            for n, x in row.items():
                assert sum(x[f"ply{i}"] for i in range(17)) == x["horizon"]
                if n != "sable":
                    assert x["main"] == x["pv"] + x["cut"] + x["all_nodes"]
            rows.append(row)
            (work / "shape.json").write_text(json.dumps(rows, indent=2))
            print(len(rows), flush=True)


def report():
    rows = json.loads((work / "shape.json").read_text())

    def adjusted(x):
        return x["nodes"] - x.get("duplicate_nodes", 0)

    for n in modes:

        def total(k):
            return sum(r[n].get(k, 0) for r in rows)

        def rate(k, d):
            return round(total(k) / total(d) * 100, 2)

        print(
            n,
            "paired work",
            round(median(adjusted(r[n]) / adjusted(r["base"]) for r in rows), 3),
            "moves changed",
            sum(r[n]["move"] != r["base"]["move"] for r in rows),
        )
        print(
            "wide %",
            rate("wide", "main"),
            "reach %",
            rate("at_depth", "horizon"),
            "avg LMR",
            round(
                total("lmr_plies")
                / (
                    total("lmr_probes")
                    + total("lmr_cut_probes")
                    + total("lmr_other_probes")
                ),
                2,
            ),
        )
        print(
            *(
                f"{k}={total(k)}"
                for k in "main wide pv cut all_nodes wide_nonpv narrow_pv iid_calls iid_nodes iir_count iir_plies check_ext extended ext_plies lmr_plies horizon at_depth".split()
            )
        )
        print("ply", *[total(f"ply{i}") for i in range(17)])


if __name__ == "__main__":
    measure()
    report()
