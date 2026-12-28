"""Reproduce the unused, deterministic opening pool for the six Nova tests."""
import random
from pathlib import Path
import sys

from openings import save, unique_games

data, output = map(Path, sys.argv[1:])
seen = set()
for filename in ("rank/fresh", "rank/external", "tree/fresh"):
    positions = list(unique_games(data / (filename + ".pgn"), seen))
pool = positions[152:]
for filename in ("profile/fresh", "ttstudy/fresh", "drive/game-book"):
    pool.extend(unique_games(data / (filename + ".pgn"), seen))
random.Random(273119).shuffle(pool)
save(output, pool, 606)
