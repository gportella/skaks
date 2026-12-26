"""Build independent search variants against the same Release archive."""

import subprocess
import sys
from experiments.depth import build_trials as trials

work = trials.root / "build/stride"
work.mkdir(exist_ok=True)
trials.work = work
source = "src/search.cpp"
original = (trials.root / source).read_text()
patch = trials.root / "experiments/tree/reduced.patch"
reduced = subprocess.check_output(
    ["patch", "-s", "-o", "-", source, str(patch)], text=True
)
assert "reduce_missing" in reduced


def build(name, text):
    trials.variant(name, source, [(original, text)])
    with (work / (name + ".log")).open("w") as log:
        subprocess.run(
            [work / (name + "-tests")], stdout=log, stderr=subprocess.STDOUT, check=True
        )
    print("verified", name, flush=True)


if __name__ == "__main__":
    for name in sys.argv[1:]:
        build(name, {"base": original, "reduced": reduced}[name])
