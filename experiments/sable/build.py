"""Link isolated variant objects against the existing Skaks Ninja release."""

from pathlib import Path
import shlex
import shutil
import sys
import subprocess as sp

lab = Path(__file__).resolve().parent
root = lab.parents[1]
work = root / "build/chase"
work.mkdir(exist_ok=True)
build = root / "build/release"
commands = sp.check_output(
    ["ninja", "-t", "commands", "src/skaks"], cwd=build, text=True
).splitlines()
layered = {"guard", "history", "scout", "quiet"}
experiments = layered | {"drive", "leaf", "combined", "installed-base"}
variants = {
    "combined": ["combined"],
    "installed-base": ["installed-base"],
    "leaf": ["leaf"],
    "guard": ["guard"],
    "scout": ["scout"],
    "history": ["history"],
    "quiet": ["quiet"],
    "drive": ["drive"],
    "threat": ["moves"],
    "retry": ["search"],
    "both": ["moves", "search"],
    "shallow": ["shallow"],
    "context": ["context_search", "context_moves"],
    "stack": ["stack_search", "context_moves"],
}
selected = sys.argv[1:] or [v for v in variants if v not in experiments]
for name in sorted({n for v in selected for n in variants[v]}):
    original = root / "src" / ("moves.cpp" if name.endswith("moves") else "search.cpp")
    src = work / (name + ".cpp")
    patch_name = "context_search" if name == "stack_search" else name
    patch_dir = lab.parent / "drive" if name in experiments else lab
    if name in layered:
        patch_name = "drive"
    # The winner now lives in src/search.cpp. Reconstruct the earlier
    # control in the build tree before applying any historical experiments.
    if name == "combined":
        shutil.copyfile(original, src)
    elif original.name == "search.cpp":
        with (lab.parent / "drive/combined.patch").open() as patch:
            sp.run(
                ["patch", "-R", "-o", str(src), str(original)], stdin=patch, check=True
            )
        if name != "installed-base":
            with (patch_dir / (patch_name + ".patch")).open() as patch:
                sp.run(["patch", str(src)], stdin=patch, check=True)
    else:
        with (patch_dir / (patch_name + ".patch")).open() as patch:
            sp.run(["patch", "-o", str(src), str(original)], stdin=patch, check=True)
    if name in layered:
        with (patch_dir / f"{name}.patch").open() as patch:
            sp.run(["patch", str(src)], stdin=patch, check=True)
    if name == "stack_search":
        with (lab / "shallow.patch").open() as patch:
            sp.run(["patch", str(src)], stdin=patch, check=True)
    cmd = shlex.split(next(c for c in commands if c.endswith("-c " + str(original))))
    sp.run(
        cmd[: cmd.index("-MD")]
        + ["-I", str(lab), "-o", str(src.with_suffix(".o")), "-c", str(src)],
        cwd=build,
        check=True,
    )
for variant in selected:
    objects = variants[variant]
    link = shlex.split(commands[-1].split("&&")[1])
    link[link.index("-o") + 1] = str(work / variant)
    for name in objects:
        link.insert(link.index("src/libchess_engine_core.a"), str(work / (name + ".o")))
    sp.run(link, cwd=build, check=True)
