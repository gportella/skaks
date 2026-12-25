"""Create paired starts outside the earlier Sable and tuning match book."""

from pathlib import Path
import chess.pgn
import random

build = Path(__file__).resolve().parents[2] / "build"
seen = set()
with (build / "ttstudy/fresh.pgn").open() as f:
    while g := chess.pgn.read_game(f):
        seen.add(g.end().board().board_fen())
starts = []
with (build / "clock-ablation/sprt/games.pgn").open() as f:
    while len(starts) < 500 and (g := chess.pgn.read_game(f)):
        assert not g.errors
        b = g.board()
        for u in list(g.mainline_moves())[:16]:
            b.push(u)
        if b.ply() != 16 or b.board_fen() in seen:
            continue
        seen.add(b.board_fen())
        starts.append(chess.pgn.Game.from_board(b))
random.Random(391400).shuffle(starts)
print(len(starts))
assert len(starts) >= 320
with (build / "drive/game-book.pgn").open("w") as out:
    for game in starts:
        print(game, file=out, end="\n\n")
