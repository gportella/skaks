"""Measure learning events for ten consecutive turns per game with a retained TT."""

from collections import Counter
import os
import re
from contextlib import ExitStack
import chess.pgn
from experiments.cuts.bench import build, engine, request

with (build / "drive/combined-sable/games.pgn").open() as f:
    games = [list(chess.pgn.read_game(f).mainline())[15:35:2] for _ in range(10)]
for mode in ("base", "alpha", "keep"):
    with ExitStack() as stack:
        os.environ["SKAKS_KEEP_ORDERING"] = str(int(mode == "keep"))
        os.environ["SKAKS_ALPHA_REWARDS"] = str(int(mode == "alpha"))
        p = engine(stack, "../learning/audit", True)
        total = Counter()
        for game in games:
            request(p, "ucinewgame\nisready", "readyok")
            for node in game:
                lines = request(
                    p, "position fen " + node.board().fen() + "\ngo depth 8", "bestmove"
                )
                stats = next(s for s in lines if s.startswith("[search-stats]"))
                total.update(
                    {k: int(v) for k, v in re.findall(r"(\w+)=(\d+)\b", stats)}
                )
        print(
            mode,
            {
                k: total[k]
                for k in (
                    "rewards",
                    "failed_rewards",
                    "first_failed",
                    "eligible",
                    "high",
                    "first_cutoffs",
                    "move_cutoffs",
                )
            },
            flush=True,
        )
