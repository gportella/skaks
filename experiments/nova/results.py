"""Publish paired scores and a common-opening ranking locally while the ladder runs."""

from datetime import datetime
import sys
import time

from pathlib import Path
from statistics import mean
from standings import NAMES, elo, stats


def publish(folder):
    matches = [stats(folder / name) for name in NAMES]
    trial = stats(folder.parent / "m5/race", "Cut candidate", "Release")
    rows = matches + [trial]
    lines = [
        "# Nova results",
        "",
        datetime.now().astimezone().isoformat(timespec="seconds"),
        "",
        "All ladder W/D/L are from optimized Nova's perspective. The last row is a separate test of the challenger against M3, both without PGO.",
        "",
        "| Opponent or test | W / D / L | Score | Last LLR | Flagged games | Status |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for row in rows:
        score = f"{row['score']:.2%}" if row["games"] else "—"
        state = row["state"]
        if row is trial:
            state = state.replace("Nova ahead", "Candidate ahead").replace(
                "Opponent ahead", "M3 ahead"
            )
        lines.append(
            f"| {row['name']} | {row['wdl']} | {score} | {row['llr']} | {row['flags']} | {state} |"
        )
    lines += [
        "",
        "Logistic tests compare −15 and +15 Elo. LLR boundaries are ±2.94. Live scores include only completed pairs and can lead the LLR checkpoint.",
        "",
    ]
    if min(len(r["values"]) for r in matches) >= 32:
        scores = [(0.5, "Nova M3")]
        for row in matches:
            scores.append((1 - mean(row["values"][:32]), row["name"]))
        lines += [
            "## Common opening ranking",
            "",
            "Scores relative to Nova on the same first 32 pairs. Opponents did not play each other. These are local estimates.",
            "",
        ]
        lines.extend(
            f"{i}. {name} ({elo(score)} Elo)"
            for i, (score, name) in enumerate(sorted(scores, reverse=True), 1)
        )
    tmp = folder / "results.tmp"
    tmp.write_text("\n".join(lines) + "\n")
    tmp.replace(folder / "results.md")
    return all(r["done"] for r in rows)


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    while (
        not publish(folder)
        and "--watch" in sys.argv
        and not (folder / "issues").exists()
    ):
        time.sleep(60)
