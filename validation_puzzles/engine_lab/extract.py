"""Extract and rank candidate positions from previous Fastchess matches."""

from pathlib import Path
import json
from concurrent.futures import ProcessPoolExecutor
from mine import candidates

out = Path("build/puzzle-scale")


def extract(path):
    dest = out / (path.replace("/", "_") + ".jsonl")
    if dest.exists():
        return
    rows = list(candidates([Path(path)]))
    for row in rows:
        row["source"] = path
    tmp = dest.with_suffix(".tmp")
    tmp.write_text("".join(json.dumps(r) + "\n" for r in rows))
    tmp.replace(dest)
    print(path, len(rows), flush=True)


if __name__ == "__main__":
    out.mkdir(parents=True, exist_ok=True)
    sources = Path(__file__).with_name("sources.txt")
    with ProcessPoolExecutor(4) as pool:
        list(pool.map(extract, sources.read_text().splitlines()))
