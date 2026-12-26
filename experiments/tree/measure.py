"""One worker, cold TT per position, cumulative counters to each completed depth."""

from contextlib import ExitStack
from pathlib import Path
import json
import os
import subprocess as sp
import re
import chess.pgn
from experiments.cuts.bench import request

work = Path("build/tree")
positions = Path("experiments/depth/positions.fen").read_text().splitlines()


def launch(stack, engine, keep=False, override=None):
    skaks = engine in ("skaks", "original", "keep", "plain", "beta")
    binary = dict(
        skaks=work / "audit",
        original="build/release/src/skaks",
        sable=work / "metered",
        stable="build/sable-comparison/stable/target/release/sable-engine",
        keep=work / "audit",
        plain=work / "audit",
        beta=work / "audit",
    )[engine]
    if override is not None:
        binary = override
    env = dict(
        os.environ,
        SKAKS_UCI_LOG=os.devnull,
        SKAKS_SEARCH_STATS="1",
        SKAKS_SEARCH_STATS_PRINT="1",
    )
    for key in ["SKAKS_ROOT_LMR", "SKAKS_QUIET_SCOUT", "TREE_KEEP", "TREE_BETA"]:
        env.pop(key, None)
    if engine == "beta":
        env["TREE_BETA"] = "1"
    if keep:
        env["TREE_KEEP"] = "1"
    p = stack.enter_context(
        sp.Popen(
            [binary] + (["--uci", "--no-polyglot"] if skaks else []),
            stdin=sp.PIPE,
            stdout=sp.PIPE,
            stderr=sp.STDOUT,
            text=True,
            env=env,
        )
    )
    stack.callback(lambda: print("quit", file=p.stdin, flush=True))
    request(p, "uci", "uciok")
    opts = "setoption name Threads value 1\nsetoption name Hash value 128\n"
    if skaks:
        opts += (
            "setoption name Fast Root Search value "
            + ("false" if engine == "plain" else "true")
            + "\n"
        )
    request(p, opts + "isready", "readyok")
    return p


def search(p, pos, depth, reset=True):
    request(
        p,
        ("ucinewgame\n" if reset else "") + "position " + pos + "\nisready",
        "readyok",
    )
    lines = request(p, f"go depth {depth}", "bestmove")
    data = {}
    for line in lines:
        if line.startswith("[search-stats]"):
            data.update((k, int(v)) for k, v in re.findall(r"(\w+)=(\d+)\b", line))
        if (
            line.startswith(f"info depth {depth} ")
            and " pv " in line
            and "bound" not in line
        ):
            data["nodes"] = int(re.search(r"\bnodes (\d+)", line)[1])
    data["move"] = lines[-1].split()[1]
    assert data.get("nodes"), lines[-5:]
    return data


def cold():
    rows = []
    with ExitStack() as stack:
        engines = {
            n: launch(stack, n)
            for n in ("skaks", "sable", "original", "stable", "plain", "beta")
        }
        for i, fen in enumerate(positions):
            for d in (6, 8, 10, 12):
                row = dict(i=i, depth=d, fen=fen)
                for n, p in engines.items():
                    if n in ("original", "stable", "plain", "beta") and d != 12:
                        continue
                    row[n] = search(p, "fen " + fen, d)
                if d == 12:
                    for n, m in (("skaks", "original"), ("sable", "stable")):
                        assert all(row[n][k] == row[m][k] for k in ("nodes", "move")), (
                            i,
                            n,
                            row,
                        )
                rows.append(row)
            (work / "cold.json").write_text(json.dumps(rows, indent=2))
            print("verified", i + 1, flush=True)


def warm():
    rows = []
    with ExitStack() as stack:
        games = stack.enter_context(open("build/campaign/sable-long/games.pgn"))
        engines = {n: launch(stack, n, n == "keep") for n in ("skaks", "keep")}
        for i in range(12):
            game = chess.pgn.read_game(games)
            moves = [m.uci() for m in game.mainline_moves()]
            for ply in range(16, min(36, len(moves)), 2):
                pos = "startpos moves " + " ".join(moves[:ply])
                row = {n: search(p, pos, 10, ply == 16) for n, p in engines.items()}
                if ply == 16:
                    assert row["skaks"]["nodes"] == row["keep"]["nodes"]
                rows.append(dict(game=i, ply=ply, **row))
            (work / "warm.json").write_text(json.dumps(rows, indent=2))


if __name__ == "__main__":
    cold()
    warm()
