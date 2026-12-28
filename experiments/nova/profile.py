"""One process per root so counters cannot carry over between searches."""

from collections import Counter
import os
import re
import subprocess
import sys
from pathlib import Path

positions = Path(sys.argv[1]).read_text().splitlines()[:24]
for exe in sys.argv[2:]:
    results = Counter()
    env = {k: v for k, v in os.environ.items() if not k.startswith("SKAKS_")}
    env.update(
        SKAKS_SEARCH_STATS="1", SKAKS_SEARCH_STATS_PRINT="1", SKAKS_UCI_LOG=os.devnull
    )
    for fen in positions:
        with subprocess.Popen(
            [exe, "--uci", "--no-polyglot"],
            text=True,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            env=env,
        ) as p:
            print(
                "uci\nsetoption name Threads value 1\nsetoption name Hash value 128\nsetoption name Fast Root Search value true\nisready\nposition fen "
                + fen
                + "\ngo depth 10",
                file=p.stdin,
                flush=True,
            )
            record = {}
            for line in p.stdout:
                if line.startswith("[search-stats]"):
                    record = dict(
                        (k, int(v)) for k, v in re.findall(r"(\w+)=(\d+)\b", line)
                    )
                if line.startswith("bestmove"):
                    break
            print("quit", file=p.stdin, flush=True)
            assert record, exe
            results.update(
                {
                    k: v
                    for k, v in record.items()
                    if not k.startswith("avg_") and not k.endswith("_rate")
                }
            )
    print(exe, dict(results), flush=True)
