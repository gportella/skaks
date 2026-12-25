"""Compare the release with the tested engine across multi-move games."""

from pathlib import Path
import os
import subprocess as sp
import chess.pgn
import sys

build = Path(__file__).resolve().parents[2] / "build"
work = build / "signals"
candidate = sys.argv[1]
with (work / "filter-reset-screen/games.pgn").open() as f:
    games = sorted(
        iter(lambda: chess.pgn.read_game(f), None),
        key=lambda g: (int(g.headers["Round"]), g.headers["White"]),
    )


def replay(engine):
    results = []
    with sp.Popen(
        [engine, "--uci", "--no-polyglot"],
        text=True,
        stdin=sp.PIPE,
        stdout=sp.PIPE,
        stderr=sp.DEVNULL,
        env=dict(os.environ, SKAKS_UCI_LOG=os.devnull),
    ) as p:

        def request(cmd, token):
            print(cmd, file=p.stdin, flush=True)
            data = []
            for line in p.stdout:
                if line.startswith("info depth ") and " pv " in line:
                    fields = line.split()
                    data.append(
                        (
                            fields[:8],
                            fields[fields.index("nodes") + 1],
                            fields[fields.index("pv") + 1 :],
                        )
                    )
                if line.startswith(token):
                    return data, line
            raise RuntimeError(cmd)

        request("uci", "uciok")
        request(
            "setoption name Threads value 1\nsetoption name Hash value 32\nisready",
            "readyok",
        )
        for game in games[::2][:8]:
            request("ucinewgame\nisready", "readyok")
            moves = [m.uci() for m in game.mainline_moves()]
            for ply in range(16, min(56, len(moves)), 2):
                result = request(
                    "position startpos moves "
                    + " ".join(moves[:ply])
                    + "\ngo nodes 12000",
                    "bestmove",
                )
                assert result[0]
                results.append(result)
        print("quit", file=p.stdin, flush=True)
        assert p.wait() == 0
    return results


expected = replay(work / candidate)
actual = replay(build / "release/src/skaks")
for i, (a, b) in enumerate(zip(expected, actual, strict=True)):
    assert a == b, (i, a, b)
print(len(actual), "matching searches")
