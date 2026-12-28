"""Render live Nova-centered standings from completed opening pairs, without interrupting Fastchess."""

from collections import defaultdict
from datetime import datetime
from html import escape
import math
from pathlib import Path
import re
from statistics import mean, stdev
import sys
import time

NAMES = {
    "Nova2": "Nova M2",
    "PreNova": "Skaks pre-Nova",
    "PreNEON": "Skaks pre-NEON",
    "Onyx": "Onyx 2.0",
    "Sable": "Sable 3.0",
    "SF3190": "Stockfish 18 · 3190",
}


def read(p):
    return p.read_text(errors="replace") if p.exists() else ""


def elo(p):
    if p <= 0:
        return "−∞"
    if p >= 1:
        return "+∞"
    return f"{400 * math.log10(p / (1 - p)):+.0f}"


def stats(folder, label=None, reference=None):
    log = read(folder / "match.log")
    by_round = defaultdict(dict)
    flags = 0
    for part in read(folder / "games.pgn").split('[Event "')[1:]:
        h = dict(re.findall(r'^\[(\w+) "([^"]*)"\]$', part, re.M))
        if h.get("Result") not in {
            "1-0",
            "0-1",
            "1/2-1/2",
        } or not part.strip().endswith(h["Result"]):
            continue
        assert {h["White"], h["Black"]} == {"Nova", reference or folder.name}
        white = h["White"] == "Nova"
        v = {"1-0": 1, "0-1": 0, "1/2-1/2": 0.5}[h["Result"]]
        pair = by_round[int(h["Round"])]
        assert white not in pair
        pair[white] = v if white else 1 - v
        flags += int(
            h.get("Termination") not in ("normal", "adjudication")
            or bool(re.search(r"/0\s", part))
        )
    pairs = [p for _, p in sorted(by_round.items()) if len(p) == 2]
    all_scores = [x for p in pairs for x in p.values()]
    scores = [mean(p.values()) for p in pairs]
    llr = re.findall(r"^LLR: ([+-]?[0-9.]+)", log, re.M)
    decisions = re.findall(r"(H[01]) was accepted", log)
    finished = "Finished match" in log
    verified = (folder / "verified.txt").exists() and "unflagged" in read(
        folder / "verified.txt"
    )
    state = "Running" if log else "Queued"
    if finished:
        state = (
            ("Nova ahead" if decisions[-1] == "H1" else "Opponent ahead")
            if decisions
            else "Inconclusive"
        )
        if not verified:
            state += " · checking"
    wdl = " / ".join(str(all_scores.count(v)) for v in (1, 0.5, 0))
    return dict(
        name=label or NAMES[folder.name],
        games=len(all_scores),
        wdl=wdl,
        score=mean(scores) if scores else None,
        values=scores,
        llr=llr[-1] if llr else "—",
        state=state,
        done=finished and verified,
        flags=flags,
    )


def render(root, release=False):
    names = ("Onyx", "Sable", "SF3190") if release else NAMES
    records = [stats(root / name) for name in names]
    if release:
        for name, label in (("Obsidian", "Obsidian"), ("Reckless", "Reckless")):
            if (root / name).is_dir():
                records.append(stats(root / name, label))
        records.sort(key=lambda r: r["score"] if r["games"] else -1, reverse=True)
    now = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")
    page = [
        """<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="30"><title>Nova · engine ladder</title>
<style>body{background:#101820;color:#edf2f4;font:16px system-ui;margin:4vw auto;max-width:1080px;padding:1em}table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}th,td{text-align:right;border-bottom:1px solid #394957;padding:.78em .4em}th:first-child,td:first-child{text-align:left}h2,th{color:#7ee0c3}p{color:#bbcad5;line-height:1.55}.active{background:#193b40}strong{color:#fff}</style><h1>Nova · engine ladder</h1>""",
        f"<p>{now} · {sum(r['games'] for r in records)} paired games · 5 s + 50 ms · 1 thread · 128 MiB</p>",
    ]

    def table(headers, rows):
        page.append(
            "<table><tr>" + "".join(f"<th>{escape(x)}</th>" for x in headers) + "</tr>"
        )
        for row in rows:
            page.append(
                ('<tr class="active">' if row[0] == "Nova M3" else "<tr>")
                + "".join(f"<td>{escape(str(x))}</td>" for x in row)
                + "</tr>"
            )
        page.append("</table>")

    count = min(32, min(len(r["values"]) for r in records))
    if release:
        page[0] = page[0].replace("Nova · engine ladder", "Skaks 0.24.0 · Nova Cut")
        page.append(
            "<p>Independent release tests on fresh openings. Each score is from Skaks’ perspective. Stockfish uses its UCI rating limit. Obsidian and Reckless play at full strength in short screens capped at 10 pairs each.</p>"
        )
    elif count == 32:
        page.append("<h2>Common-opening ranking</h2>")
        ratings = [(0.5, "Nova M3", "0", "Reference")]
        for r in records:
            values = r["values"][:count]
            p = 1 - mean(values)
            e = 1.96 * stdev(values) / math.sqrt(count)
            ratings.append(
                (p, r["name"], elo(p), f"{elo(p - e)} to {elo(p + e)}" if e else "—")
            )
        table(
            ["Engine", "Relative Elo", "Approx. 95% range"],
            [r[1:] for r in sorted(ratings, reverse=True)],
        )
        page.append(
            "<p>Each opponent is rated against Nova on the same first 32 pairs. Ranges use the variation between pairs. Rankings among opponents are indirect. Stockfish’s UCI limit is a setting, not a calibration of the ladder.</p>"
        )
    else:
        page.append(
            "<p>The opening-matched ranking appears once all six opponents have completed their first 32 pairs.</p>"
        )
    page.append("<h2>Head-to-head tests · Nova’s perspective</h2>")
    table(
        ["Opponent", "Games", "W / D / L", "Score", "LLR", "Flagged", "Status"],
        [
            (
                r["name"],
                r["games"],
                r["wdl"],
                f"{r['score']:.1%}" if r["games"] else "—",
                r["llr"],
                r["flags"],
                r["state"],
            )
            for r in records
        ],
    )
    page.append(
        "<p>Each logistic SPRT compares −15 against +15 Elo at 5% error settings. Boundaries are ±2.94. LLR follows the latest Fastchess checkpoint. Each opening is played with both colors. Flags count games with a time loss, unusual termination or depth-zero report. Results include those games.</p>"
    )
    if read(root / "issues"):
        page.append("<pre>" + escape(read(root / "issues")) + "</pre>")
    tmp = root / "index.tmp"
    tmp.write_text("\n".join(page))
    tmp.replace(root / "index.html")
    for r in records:
        print(r["name"], r["wdl"], r["llr"], r["flags"], r["state"], flush=True)
    return all(r["done"] for r in records)


if __name__ == "__main__":
    root = Path(sys.argv[1])
    while (
        not render(root, release="--release" in sys.argv)
        and "--watch" in sys.argv
        and not (root / "issues").exists()
    ):
        time.sleep(30)
