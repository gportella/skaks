"""Reconstruct the uncached adapter and link standalone test engines."""

from pathlib import Path
import shlex
import subprocess as sp

lab = Path(__file__).resolve().parent
root = lab.parents[1]
build = root / "build/release"
work = root / "build/speed"
work.mkdir(exist_ok=True)
cmds = sp.check_output(
    ["ninja", "-t", "commands", "src/skaks"], cwd=build, text=True
).splitlines()
adapter = root / "sf_nnue/stockfish18/skaks_adapter.cpp"
search = root / "src/search.cpp"


def compile_object(original, source, patch, input_src, reverse=False):
    with (lab / patch).open() as stream:
        sp.run(
            ["patch", *(["-R"] if reverse else []), "-o", str(source), str(input_src)],
            stdin=stream,
            check=True,
        )
    cmd = shlex.split(next(c for c in cmds if c.endswith("-c " + str(original))))
    obj = str(source.with_suffix(".o"))
    sp.run(
        cmd[: cmd.index("-MD")]
        + ["-I", str(original.parent), "-o", obj, "-c", str(source)],
        cwd=build,
        check=True,
    )
    return obj


def link_engine(name, objects):
    link = shlex.split(cmds[-1].split("&&")[1])
    link[link.index("-o") + 1] = str(work / name)
    for obj in objects:
        link.insert(link.index("src/libchess_engine_core.a"), obj)
    sp.run(link, cwd=build, check=True)


source = work / "before.cpp"
base = compile_object(adapter, source, "cache.patch", adapter, True)
link_engine("base", [base])
link_engine("hits", [compile_object(adapter, work / "hits.cpp", "hits.patch", source)])
link_engine(
    "early", [base, compile_object(search, work / "early.cpp", "early.patch", search)]
)
