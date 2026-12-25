"""Verify the SEE guard and match the release to the game-tested executable."""

from pathlib import Path
import tempfile
import os
import subprocess as sp
import chess.pgn
from events import fields

build = Path(__file__).resolve().parents[2] / "build"
with (build / "drive/holdout.pgn").open() as stream:
    boards = [chess.pgn.read_game(stream).end().board() for _ in range(20)]

for binary in [
    "decisions/probe",
    "decisions/guard",
    "budget/first",
    "decisions/previous",
    "decisions/cutquiet",
    "release/src/skaks",
]:
    with (
        tempfile.TemporaryDirectory() as tmp,
        sp.Popen(
            [build / binary, "--uci", "--no-polyglot"],
            stdin=sp.PIPE,
            stdout=sp.PIPE,
            text=True,
            env=dict(
                os.environ, SKAKS_UCI_LOG=os.devnull, SKAKS_DECISION_PATH=tmp + "/probe"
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
                            parts[:8],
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
        rows = []
        before = later = 0
        for board in boards:
            request("ucinewgame\nisready", "readyok")
            rows.append(request(f"position fen {board.fen()}\ngo depth 7", "bestmove"))
            path = Path(tmp, "probe.events")
            if path.exists():
                for line in path.read_text().splitlines():
                    event = dict(zip(fields, line.split(), strict=True))
                    if event["kind"] == "see":
                        if int(event["rank"]) == 1:
                            before += 1
                        else:
                            later += 1
        print("quit", file=proc.stdin, flush=True)
        if binary == "decisions/probe":
            assert before > 0 and later > 0
        elif binary == "decisions/guard":
            assert before == 0 and later > 0
            guarded = rows
        elif binary == "decisions/cutquiet":
            assert rows != guarded
            candidate = rows
        elif binary == "release/src/skaks":
            assert rows == candidate
        else:
            assert rows == guarded
        print(binary, "passed", before, later)
