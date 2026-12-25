"""Count actual cache misses in a disposable one-thread telemetry binary."""

from pathlib import Path
import subprocess as sp
import shlex
from baseline import source

root = Path(__file__).resolve().parents[2]
work = root / "build/cuts"
build = root / "build/release"
commands = sp.check_output(
    ["ninja", "-t", "commands", "src/skaks"], cwd=build, text=True
).splitlines()
objects = []
for path, anchor, change in [
    (
        "sf_nnue/stockfish18/skaks_adapter.cpp",
        "const auto score = eval->evaluate(position);",
        "++nnue_calls; const auto score = eval->evaluate(position);",
    ),
    (
        "src/search.cpp",
        '<< "[search-stats] q_nodes="',
        '<< "[search-stats] nnue_calls=" << std::exchange(nnue_calls, 0ULL) << " q_nodes="',
    ),
]:
    src = root / path
    dst = work / ("count-" + src.name)
    code = source(path)
    assert code.count(anchor) == 1
    dst.write_text(
        ("" if "adapter" in path else "extern ")
        + "thread_local unsigned long long nnue_calls;\n"
        + code.replace(anchor, change)
    )
    cmd = shlex.split(next(c for c in commands if c.endswith("-c " + str(src))))
    obj = dst.with_suffix(".o")
    sp.run(
        cmd[: cmd.index("-MD")] + ["-I", src.parent, "-o", obj, "-c", dst],
        cwd=build,
        check=True,
    )
    objects.append(obj)
link = shlex.split(commands[-1].split("&&")[1])
link[link.index("-o") + 1] = work / "count"
link[
    link.index("src/libchess_engine_core.a") : link.index("src/libchess_engine_core.a")
] = objects
sp.run(link, cwd=build, check=True)
