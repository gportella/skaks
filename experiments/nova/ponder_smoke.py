"""Smoke-test Ponder at the GUI's 8-thread settings with a real UCI session."""

import os
from pathlib import Path
from queue import Queue, Empty
import subprocess
import sys
import threading
import time
import chess


def exercise(binary):
    lines = Queue()
    with subprocess.Popen(
        [str(Path(binary).resolve()), "--uci", "--no-polyglot"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
        env={**os.environ, "SKAKS_UCI_LOG": os.devnull},
    ) as proc:

        def read_output():
            for line in proc.stdout:
                lines.put(line.strip())
            lines.put(None)

        def send(command):
            print(command, file=proc.stdin, flush=True)

        def receive(prefix, timeout=10):
            end = time.monotonic() + timeout
            while True:
                try:
                    line = lines.get(timeout=max(0, end - time.monotonic()))
                except Empty:
                    raise RuntimeError(f"No {prefix} within {timeout}s") from None
                if line is None:
                    raise RuntimeError("Engine exited unexpectedly")
                if line.startswith(prefix):
                    return line
                if line.startswith("bestmove"):
                    raise RuntimeError(f"Unexpected early move {line}")

        threading.Thread(target=read_output, daemon=True).start()
        try:
            send("uci")
            print(receive("id name"))
            receive("uciok")
            for key, value in [
                ("Threads", 8),
                ("Hash", 128),
                ("Ponder", "true"),
                ("Fast Root Search", "true"),
            ]:
                send(f"setoption name {key} value {value}")
            send("ucinewgame")
            send("isready")
            receive("readyok")
            board = chess.Board()
            for uci in ("e2e4", "c7c5", "g1f3", "d7d6"):
                board.push_uci(uci)
            for finish in ("ponderhit", "stop"):
                send("position fen " + board.fen())
                send("go ponder wtime 3000 btime 3000 winc 50 binc 50")
                receive("info depth")
                time.sleep(0.3)
                send("isready")
                receive("readyok")
                send(finish)
                response = receive("bestmove")
                print(finish, response)
                move = board.parse_uci(response.split()[1])
                assert move in board.legal_moves
                board.push(move)
            send("position fen " + board.fen())
            send("go depth 6")
            response = receive("bestmove")
            assert board.parse_uci(response.split()[1]) in board.legal_moves
            print("fresh search", response)
        finally:
            if proc.poll() is None:
                send("quit")
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    raise
        assert proc.returncode == 0


if __name__ == "__main__":
    exercise(sys.argv[1])
