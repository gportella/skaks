from contextlib import ExitStack
from pathlib import Path
import json
from experiments.tree.measure import positions, launch, search

work = Path("build/ordercost")
ref = json.loads(Path("build/tree/shape.json").read_text())
rows = []
with ExitStack() as stack:
    p = launch(stack, "skaks", override=work / "meter")
    for fen, old in zip(positions, ref, strict=True):
        row = search(p, "fen " + fen, 12)
        assert all(row[k] == old["base"][k] for k in ("nodes", "move"))
        assert sum(row[f"cost{i}"] for i in range(48)) <= row["nodes"]
        assert sum(row[f"count{i}"] for i in range(48)) == row["move_cutoffs"], (
            sum(row[f"count{i}"] for i in range(48)),
            row["move_cutoffs"],
        )
        rows.append(row)
(work / "data.json").write_text(json.dumps(rows, indent=2))
nodes = sum(r["nodes"] for r in rows)
for name, mod, divisor in [
    ("rank", 4, 1),
    ("quiet", 2, 4),
    ("tt", 2, 8),
    ("depth", 3, 16),
]:
    for bucket in range(mod):
        ids = [i for i in range(48) if i // divisor % mod == bucket]
        count, cost = (
            sum(r[f"{key}{i}"] for i in ids for r in rows) for key in ["count", "cost"]
        )
        print(name, bucket, count, cost, round(100 * cost / nodes, 2))
print("total", nodes)
