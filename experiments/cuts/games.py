"""Audit color-reversed openings and compare the first ten turns per side."""

from pathlib import Path
from experiments.signals.report import check

lab = Path(__file__).resolve().parent

work = lab.parents[1] / "build/cuts"
screen = set()
for name in ("quiet", "shallow", "both"):
    lines = set()
    check(work / f"{name}-control-screen", seen=lines)
    assert len(lines) == 60 and (not screen or lines == screen)
    screen = lines
check(work / "quiet-control-confirm", seen=screen)
clock = set()
check(work / "clock", seen=clock)
assert len(clock) == 100 and not clock.intersection(screen)
for budget in (12000, 60000):
    lines = set()
    check(work / f"replay-{budget}", seen=lines)
    assert lines == clock
