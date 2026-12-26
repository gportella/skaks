"""Link isolated root PVS and larger NNUE cache trials against a built Release."""

import difflib
import sys
import shlex
import subprocess as sp
from pathlib import Path

root = Path(__file__).resolve().parents[2]
build = root / "build/release"
work = root / "build/depth"
work.mkdir(exist_ok=True)
commands = sp.check_output(
    ["ninja", "-t", "commands", "src/skaks"], cwd=build, text=True
).splitlines()


def variant(name, source, changes):
    original = root / source
    text = original.read_text()
    for old, new in changes:
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    trial = work / (name + ".cpp")
    trial.write_text(text)
    (work / (name + ".patch")).write_text(
        "".join(
            difflib.unified_diff(
                original.read_text().splitlines(True),
                text.splitlines(True),
                source,
                source,
            )
        )
    )
    cmd = shlex.split(next(c for c in commands if c.endswith("-c " + str(original))))
    obj = trial.with_suffix(".o")
    sp.run(
        cmd[: cmd.index("-MD")] + ["-I", original.parent, "-o", obj, "-c", trial],
        cwd=build,
        check=True,
    )
    for target, suffix in [("src/skaks", ""), ("tests/chess_engine_tests", "-tests")]:
        link = shlex.split(
            sp.check_output(["ninja", "-t", "commands", target], cwd=build, text=True)
            .splitlines()[-1]
            .split("&&")[1]
        )
        link[link.index("-o") + 1] = str(work / (name + suffix))
        link.insert(link.index("src/libchess_engine_core.a"), str(obj))
        sp.run(link, cwd=build, check=True)


def campaign():
    global work
    work = root / "build/campaign"
    work.mkdir(exist_ok=True)
    variant("control", "src/search.cpp", [])
    variant(
        "protect",
        "src/search.cpp",
        [
            (
                "    if (history_score > 8000) {",
                """    // Give quiet replies with strong recent evidence half a ply back.
    if (ctx.parent_move && child_depth >= 3 &&
        scratch.ordering.continuation_score(*ctx.parent_move, move) >= 64) {
      scaled -= 0.5;
    }
    if (history_score > 8000) {""",
            )
        ],
    )
    variant(
        "cache",
        "sf_nnue/stockfish18/skaks_adapter.cpp",
        [("score_count = 1u << 14", "score_count = 1u << 18")],
    )


if __name__ == "__main__" and sys.argv[1:] == ["campaign"]:
    campaign()
elif __name__ == "__main__":
    variant(
        "pvs",
        "src/search.cpp",
        [
            (
                "  bool quiet_scout = false;",
                "  bool quiet_scout = false;\n  bool root_pvs = false;",
            ),
            (
                "    scratch.quiet_scout =",
                "    scratch.root_pvs = true;\n    scratch.quiet_scout =",
            ),
            (
                """    const bool use_pvs = ctx.allow_pvs && ctx.is_pv && !is_first_move &&
                             (ctx.ply_from_root > 0 || late_root) &&
                             mate_safe_window && ctx.beta - ctx.alpha > 1;""",
                """    const bool root_scout = ctx.ply_from_root == 0 && scratch.root_pvs &&
                                ctx.alpha > -MATE_BOUND && ctx.alpha < MATE_BOUND;
        const bool use_pvs = ctx.allow_pvs && ctx.is_pv && !is_first_move &&
                             (root_scout || ((ctx.ply_from_root > 0 || late_root) &&
                                             mate_safe_window)) &&
                             ctx.beta - ctx.alpha > 1;""",
            ),
        ],
    )
    variant(
        "cache",
        "sf_nnue/stockfish18/skaks_adapter.cpp",
        [("score_count = 1u << 14", "score_count = 1u << 18")],
    )
