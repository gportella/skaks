"""Build experiments without replacing the release or Ponder executable."""

from pathlib import Path
import shlex
import subprocess as sp
import sys

lab = Path(__file__).resolve().parent
root = lab.parents[1]
work = root / "build/budget"
work.mkdir(exist_ok=True)
build = root / "build/release"
commands = sp.check_output(
    ["ninja", "-t", "commands", "src/skaks"], cwd=build, text=True
).splitlines()
for name in sys.argv[1:]:
    patch = lab / (name + ".patch")
    original = root / "src" / patch.read_text().splitlines()[0].split()[1]
    src = work / (name + ".cpp")
    # These screens predate the first-move SEE guard.
    previous = work / "before-cutquiet.cpp"
    with (lab.parent / "decisions/cutquiet.patch").open() as stream:
        sp.run(
            ["patch", "-R", "-o", str(previous), str(original)],
            stdin=stream,
            check=True,
        )
    before = work / "before-first.cpp"
    with (lab / "first.patch").open() as stream:
        sp.run(
            ["patch", "-R", "-o", str(before), str(previous)], stdin=stream, check=True
        )
    with patch.open() as stream:
        sp.run(["patch", "-o", str(src), str(before)], stdin=stream, check=True)
    cmd = shlex.split(next(c for c in commands if c.endswith("-c " + str(original))))
    obj = str(src.with_suffix(".o"))
    sp.run(
        cmd[: cmd.index("-MD")]
        + ["-I", str(original.parent), "-o", obj, "-c", str(src)],
        cwd=build,
        check=True,
    )
    link = shlex.split(commands[-1].split("&&")[1])
    link[link.index("-o") + 1] = str(work / name)
    link.insert(link.index("src/libchess_engine_core.a"), obj)
    sp.run(link, cwd=build, check=True)
