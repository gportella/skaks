"""Paired, fixed-node SPSA for Skaks 0.22.0, followed by a held-out SPRT."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import re
import statistics
import subprocess as sp

import chess.pgn
import yaml

from skaks_opt.params import DEFAULT_PARAMS
from skaks_opt.spsa import SPSAState

BUILD = Path(__file__).resolve().parents[2] / "build"
STEPS = {
    "lmr_intercept": 0.18,
    "lmr_divisor": 0.14,
    "lmr_pv_offset": 0.18,
    "lmr_history_divisor": 1200.0,
}
PAIRS = 12
ITERATIONS = 32
SEED = 220731


def load_book(path):
    games = {}
    with path.open() as stream:
        for game in iter(lambda: chess.pgn.read_game(stream), None):
            if game.errors or len(list(game.mainline_moves())) != 16:
                raise ValueError(f"Bad opening in {path}")
            games[game.end().board().epd()] = game
    return games


def settings(vector):
    return {
        k: round(DEFAULT_PARAMS["search_nnue"][k] + x * v, 4)
        for x, (k, v) in zip(vector, STEPS.items(), strict=True)
    }


def match(work, exe, name, plus, minus, book, rounds, seed, sprt=False):
    folder = work / name
    folder.mkdir()
    cmd = ["fastchess"]
    for engine, options in [("Trial", plus), ("Base", minus)]:
        cmd.extend(
            ["-engine", f"name={engine}", f"cmd={exe}", "args=--uci --no-polyglot"]
        )
        cmd.extend(f"option.{key}={value}" for key, value in options.items())
    cmd.extend(
        [
            "-each",
            "nodes=12000",
            "tc=300+5",
            "timemargin=100",
            "option.Hash=32",
            "option.Threads=1",
            "-openings",
            f"file={book}",
            "format=pgn",
            "order=random",
            "plies=16",
            "-srand",
            str(seed),
            "-repeat",
            "-rounds",
            str(rounds),
            "-concurrency",
            "6",
            "-maxmoves",
            "200",
            "-pgnout",
            "file=games.pgn",
            "nodes=true",
            "seldepth=true",
            "-config",
            "outname=match.json",
        ]
    )
    if sprt:
        cmd.extend(
            ["-sprt", "elo0=0", "elo1=20", "alpha=0.05", "beta=0.05", "model=logistic"]
        )
    log = folder / "match.log"
    with log.open("w") as stream:
        sp.run(
            cmd,
            cwd=folder,
            stdout=stream,
            stderr=sp.STDOUT,
            check=True,
            env=dict(os.environ, SKAKS_UCI_LOG=os.devnull),
        )
    text = log.read_text()
    count, wins, losses, draws = map(
        int,
        re.findall(r"Games: (\d+), Wins: (\d+), Losses: (\d+), Draws: (\d+)", text)[-1],
    )
    if not (
        count == wins + losses + draws
        and count % 2 == 0
        and "Finished match" in text
        and (sprt or count == 2 * rounds)
    ):
        raise RuntimeError(log)
    if re.search(r"disconnect|time forfeit|illegal move|stalled", text, re.I):
        raise RuntimeError(f"Check abnormal termination in {log}")
    return {
        "games": count,
        "wins": wins,
        "draws": draws,
        "losses": losses,
        "score": (wins + 0.5 * draws) / count,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("--engine", type=Path, default=BUILD / "release/src/skaks")
    args = parser.parse_args()
    work = args.work.resolve()
    exe = args.engine.resolve()
    train = load_book(BUILD / "drive/game-book.pgn")
    holdout = BUILD / "budget/confirm.pgn"
    valid = load_book(holdout)
    if (
        train.keys() & valid.keys()
        or len(train) < PAIRS * ITERATIONS
        or len(valid) < 300
    ):
        raise ValueError("Need disjoint books and enough openings")
    work.mkdir(parents=True, exist_ok=False)
    binary = work / "skaks"
    binary.write_bytes(exe.read_bytes())
    binary.chmod(0o755)
    print("Release SHA256", hashlib.sha256(binary.read_bytes()).hexdigest(), flush=True)
    games = list(train.values())
    random.Random(SEED).shuffle(games)
    center = [0.0] * len(STEPS)
    history = []
    state = SPSAState(a=1.5, c=1.0, A=3.0, rng_seed=SEED)
    for i in range(ITERATIONS):
        book = work / f"book-{i:02}.pgn"
        with book.open("w") as out:
            for game in games[i * PAIRS : (i + 1) * PAIRS]:
                print(game, file=out, end="\n\n")
        plus, minus, signs, _ = state.propose(center)
        score = match(
            work,
            binary,
            f"step-{i:02}",
            settings(plus),
            settings(minus),
            book,
            PAIRS,
            SEED + i,
        )
        center = state.update(
            center,
            signs,
            score["score"],
            1 - score["score"],
            maximize=True,
            bounds=[(-1.5, 1.5)] * len(STEPS),
        )
        history.append(center)
        row = dict(
            step=i + 1,
            plus=settings(plus),
            minus=settings(minus),
            signs=signs,
            center=settings(center),
            **score,
        )
        with (work / "steps.jsonl").open("a") as out:
            print(json.dumps(row), file=out)
        print(i + 1, score, settings(center), flush=True)
    # Choose the average over the second half before looking at any holdout games.
    candidate = settings([statistics.mean(v) for v in zip(*history[ITERATIONS // 2 :])])
    (work / "candidate.yaml").write_text(yaml.safe_dump({"search_nnue": candidate}))
    print("Candidate", candidate, flush=True)
    result = match(
        work, binary, "confirm", candidate, {}, holdout, 300, SEED + 1000, True
    )
    print("Confirmation", result, flush=True)


if __name__ == "__main__":
    main()
