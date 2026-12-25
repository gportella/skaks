"""Build the single-thread lab in isolation from a configured Ninja release."""

from pathlib import Path
import subprocess as sp
import shlex
import sys

lab = Path(__file__).resolve().parent
root = lab.parents[1]
build = root / "build/release"
variants = {
    "lab": ("lab", "search.patch"),
    "tt": ("ttstudy", "tt.patch"),
    "tactical": ("ttstudy/match", "tactical.patch"),
}
folder, patch_name = variants[sys.argv[1] if len(sys.argv) > 1 else "lab"]
work = root / "build" / folder
work.mkdir(parents=True, exist_ok=True)
src = root / "src/search.cpp"
candidate = work / "search.cpp"
with (lab / patch_name).open() as patch:
    sp.run(["patch", "-o", str(candidate), str(src)], stdin=patch, check=True)
lines = sp.check_output(
    ["ninja", "-t", "commands", "src/skaks"], cwd=build, text=True
).splitlines()
compile_cmd = shlex.split(next(x for x in lines if x.endswith("-c " + str(src))))
obj = str(work / "search.o")
sp.run(
    compile_cmd[: compile_cmd.index("-MD")]
    + ["-I", str(lab), "-o", obj, "-c", str(candidate)],
    cwd=build,
    check=True,
)
link = shlex.split(lines[-1].split("&&")[1])
link[link.index("-o") + 1] = str(work / "candidate")
link.insert(link.index("src/libchess_engine_core.a"), obj)
sp.run(link, cwd=build, check=True)
(work / "candidate").replace(work / "skaks")
