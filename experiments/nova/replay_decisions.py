"""Re-search independently flagged decisions with cold state at game budgets."""

import argparse
import json
import os
from pathlib import Path
import chess.engine


def replay(engine, row, multiplier):
    board = chess.Board(row["fen"])
    result = engine.play(
        board,
        chess.engine.Limit(nodes=row["nodes"] * multiplier),
        game=object(),
        info=chess.engine.INFO_BASIC,
    )
    if result.move not in board.legal_moves:
        raise ValueError(f"Illegal response for {board.fen()}")
    return result.move.uci(), result.info.get("depth")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("reports", type=Path, nargs="+")
    args = parser.parse_args()
    with chess.engine.SimpleEngine.popen_uci(
        [str(args.binary.resolve()), "--uci", "--no-polyglot"],
        env={**os.environ, "SKAKS_UCI_LOG": os.devnull},
    ) as engine:
        engine.configure({"Threads": 1, "Hash": 128, "Fast Root Search": True})
        print("opponent round ply played reference nodes move@1x depth move@4x depth")
        for path in args.reports:
            for row in json.loads(path.read_text()):
                if row["loss"] < 45:
                    continue
                print(
                    Path(row["file"]).parent.name,
                    row["round"],
                    row["ply"],
                    row["played"],
                    row["best"],
                    row["nodes"],
                    *replay(engine, row, 1),
                    *replay(engine, row, 4),
                    flush=True,
                )


if __name__ == "__main__":
    main()
