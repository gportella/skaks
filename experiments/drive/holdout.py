"""Remove every screen opening from the independent confirmation book."""

from pathlib import Path
import chess.pgn

build = Path(__file__).resolve().parents[2] / "build"
work = build / "drive"


def games(path):
    with path.open() as f:
        while g := chess.pgn.read_game(f):
            assert not g.errors
            b = g.board()
            for m in list(g.mainline_moves())[:16]:
                b.push(m)
            assert b.ply() == 16
            yield b.board_fen(), g


excluded = set()
for path, n in [
    (build / "sable-comparison/stable-games/games.pgn", 50),
    (work / "tuned-release/games.pgn", 80),
]:
    keys = {k for k, _ in games(path)}
    assert len(keys) == n
    excluded.update(keys)
with (work / "holdout.pgn").open("w") as out:
    count = 0
    for key, g in games(build / "ttstudy/fresh.pgn"):
        if key in excluded:
            continue
        print(g, file=out, end="\n\n")
        count += 1
    assert count >= 320
    print(count, "fresh openings")
