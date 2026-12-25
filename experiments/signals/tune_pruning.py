"""Screen discrete NNUE search options on common pairs, confirm one on unseen positions."""

import argparse
import hashlib
import json
from pathlib import Path
import random

import yaml
from tune_lmr import BUILD, load_book, match

SEED = 220732
CANDIDATES = {
    "equal": {"see_capture_threshold": 0},
    "window": {"aspiration_window_initial": 50},
    "delta": {"quiescence_delta_margin": 125},
    "selective": {"razor_margin_bonus": 35, "probcut_margin": 150},
    "balanced": {
        "see_capture_threshold": 0,
        "aspiration_window_initial": 50,
        "quiescence_delta_margin": 125,
    },
    "pressure": {
        "aspiration_window_initial": 50,
        "razor_margin_bonus": 35,
        "probcut_margin": 150,
        "quiescence_delta_margin": 125,
    },
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument(
        "--engine", type=Path, default=BUILD / "ponder/skaks-release/src/skaks"
    )
    args = parser.parse_args()
    work = args.work.resolve()
    train = load_book(BUILD / "drive/game-book.pgn")
    holdout = BUILD / "budget/confirm.pgn"
    valid = load_book(holdout)
    if train.keys() & valid.keys() or len(train) < 60 or len(valid) < 300:
        raise ValueError("Need disjoint books and enough openings")
    work.mkdir(parents=True, exist_ok=False)
    exe = work / "skaks"
    exe.write_bytes(args.engine.read_bytes())
    exe.chmod(0o755)
    print("Release SHA256", hashlib.sha256(exe.read_bytes()).hexdigest(), flush=True)
    book = work / "screen.pgn"
    with book.open("w") as out:
        for game in random.Random(SEED).sample(list(train.values()), 60):
            print(game, file=out, end="\n\n")
    scores = {}
    for name, options in CANDIDATES.items():
        score = match(work, exe, name, options, {}, book, 60, SEED)
        print(name, score, flush=True)
        scores[name] = score
        (work / "screen.json").write_text(json.dumps(scores, indent=2))
    winner = max(scores, key=lambda key: (scores[key]["score"], -len(CANDIDATES[key])))
    if scores[winner]["score"] <= 0.5:
        print("No candidate beat the release in screening.")
        return
    params = CANDIDATES[winner]
    (work / "candidate.yaml").write_text(yaml.safe_dump({"search_nnue": params}))
    print("Confirming", winner, params, flush=True)
    print(
        "Confirmation",
        match(work, exe, "confirm", params, {}, holdout, 300, SEED + 1000, True),
        flush=True,
    )


if __name__ == "__main__":
    main()
