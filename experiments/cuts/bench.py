"""Interleaved UCI timing and independent search telemetry on 100 game positions."""

import json
import os
import re
import subprocess as sp
import sys
import time
from pathlib import Path
import chess.pgn
from threading import Timer
from contextlib import ExitStack

build = Path(__file__).resolve().parents[2] / "build"
work = build / "cuts"
work.mkdir(exist_ok=True)


def positions():
    seen = set()
    with (build / "drive/combined-sable/games.pgn").open() as f:
        for i, g in enumerate(iter(lambda: chess.pgn.read_game(f), None)):
            assert not g.errors
            line = list(g.mainline())
            target = min(len(line) - 10, [20, 36, 52, 68, 88][i % 5])
            for node in reversed(line[:target]):
                b = node.board()
                if (
                    b.epd() not in seen
                    and len(b.piece_map()) >= 8
                    and b.legal_moves.count() > 2
                ):
                    seen.add(b.epd())
                    yield b.fen()
                    break


def request(p, cmd, stop):
    print(cmd, file=p.stdin, flush=True)
    lines = []
    for line in p.stdout:
        lines.append(line)
        if line.startswith(stop):
            return lines
    raise RuntimeError(cmd)


def engine(stack, name, stats):
    cmd = (
        [build / "sable-comparison/stable/target/release/sable-engine"]
        if name == "sable"
        else [
            build / "ponder/releases/0.23.0/skaks-0.22.0-backup"
            if name == "release"
            else work / name,
            "--uci",
            "--no-polyglot",
        ]
    )
    if name == "metered":
        cmd = [work / name]
    env = dict(os.environ, SKAKS_UCI_LOG=os.devnull)
    if stats:
        env.update(SKAKS_SEARCH_STATS="1", SKAKS_SEARCH_STATS_PRINT="1")
    p = sp.Popen(
        cmd, stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.STDOUT, text=True, env=env
    )
    stack.enter_context(p)
    stack.callback(lambda: print("quit", file=p.stdin, flush=True))
    print(
        next(line for line in request(p, "uci", "uciok") if line.startswith("id name")),
        flush=True,
    )
    request(
        p,
        "setoption name Threads value 1\nsetoption name Hash value 32\nisready",
        "readyok",
    )
    request(p, "position startpos\ngo depth 5", "bestmove")
    return p


def run(p, fen, limit):
    request(p, "ucinewgame\nposition fen " + fen + "\nisready", "readyok")
    t = time.perf_counter()
    if limit == "infinite":
        timer = Timer(0.150, lambda: print("stop", file=p.stdin, flush=True))
        timer.start()
        try:
            lines = request(p, "go infinite", "bestmove")
        finally:
            timer.cancel()
            timer.join()
    else:
        lines = request(p, "go " + limit, "bestmove")
    ms = 1000 * (time.perf_counter() - t)
    depths = {}
    stats = {}
    for line in lines:
        if line.startswith("[search-stats]"):
            stats = {k: int(v) for k, v in re.findall(r"(\w+)=(\d+)\b", line)}
        if line.startswith("info ") and " pv " in line and "bound" not in line:
            data = {
                k: int(v)
                for k, v in re.findall(r"\b(depth|seldepth|nodes|time|nps) (\d+)", line)
            }
            if "nodes" in data and "depth" in data:
                depths.setdefault(data["depth"], data)
    if not depths:
        raise RuntimeError(lines[-4:])
    return dict(fen=fen, ms=ms, move=lines[-1].split()[1], depths=depths, stats=stats)


if __name__ == "__main__":
    mode, *names = sys.argv[1:]
    fens = list(positions())
    assert len(fens) == 100
    with ExitStack() as stack:
        engines = {name: engine(stack, name, mode == "stats") for name in names}
        outputs = {
            name: stack.enter_context((work / f"{name}-{mode}.jsonl").open("w"))
            for name in names
        }
        for i, fen in enumerate(fens):
            for name in names if i % 2 == 0 else names[::-1]:
                row = run(
                    engines[name],
                    fen,
                    {
                        "time": "movetime 200",
                        "depth": "depth 8",
                        "stats": "depth 8",
                        "equal": "infinite",
                    }[mode],
                )
                print(json.dumps(row), file=outputs[name], flush=True)
