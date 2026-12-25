"""Generate verified puzzle batches with resumable, independent workers."""

from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED
from pathlib import Path
from types import SimpleNamespace
import json
import csv
import chess
from mine import mine

folder = Path(__file__).resolve().parent
cache = Path("build/puzzle-scale")


def select():
    seen = set()
    for path in [
        folder / "dev.jsonl",
        folder / "test.jsonl",
        Path("build/chase/losses.jsonl"),
    ]:
        seen.update(
            json.loads(s)["fen"].split()[0] for s in path.read_text().splitlines()
        )
    with (folder.parent / "puzzles.csv").open() as f:
        for r in csv.DictReader(f):
            b = chess.Board(r["FEN"])
            b.push_uci(r["Moves"].split()[0])
            seen.add(b.board_fen())
    for name in (folder / "sources.txt").read_text().splitlines():
        p = cache / (name.replace("/", "_") + ".jsonl")
        if not p.exists():
            raise FileNotFoundError(f"Run extract.py first to create {p}")
        for line in p.read_text().splitlines():
            row = json.loads(line)
            key = row["fen"].split()[0]
            if key in seen:
                continue
            seen.add(key)
            yield row


def run(i, rows, args):
    dest = cache / f"done{i:04}.jsonl"
    if not dest.exists():
        mine(i, rows, args)
        (cache / f"part{i}.jsonl").replace(dest)
    return len(dest.read_text().splitlines())


if __name__ == "__main__":
    d = Path.home() / "Library/Application Support/org.encroissant.ponder/engines"
    args = SimpleNamespace(
        stockfish=d / "stockfish/stockfish-macos-universal",
        obsidian=d / "obsidian/obsidian-arm",
        out=cache,
        confirm=True,
    )
    order = cache / "ordered.jsonl"
    if not order.exists():
        rows = list(select())
        rows.sort(key=lambda r: (r["swing"] < 110, r["swing"] > 400))
        order.write_text("".join(json.dumps(r) + "\n" for r in rows))
    rows = list(map(json.loads, order.read_text().splitlines()))
    print("available", len(rows), flush=True)
    with ProcessPoolExecutor(6) as pool:
        pending = set()
        found = 0
        for i in range(0, len(rows), 150):
            if len(pending) >= 6:
                done, pending = wait(pending, return_when=FIRST_COMPLETED)
                found += sum(task.result() for task in done)
                print("verified", found, i, flush=True)
            if found >= 930:
                break
            pending.add(pool.submit(run, i // 150, rows[i : i + 150], args))
        found += sum(task.result() for task in pending)
        print("final", found, flush=True)
