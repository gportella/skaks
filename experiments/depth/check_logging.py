"""Check that the UCI transcript is opt-in and appended across processes."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

with tempfile.TemporaryDirectory() as d:
    log = Path(d) / "protocol.log"
    marker = "test-log-" + os.urandom(12).hex()
    default = Path("/tmp/skaks-uci.log")
    start = default.stat().st_size if default.exists() else 0
    for setting in (None, "", str(log), str(log)):
        env = os.environ.copy()
        env.pop("SKAKS_UCI_LOG", None)
        if setting is not None:
            env["SKAKS_UCI_LOG"] = setting
        run = subprocess.run(
            [sys.argv[1], "--uci"], env=env, text=True, capture_output=True,
            input=f"uci\nsetoption name {marker} value true\nisready\nquit\n",
            check=True, timeout=15,
        )
        assert "readyok" in run.stdout
    assert log.read_text().count("out: readyok") == 2
    assert log.read_text().count("in: setoption name " + marker) == 2
    if default.exists():
        with default.open("rb") as f:
            f.seek(start)
            assert marker.encode() not in f.read()
    print("Default, empty, explicit and append logging passed")
