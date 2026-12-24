"""Sample Skaks losses, compare independent judges and replay the current engine."""

import argparse
import json
from pathlib import Path

import chess.engine
import chess.pgn


def positions(pgn, per_game):
    with pgn.open() as stream:
        while game := chess.pgn.read_game(stream):
            color = {"0-1": chess.WHITE, "1-0": chess.BLACK}.get(game.headers["Result"])
            if (
                color is None
                or "skaks" not in game.headers[chess.COLOR_NAMES[color].title()].lower()
            ):
                continue
            moves = list(game.mainline())
            eligible = [i for i in range(16, len(moves)) if i % 2 == int(not color)]
            for j in range(min(len(eligible), per_game)):
                i = eligible[j * len(eligible) // min(len(eligible), per_game)]
                node = moves[i]
                yield dict(
                    game=game.headers["Round"],
                    ply=i + 1,
                    fen=node.parent.board().fen(),
                    played=node.move.uci(),
                )


def analyse(engine, board, nodes):
    if board.is_game_over():
        return dict(score=-100000 if board.is_checkmate() else 0, pv=[])
    info = engine.analyse(board, chess.engine.Limit(nodes=nodes), game=object())
    return dict(
        score=info["score"].pov(board.turn).score(mate_score=100000),
        pv=[m.uci() for m in info["pv"][:5]],
        nodes=info["nodes"],
        depth=info["depth"],
    )


def child(board, move):
    b = board.copy()
    b.push_uci(move)
    return b


def judge(args):
    with (
        args.output.open("x") as out,
        chess.engine.SimpleEngine.popen_uci(str(args.stockfish.resolve())) as sf,
        chess.engine.SimpleEngine.popen_uci(str(args.reckless.resolve())) as reck,
    ):
        engines = {"sf": sf, "reckless": reck}
        for e in engines.values():
            e.configure({"Threads": 1, "Hash": 16})
        for row in positions(args.pgn, args.per_game):
            board = chess.Board(row["fen"])
            for name, e in engines.items():
                row[name] = analyse(e, board, args.nodes)
            sf_move = row["sf"]["pv"][0]
            row["agree"] = sf_move == row["reckless"]["pv"][0]
            if row["agree"] and sf_move != row["played"]:
                for name, e in engines.items():
                    row[name]["children"] = {
                        m: analyse(e, child(board, m), args.nodes)
                        for m in (sf_move, row["played"])
                    }
                    scores = row[name]["children"]
                    row[name]["gain"] = (
                        scores[row["played"]]["score"] - scores[sf_move]["score"]
                    )
            print(json.dumps(row), file=out, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pgn", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--stockfish", type=Path, required=True)
    parser.add_argument("--reckless", type=Path, required=True)
    parser.add_argument("--per-game", type=int, default=8)
    parser.add_argument("--nodes", type=int, default=15000)
    judge(parser.parse_args())


if __name__ == "__main__":
    main()
