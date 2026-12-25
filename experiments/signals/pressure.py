"""Measure blocked TT stores while replaying consecutive positions as White."""

from pathlib import Path
import os
import subprocess as sp
import chess.pgn

work = Path(__file__).resolve().parents[2] / "build/signals"
with (work / "filter-reset-screen/games.pgn").open() as f:
    games = sorted(
        iter(lambda: chess.pgn.read_game(f), None),
        key=lambda g: (int(g.headers["Round"]), g.headers["White"]),
    )
lines = []
for game in games[::2][:8]:
    moves = [m.uci() for m in game.mainline_moves()]
    lines.append("ucinewgame")
    for ply in range(16, min(116, len(moves)), 2):
        lines.append("position startpos moves " + " ".join(moves[:ply]))

for mb, nodes in [(32, 12000), (1, 12000), (32, 60000)]:
    with sp.Popen(
        [work / "pressure", "--uci", "--no-polyglot"],
        stdin=sp.PIPE,
        stdout=sp.PIPE,
        stderr=sp.PIPE,
        text=True,
        env=dict(os.environ, SKAKS_UCI_LOG=os.devnull),
    ) as p:

        def run(cmd, token):
            print(cmd, file=p.stdin, flush=True)
            for line in p.stdout:
                if line.startswith(token):
                    return
            raise RuntimeError(cmd)

        run("uci", "uciok")
        run(
            f"setoption name Threads value 1\nsetoption name Hash value {mb}\nisready",
            "readyok",
        )
        for cmd in lines:
            if cmd == "ucinewgame":
                run(cmd + "\nisready", "readyok")
            else:
                run(cmd + f"\ngo nodes {nodes}", "bestmove")
        print("quit", file=p.stdin, flush=True)
        for line in p.stderr:
            if line.startswith("pressure "):
                print(mb, nodes, len(lines) - 8, line.strip(), flush=True)
        assert p.wait() == 0
