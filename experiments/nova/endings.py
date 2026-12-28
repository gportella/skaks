"""Find changes in exact five-man results on Nova moves, including rule 50."""

from collections import Counter
import json
from pathlib import Path
import sys
import chess.pgn
import chess.syzygy


def result(tb, board):
    if board.is_checkmate():
        return -1
    dtz = tb.probe_dtz(board)
    if abs(dtz) + board.halfmove_clock > 100:
        return 0
    return (dtz > 0) - (dtz < 0)


def inspect(tb, path):
    counts = Counter()
    drops = []
    with path.open() as stream:
        while game := chess.pgn.read_game(stream):
            assert not game.errors
            counts["games"] += 1
            color = game.headers["White"] == "Nova"
            board = game.board()
            found = False
            for move in game.mainline_moves():
                if board.turn != color or chess.popcount(board.occupied) > 5:
                    board.push(move)
                    continue
                found = True
                counts["moves"] += 1
                before = result(tb, board)
                fen = board.fen()
                board.push(move)
                after = -result(tb, board)
                if after < before:
                    counts[f"{before} to {after}"] += 1
                    drops.append(
                        dict(
                            file=str(path),
                            round=game.headers["Round"],
                            fen=fen,
                            move=move.uci(),
                            before=before,
                            after=after,
                            result=game.headers["Result"],
                        )
                    )
            counts["endgames"] += int(found)
    print(path, counts)
    return drops


if __name__ == "__main__":
    wdl, dtz, out, *files = map(Path, sys.argv[1:])
    with chess.syzygy.open_tablebase(str(wdl)) as tb:
        tb.add_directory(str(dtz))
        rows = [row for f in files for row in inspect(tb, f)]
    out.write_text(json.dumps(rows, indent=2))
