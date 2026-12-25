"""Generate opening splits, collect examples, then measure paired searches."""

import json
import os
from pathlib import Path
import sys
import time

import chess.engine
import chess.pgn

work = Path(__file__).resolve().parents[2] / "build/lab"


def split(book, count=368, output=work):
    seen = set()
    rows = []
    with open(book) as stream:
        while len(rows) < count:
            game = chess.pgn.read_game(stream)
            if game is None:
                raise ValueError("Too few unique openings")
            moves = list(game.mainline_moves())[:16]
            board = chess.Board()
            for move in moves:
                board.push(move)
            key = board.fen().split()[0]
            if len(moves) == 16 and key not in seen and not board.is_game_over():
                rows.append([m.uci() for m in moves])
                seen.add(key)
    (output / "positions.json").write_text(json.dumps(rows))


def run(mode, name, rows, limit):
    folder = work / name
    folder.mkdir(exist_ok=True)
    env = dict(os.environ, LAB=mode, SKAKS_UCI_LOG=os.devnull)
    cmd = [str(work / "skaks"), "--uci", "--no-polyglot"]
    with chess.engine.SimpleEngine.popen_uci(cmd, env=env, cwd=folder) as engine:
        engine.configure({"Threads": 1, "Hash": 16})
        with (folder / f"{mode}.jsonl").open("w") as out:
            for moves in rows:
                board = chess.Board()
                for move in moves:
                    board.push_uci(move)
                start = time.monotonic()
                info = engine.analyse(board, limit, game=object())
                ms = (time.monotonic() - start) * 1000
                move = info["pv"][0]
                assert move in board.legal_moves
                print(
                    json.dumps(
                        [move.uci(), info["depth"], info["nodes"], round(ms, 2)]
                    ),
                    file=out,
                    flush=True,
                )
        engine.quit()
    if mode == "collect" and name == "test":
        with (folder / "hints.txt").open("w") as out:
            for line in (folder / "collect.txt").open():
                if line.startswith("H "):
                    out.write(line[2:])
    print(name, mode, "done", flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "data":
        split(sys.argv[2])
    rows = json.loads((work / "positions.json").read_text())
    if sys.argv[1] == "data":
        for name, group in [("validation", rows[240:288]), ("train", rows[:240])]:
            for mode in ("collect", "audit"):
                run(mode, name, group, chess.engine.Limit(nodes=60000))
        run("collect", "test", rows[288:], chess.engine.Limit(depth=10))
    else:
        for mode in sys.argv[1:]:
            run(mode, "test", rows[288:], chess.engine.Limit(depth=7))
