"""Test history lifetime, repeatability and the unmodified probe pass."""

import os
from pathlib import Path
import subprocess as sp
import tempfile
import chess
import chess.pgn

build = Path(__file__).resolve().parents[2] / "build"
with (build / "drive/holdout.pgn").open() as f:
    boards = [chess.pgn.read_game(f).end().board() for _ in range(6)]
paths = {
    "base": "decisions/control",
    "control": "decisions/trial",
    "carry": "decisions/trial",
    "adaptive": "decisions/trial",
    "probe": "decisions/probe",
}
for name, path in paths.items():
    with (
        tempfile.TemporaryDirectory() as tmp,
        sp.Popen(
            [build / path, "--uci", "--no-polyglot"],
            stdin=sp.PIPE,
            stdout=sp.PIPE,
            text=True,
            env=dict(
                os.environ,
                SKAKS_CARRY=str(int(name == "carry")),
                SKAKS_ADAPTIVE=str(int(name == "adaptive")),
                SKAKS_UCI_LOG=os.devnull,
                SKAKS_DECISION_PATH=tmp + "/probe",
            ),
        ) as proc,
    ):

        def request(cmd, stop):
            print(cmd, file=proc.stdin, flush=True)
            out = []
            for line in proc.stdout:
                if line.startswith("info depth "):
                    parts = line.split()
                    out.append(
                        (
                            parts[2],
                            parts[4],
                            parts[7],
                            parts[parts.index("nodes") + 1],
                            parts[parts.index("pv") + 1 :],
                        )
                    )
                if line.startswith(stop):
                    return out, line.split()[1:]
            raise RuntimeError(cmd)

        request("uci", "uciok")
        request(
            "setoption name Threads value 1\nsetoption name Hash value 8\nisready",
            "readyok",
        )

        def run(fresh):
            rows = []
            for i, b in enumerate(boards):
                if fresh or i == 0:
                    request("ucinewgame\nisready", "readyok")
                info, move = request(f"position fen {b.fen()}\ngo depth 7", "bestmove")
                assert (
                    info
                    and info[-1][0] == "7"
                    and chess.Move.from_uci(move[0]) in b.legal_moves
                )
                rows.append(info)
            return rows

        cold = run(True)
        warm = run(False)
        assert cold == run(True)
        if name == "base":
            base, series = cold, warm
        elif name == "adaptive":
            assert all(a[:5] == b[:5] for a, b in zip(base, cold))
            assert cold != base
        else:
            assert cold == base
            if name == "carry":
                assert warm != series
            else:
                assert warm == series
        print(name, "passed", flush=True)
        print("quit", file=proc.stdin, flush=True)
