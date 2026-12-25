"""Compile a patched search against the Ninja release without editing sources."""

from pathlib import Path
import shlex
import sys
import subprocess as sp


lab = Path(__file__).resolve().parent
root = lab.parents[1]
build = root / "build/release"
work = root / "build/learning"
work.mkdir(exist_ok=True)
commands = sp.check_output(
    ["ninja", "-t", "commands", "src/skaks"], cwd=build, text=True
).splitlines()
name = sys.argv[1].removeprefix("--") if len(sys.argv) > 1 else "trial"
if name in ("root", "prune", "vote"):
    lab = lab.parent / "profile"
patches = {
    "split": [],
    "root": ["root"],
    "vote": ["root", "vote"],
    "prune": ["prune"],
    "trial": ["trial"],
    "audit": ["trial", "audit"],
}[name]
original = root / "src" / "search.cpp"
# Reconstruct the frozen split-search reference even after the main search
# changes. Leave the working tree and the live release binary untouched.
base = work / (name + "-base.cpp")
base.write_bytes(
    sp.check_output(
        ["git", "show", "3b1b8fde59ed7810f7623f506fb1eed340998ff4:src/search.cpp"],
        cwd=root,
    )
)
src = work / (name + "-split.cpp")
with (lab.parent / "profile/baseline.patch").open() as stream:
    sp.run(["patch", "-o", src, base], stdin=stream, check=True)
for patch in patches:
    output = work / (name + "-" + patch + ".cpp")
    with (lab / (patch + ".patch")).open() as stream:
        sp.run(["patch", "-o", output, src], stdin=stream, check=True)
    src = output
cmd = shlex.split(next(c for c in commands if c.endswith("-c " + str(original))))
obj = str(src.with_suffix(".o"))
sp.run(
    cmd[: cmd.index("-MD")] + ["-I", original.parent, "-I", lab, "-o", obj, "-c", src],
    cwd=build,
    check=True,
)
for target, suffix in [("src/skaks", ""), ("tests/chess_engine_tests", "-tests")]:
    if suffix and name == "audit":
        continue
    link = shlex.split(
        sp.check_output(["ninja", "-t", "commands", target], cwd=build, text=True)
        .splitlines()[-1]
        .split("&&")[1]
    )
    link[link.index("-o") + 1] = str(work / (name + suffix))
    link.insert(link.index("src/libchess_engine_core.a"), obj)
    sp.run(link, cwd=build, check=True)
