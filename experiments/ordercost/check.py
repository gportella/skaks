from contextlib import ExitStack
from pathlib import Path
import json
from statistics import median
from experiments.tree.measure import positions, launch, search

work = Path("build/ordercost")
ref = json.loads((work / "data.json").read_text())
for name, path in [
    ("control", "build/release/src/skaks"),
    ("escape", work / "escape"),
    ("light", work / "light"),
]:
    with ExitStack() as stack:
        p = launch(stack, "skaks", override=path)
        rows = [search(p, "fen " + fen, 12) for fen in positions]
    if name == "control":
        assert all(
            r[k] == s[k]
            for r, s in zip(rows, ref, strict=True)
            for k in ("nodes", "move")
        )
    (work / f"{name}.json").write_text(json.dumps(rows, indent=2))
    print(
        name,
        median(r["nodes"] / s["nodes"] for r, s in zip(rows, ref)),
        sum(r["move"] != s["move"] for r, s in zip(rows, ref)),
        sum(r["first_cutoffs"] for r in rows) / sum(r["move_cutoffs"] for r in rows),
    )
