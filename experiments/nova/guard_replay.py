"""Replay four selected losses. Run with the control and candidate binary paths.

Reference moves are Stockfish preferences from pairwise comparisons at 900k
nodes. These are diagnostic examples, not a held-out strength test.
"""

import argparse
from contextlib import ExitStack
from pathlib import Path

import chess.engine

from replay_losses import launch


# Opponent, round, original node budget, FEN, preferred move, played move.
CASES = (
    (
        "Obsidian",
        3,
        81624,
        "4rr2/p5kp/5pp1/1PppqP2/4PR1P/1P1P4/P2Q1R2/6K1 b - - 1 30",
        "dxe4",
        "gxf5",
    ),
    ("Reckless", 14, 88324, "8/4k3/R3p3/P2p4/2pP4/r7/8/2K5 w - - 1 45", "Kb2", "Ra8"),
    ("Reckless", 25, 91968, "5r2/8/4n1R1/1P2k1p1/P7/8/KP6/8 w - - 9 43", "Rh6", "a5"),
    (
        "Reckless",
        28,
        72960,
        "8/3k3p/3np1pB/3n1p2/3P3P/5K2/4BP2/8 w - - 2 46",
        "Bc1",
        "h5",
    ),
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("control", type=Path)
    parser.add_argument("candidate", type=Path)
    args = parser.parse_args()
    with ExitStack() as stack:
        engines = [launch(stack, path) for path in (args.control, args.candidate)]
        print("opponent round nodes preferred played control candidate")
        for opponent, number, nodes, fen, preferred, played in CASES:
            board = chess.Board(fen)
            board.parse_san(preferred)
            board.parse_san(played)
            for budget in (nodes, 3 * nodes // 2, 2 * nodes):
                limit = chess.engine.Limit(nodes=budget)
                moves = [e.play(board, limit, game=object()).move for e in engines]
                print(
                    opponent, number, budget, preferred, played, *map(board.san, moves)
                )


if __name__ == "__main__":
    main()
