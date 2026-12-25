"""Reconstruct the control and compile isolated experimental binaries."""

from pathlib import Path
import argparse
import shlex
import subprocess as sp

parser = argparse.ArgumentParser()
parser.add_argument(
    "variant",
    choices=[
        "control",
        "previous",
        "trial",
        "probe",
        "guard",
        "second",
        "cutquiet",
        "cutsee",
        "lastsee",
        "propagate",
    ],
    nargs="?",
    default="trial",
)
variant = parser.parse_args().variant
lab = Path(__file__).resolve().parent
root = lab.parents[1]
work = root / "build/decisions"
work.mkdir(exist_ok=True)
build = root / "build/release"
commands = sp.check_output(
    ["ninja", "-t", "commands", "src/skaks"], cwd=build, text=True
).splitlines()
link = shlex.split(commands[-1].split("&&")[1])
link[link.index("-o") + 1] = str(work / variant)
for name in ["engine", "search"] if variant == "trial" else ["search"]:
    original = root / "src" / (name + ".cpp")
    source = original
    if name == "search":
        previous = work / "previous-source.cpp"
        with (lab / "cutquiet.patch").open() as stream:
            sp.run(
                ["patch", "-R", "-o", str(previous), str(original)],
                stdin=stream,
                check=True,
            )
        source = previous
        if variant in ("control", "trial", "probe"):
            source = work / "before.cpp"
            with (lab.parent / "budget/first.patch").open() as stream:
                sp.run(
                    ["patch", "-R", "-o", str(source), str(previous)],
                    stdin=stream,
                    check=True,
                )
        if variant == "propagate":
            source = work / "propagate-base.cpp"
            with (lab / "probe.patch").open() as stream:
                sp.run(
                    ["patch", "-o", str(source), str(previous)],
                    stdin=stream,
                    check=True,
                )
    src = work / (variant + "-" + name + ".cpp")
    if variant in ("control", "previous"):
        src = source
    else:
        patch = (
            name if variant == "trial" else ("probe" if variant == "guard" else variant)
        )
        with (lab / (patch + ".patch")).open() as stream:
            sp.run(["patch", "-o", str(src), str(source)], stdin=stream, check=True)
    cmd = shlex.split(next(c for c in commands if c.endswith("-c " + str(original))))
    obj = str(src.with_suffix(".o"))
    sp.run(
        cmd[: cmd.index("-MD")]
        + ["-I", str(original.parent), "-I", str(lab), "-o", obj, "-c", str(src)],
        cwd=build,
        check=True,
    )
    link.insert(link.index("src/libchess_engine_core.a"), obj)
sp.run(link, cwd=build, check=True)
