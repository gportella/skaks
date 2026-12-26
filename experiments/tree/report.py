"""Aggregate event counts before computing rates, use paired ratios for growth."""

import json
from pathlib import Path
from statistics import median

work = Path("build/tree")
rows = json.loads((work / "cold.json").read_text())


assert len(rows) == 80, "Cold measurements are incomplete"


def adjusted(x):
    return x["nodes"] - x.get("duplicate_nodes", 0)


def ratio(rows, a, b):
    return round(median(adjusted(x[a]) / adjusted(x[b]) for x in rows), 3)


for name in ("skaks", "sable", "plain"):
    prev = None
    for d in (6, 8, 10, 12):
        batch = [r for r in rows if r["depth"] == d and name in r]
        if not batch:
            continue
        data = [r[name] for r in batch]
        total = sum(map(adjusted, data))

        def count(k):
            return sum(x.get(k, 0) for x in data)

        def pct(n, m):
            return round(100 * n / m, 2)

        def rate(a, b):
            return pct(count(a), count(b))

        probes = (
            count("lmr_probes") + count("lmr_cut_probes") + count("lmr_other_probes")
        )
        retries = (
            count("lmr_researches")
            + count("lmr_cut_researches")
            + count("lmr_other_researches")
        )
        growth = (
            median((adjusted(x) / adjusted(y)) ** 0.5 for x, y in zip(data, prev))
            if prev
            else 0
        )
        print(
            name,
            d,
            "raw",
            count("nodes"),
            "adj",
            total,
            "growth",
            round(growth, 2),
            "first",
            rate("first_cutoffs", "move_cutoffs"),
            "TT hit",
            rate("main_hits", "main_probes"),
            "cut",
            rate("main_cuts", "main_probes"),
            "q%",
            pct(count("q_nodes"), total),
            "lmr",
            probes,
            retries,
            pct(retries, probes),
            "pvs",
            count("pvs_probes"),
            count("pvs_researches"),
            "beta",
            count("beta_retries"),
            "retry%",
            pct(count("retry_nodes"), total),
        )
        prev = data
        if name == "skaks":
            print(
                "paired ratio vs Sable",
                ratio(batch, "skaks", "sable"),
                "raw",
                round(
                    median(r["skaks"]["nodes"] / r["sable"]["nodes"] for r in batch), 3
                ),
            )
if (work / "warm.json").exists():
    games = json.loads((work / "warm.json").read_text())
    later = [g for g in games if g["ply"] != 16]
    if later:
        print(
            "warm",
            len(later),
            ratio(later, "keep", "skaks"),
            "smaller",
            sum(adjusted(g["keep"]) < adjusted(g["skaks"]) for g in later),
            "moves changed",
            sum(g["keep"]["move"] != g["skaks"]["move"] for g in later),
        )

batch = [r for r in rows if r["depth"] == 12]
for n in ["skaks", "sable"]:

    def summed(key):
        return sum(r[n][key] for r in batch)

    print(
        n,
        "main TT hit and cut per probe",
        summed("main_hits"),
        summed("main_cuts"),
        summed("main_probes"),
    )
    print(
        n,
        "all TT hits and cuts per probe",
        summed("tt_hits"),
        summed("tt_cutoffs"),
        summed("tt_probes"),
    )
    print(
        n,
        "q/leaf TT cut rate",
        round(
            100
            * (summed("tt_cutoffs") - summed("main_cuts"))
            / (summed("tt_probes") - summed("main_probes")),
            2,
        ),
    )
    if n == "skaks":
        for kind in ("root", "quiet", "capture"):
            attempts = summed(kind + "_lmr" + ("_count" if kind == "root" else ""))
            retries = summed(kind + "_retry")
            print(kind, attempts, retries, round(100 * retries / attempts, 2))
print(
    "beta",
    ratio(batch, "beta", "skaks"),
    "fewer",
    sum(adjusted(r["beta"]) < adjusted(r["skaks"]) for r in batch),
    "moves changed",
    sum(r["skaks"]["move"] != r["beta"]["move"] for r in batch),
)

for n in ("skaks", "sable"):

    def lmr(r):
        return tuple(
            sum(r[n].get("lmr_" + part + metric, 0) for part in ("", "cut_", "other_"))
            for metric in ("probes", "researches")
        )

    peak = max(batch, key=lambda r: lmr(r)[1])
    other = [lmr(r) for r in batch if r["i"] != 13]
    print(
        n,
        "largest retry count",
        peak["i"] + 1,
        lmr(peak),
        "excluding position 14",
        round(100 * sum(b for a, b in other) / sum(a for a, b in other), 2),
        "median rate",
        round(100 * median(lmr(r)[1] / lmr(r)[0] for r in batch), 2),
        "median retry share",
        round(100 * median(r[n]["retry_nodes"] / adjusted(r[n]) for r in batch), 2),
    )
    print(
        "leaf hits",
        round(
            100
            * sum(r[n]["tt_hits"] - r[n]["main_hits"] for r in batch)
            / sum(r[n]["tt_probes"] - r[n]["main_probes"] for r in batch),
            2,
        ),
    )
