"""Verify conversion against tablebase replies in the Onyx game."""

import os
import sys
import subprocess as sp
import chess

engine = sp.Popen(
    [sys.argv[1], "--uci", "--no-polyglot"],
    stdin=sp.PIPE,
    stdout=sp.PIPE,
    text=True,
    env=dict(os.environ, SKAKS_UCI_LOG=os.devnull),
)


def query(command, until):
    print(command, file=engine.stdin, flush=True)
    lines = []
    for line in engine.stdout:
        lines.append(line)
        if line.startswith(until):
            return lines
    raise RuntimeError(command)


try:
    assert "max_pieces=5" in "".join(query("uci", "uciok"))
    query(
        "setoption name Threads value 8\nsetoption name Hash value 128\nisready",
        "readyok",
    )
    for fen in [
        "8/8/8/5k1p/1pK4P/8/8/8 b - - 3 101",
        "8/8/3K4/8/8/5k2/7p/8 b - - 1 120",
        "8/8/8/k3K3/8/8/8/1q6 b - - 39 177",
    ]:
        b = chess.Board(fen)
        query("ucinewgame\nisready", "readyok")
        moves = []
        while not b.is_game_over(claim_draw=True) and len(moves) < 100:
            lines = query(
                "position fen " + b.fen() + "\ngo wtime 1206 btime 60", "bestmove"
            )
            assert "string syzygy" in "".join(lines) and "nodes 0 " in "".join(lines), (
                lines
            )
            move = chess.Move.from_uci(lines[-1].split()[1])
            assert move in b.legal_moves
            moves.append(b.san(move))
            b.push(move)
        print(fen, len(moves), b.result(claim_draw=True), " ".join(moves), flush=True)
        assert b.is_checkmate() and b.turn == chess.WHITE
        if fen.endswith("120"):
            assert moves[0] == "h1=Q"
finally:
    print("quit", file=engine.stdin, flush=True)
    engine.wait(timeout=10)
