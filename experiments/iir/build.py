"""Build three isolated search variants using the current Ninja release flags."""

from pathlib import Path
import shlex
import subprocess as sp

lab = Path(__file__).resolve().parent
root = lab.parents[1]
build = root / "build/release"
work = root / "build/iir-review"
work.mkdir(exist_ok=True)
original = root / "src/search.cpp"
sp.run(["ninja", "src/skaks", "tests/chess_engine_tests"], cwd=build, check=True)
commands = sp.check_output(
    ["ninja", "-t", "commands", "src/skaks"], cwd=build, text=True
).splitlines()
compile_cmd = shlex.split(next(c for c in commands if c.endswith("-c " + str(original))))
tests = sp.check_output(
    ["ninja", "-t", "commands", "tests/chess_engine_tests"], cwd=build, text=True
).splitlines()
for name, patch, base in [
    ("pvcut", "pvcut.patch", original),
    ("pv", "pv-only.patch", work / "pvcut.cpp"),
    ("internal", "internal.patch", work / "pvcut.cpp"),
]:
    source = work / (name + ".cpp")
    with (lab / patch).open() as stream:
        sp.run(["patch", "-o", source, base], stdin=stream, check=True)
    obj = str(source.with_suffix(".o"))
    sp.run(
        compile_cmd[: compile_cmd.index("-MD")]
        + ["-I", original.parent, "-o", obj, "-c", source],
        cwd=build,
        check=True,
    )
    for commands_for_target, suffix in [(commands, ""), (tests, "-tests")]:
        link = shlex.split(commands_for_target[-1].split("&&")[1])
        link[link.index("-o") + 1] = str(work / (name + suffix))
        link.insert(link.index("src/libchess_engine_core.a"), obj)
        sp.run(link, cwd=build, check=True)
