"""Compile a patched search against the Ninja release without editing sources."""

from pathlib import Path
import shlex
import subprocess as sp
import sys

lab = Path(__file__).resolve().parent
root = lab.parents[1]
build = root / "build/release"
work = root / "build/signals"
work.mkdir(exist_ok=True)
commands = sp.check_output(
    ["ninja", "-t", "commands", "src/skaks"], cwd=build, text=True
).splitlines()
name = sys.argv[1]
# Preserve the exact trial source. The release factors out the bound predicate.
search = ["persist", "filter"]
variants = {
    "persist": {"search": ["persist"]},
    "reset": {"search": ["persist", "reset"]},
    "decay": {"search": ["persist", "decay"]},
    "filter": {"search": search},
    "capture": {"search": search + ["capture"], "moves": ["capture-moves"]},
    "threat": {"search": search, "moves": ["threat-moves"]},
    "pressure": {"search": search, "transposition_table": ["pressure"]},
}
if name not in variants:
    sys.exit("Choose one of " + ", ".join(variants))
objects = []
for unit, patches in variants[name].items():
    original = root / "src" / (unit + ".cpp")
    src = original
    for patch in patches:
        output = work / (name + "-" + patch + ".cpp")
        with (lab / (patch + ".patch")).open() as stream:
            sp.run(["patch", "-o", output, src], stdin=stream, check=True)
        src = output
    cmd = shlex.split(next(c for c in commands if c.endswith("-c " + str(original))))
    obj = str(src.with_suffix(".o"))
    sp.run(
        cmd[: cmd.index("-MD")]
        + ["-I", original.parent, "-I", lab, "-o", obj, "-c", src],
        cwd=build,
        check=True,
    )
    objects.append(obj)
for target, suffix in [("src/skaks", ""), ("tests/chess_engine_tests", "-tests")]:
    link = shlex.split(
        sp.check_output(["ninja", "-t", "commands", target], cwd=build, text=True)
        .splitlines()[-1]
        .split("&&")[1]
    )
    link[link.index("-o") + 1] = str(work / (name + suffix))
    for obj in objects:
        link.insert(link.index("src/libchess_engine_core.a"), obj)
    sp.run(link, cwd=build, check=True)
