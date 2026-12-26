"""Inspect tactical features of the actual replies after selected losses."""

import sys
from collections import Counter
from pathlib import Path

import chess
import chess.pgn

for folder in map(Path, sys.argv[1:]):
    samples = {}
    with (folder / "games.pgn").open() as f:
        while g := chess.pgn.read_game(f):
            samples[g.headers["Round"], g.headers["White"] == "Skaks"] = list(
                g.mainline_moves()
            )
    counts = Counter()
    for line in (folder / "losses.txt").read_text().splitlines():
        if not line[0].isdigit():
            continue
        rnd, ply, d, n, played, best, a, b, fen = line.split(maxsplit=8)
        if int(a) - int(b) < 100 or best == played:
            continue
        pos = chess.Board(fen)
        moves = samples[rnd, pos.turn]
        assert moves[int(ply) - 1].uci() == played
        counts["positions"] += 1
        counts["already worse by 150cp"] += int(int(a) <= -150)
        counts["best quiet"] += int(
            not pos.is_capture(chess.Move.from_uci(best))
            and not pos.gives_check(chess.Move.from_uci(best))
        )
        counts["opening through move 28"] += int(int(ply) <= 56)
        pos.push_uci(played)
        reply = moves[int(ply)]
        counts["reply check"] += pos.gives_check(reply)
        counts["reply capture"] += pos.is_capture(reply)
        counts["reply quiet"] += not (pos.is_capture(reply) or pos.gives_check(reply))
    print(folder, counts)
