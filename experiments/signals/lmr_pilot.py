"""Exercise the seeded SPSA loop on four pairs of openings per step."""

from pathlib import Path
import json
import os
import re
import subprocess as sp
import sys

from skaks_opt.params import DEFAULT_PARAMS
from skaks_opt.spsa import SPSAState

build = Path(__file__).resolve().parents[2] / "build"
exe = Path(os.environ.get("SKAKS_TEST_ENGINE", build / "release/src/skaks")).resolve()
book = build / "drive/game-book.pgn"
work = Path(sys.argv[1]).resolve()
work.mkdir(parents=True, exist_ok=False)
steps = {
    "lmr_intercept": 0.15,
    "lmr_divisor": 0.1,
    "lmr_pv_offset": 0.15,
    "lmr_history_divisor": 800.0,
}
state = SPSAState(a=0.4, c=1.0, A=1.0, rng_seed=42)
center = [0.0] * len(steps)


def options(theta):
    return {
        key: round(DEFAULT_PARAMS["search_nnue"][key] + delta * steps[key], 4)
        for key, delta in zip(steps, theta, strict=True)
    }


for i in range(4):
    plus, minus, signs, _ = state.propose(center)
    cmd = ["fastchess"]
    for name, theta in [("Plus", plus), ("Minus", minus)]:
        cmd.extend(
            ["-engine", f"name={name}", f"cmd={exe}", "args=--uci --no-polyglot"]
        )
        cmd.extend(f"option.{key}={value}" for key, value in options(theta).items())
    cmd.extend(
        [
            "-each",
            "nodes=12000",
            "tc=300+5",
            "option.Threads=1",
            "option.Hash=32",
            "-srand",
            str(71772 + i),
            "-openings",
            f"file={book}",
            "format=pgn",
            "order=random",
            "plies=16",
            "-repeat",
            "-rounds",
            "4",
            "-concurrency",
            "4",
            "-maxmoves",
            "200",
            "-pgnout",
            f"file={i}.pgn",
            "-config",
            f"outname={i}.json",
        ]
    )
    log = work / f"{i}.log"
    with log.open("w") as out:
        sp.run(
            cmd,
            cwd=work,
            env=dict(os.environ, SKAKS_UCI_LOG=os.devnull),
            stdout=out,
            stderr=sp.STDOUT,
            check=True,
        )
    results = re.findall(
        r"Games: 8, Wins: (\d+), Losses: (\d+), Draws: (\d+)", log.read_text()
    )
    wins, losses, draws = map(int, results[-1])
    score = (wins + 0.5 * draws) / 8
    center = state.update(
        center, signs, score, 1 - score, maximize=True, bounds=[(-2, 2)] * len(steps)
    )
    print(
        json.dumps(
            dict(
                iteration=i,
                signs=signs,
                wins=wins,
                draws=draws,
                losses=losses,
                next_center=options(center),
            )
        ),
        flush=True,
    )
