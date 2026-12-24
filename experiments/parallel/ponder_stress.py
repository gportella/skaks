"""Exercise active UCI cancellation, option changes, new games and shutdown."""

import os
import queue
import subprocess
import sys
import threading

import chess

p = subprocess.Popen(
    [os.path.abspath(sys.argv[1]), "--uci", "--no-polyglot"],
    stdin=-1,
    stdout=-1,
    text=True,
    env=dict(os.environ, SKAKS_UCI_LOG=os.devnull),
)
lines = queue.Queue()


def read():
    for line in p.stdout:
        lines.put(line.strip())
    lines.put("EXIT")


threading.Thread(target=read, daemon=True).start()


def send(s):
    print(s, file=p.stdin, flush=True)


def until(prefix, board=None):
    while True:
        s = lines.get(timeout=8)
        assert s != "EXIT", p.poll()
        if s.startswith("bestmove"):
            assert board and prefix == "bestmove", s
            b = board.copy()
            b.push_uci(s.split()[1])
            if "ponder" in s:
                b.push_uci(s.split()[-1])
        if s.startswith(prefix):
            return s


try:
    send("uci")
    until("uciok")
    send(
        "setoption name Ponder value true\nsetoption name Hash value 128\nsetoption name Threads value 8\nisready"
    )
    until("readyok")
    positions = ["e2e4 e7e5", "d2d4 g8f6", "g1f3 c7c5", "c2c4 e7e6"]
    for i in range(60):
        moves = positions[i % 4]
        b = chess.Board()
        for m in moves.split():
            b.push_uci(m)
        send("position startpos moves " + moves)
        send("go wtime 2000 btime 2000 winc 20 binc 20 ponder")
        until("info depth 5 ")
        if i % 5 == 0:
            send("setoption name Threads value 1\nisready")
            until("readyok")
            send("setoption name Threads value 8")
        elif i % 5 == 1:
            send("ucinewgame\nisready")
            until("readyok")
        else:
            send("ponderhit" if i % 5 == 2 else "stop")
            until("bestmove", b)
        send("position startpos moves " + moves + "\ngo depth 5")
        until("bestmove", b)
    send("go infinite")
    until("info depth 5 ")
    send("quit")
    p.wait(timeout=8)
    assert p.returncode == 0
    print(
        "60 ponder cycles with stop, hits, active resize and new game, 60 legal follow-ups, active quit passed"
    )
finally:
    if p.poll() is None:
        p.kill()
        p.wait()
