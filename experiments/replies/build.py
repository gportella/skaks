"""Recompile the affected translation units with a private header overlay."""

from pathlib import Path
import shlex
import subprocess as sp
import sys
import difflib
from experiments.depth.build_trials import root, build

work = root / "build/replies"
work.mkdir(exist_ok=True)
header = "include/chess/move_ordering.hpp"
targets = [("src/skaks", ""), ("tests/chess_engine_tests", "-tests")]


def replace(code, old, new, n=1):
    assert code.count(old) == n, old
    return code.replace(old, new)


def rich_history():
    h = (root / header).read_text()
    h = replace(h, "#include <span>", "#include <span>\n#include <vector>")
    h = replace(
        h,
        "std::array<std::array<std::array<int, 64>, 64>, kPieceSlots>",
        "std::vector<std::array<std::array<int, 6 * 64>, 64>>",
    )
    h = replace(
        h,
        "  Table entries_{};\n  int max_value_",
        """  // The parent piece already identifies the side to move.
  static std::size_t reply(const Move& move) {
    return ((static_cast<std::size_t>(move.moving_pc) - 1) % 6) * 64 + move.to;
  }
  Table entries_{kPieceSlots};
  int max_value_""",
    )
    cpp = (root / "src/move_ordering.cpp").read_text()
    cpp = replace(
        cpp,
        "const auto move_to = static_cast<std::size_t>(move.to);",
        "const auto move_to = reply(move);",
        2,
    )
    cpp = replace(
        cpp,
        "[piece][parent->to][move.to]",
        "[piece][parent->to][ContinuationHistoryTable::reply(move)]",
    )
    test = "tests/move_ordering_tests.cpp"
    tests = (
        (root / test).read_text()
        + """
TEST(MoveOrderingHistory, SeparateRepliesToSameSquare) {
  chess::MoveOrderingTables table;
  using P = chess::OccupancyType;
  using S = chess::Square;
  const auto parent = make_quiet_move(S::E7, S::E5, P::bP);
  const auto knight = make_quiet_move(S::G1, S::F3, P::wN);
  const auto pawn = make_quiet_move(S::F2, S::F3, P::wP);
  table.record_continuation(parent, knight, 3, true);
  EXPECT_EQ(table.continuation_score(parent, pawn), 0);
  table.record_cutoff(&parent, pawn, 2, {});
  EXPECT_EQ(table.continuation_score(parent, knight), 9);
  EXPECT_EQ(table.continuation_score(parent, pawn), 4);
  table.reset();
  EXPECT_EQ(table.continuation_score(parent, knight), 0);
}
"""
    )
    return {header: h, "src/move_ordering.cpp": cpp, test: tests}


def threats():
    # Reuse the exact attack test in the ordering experiment, before make_move.
    light = (root / "build/ordercost/light.cpp").read_text()
    helper = light[light.index("struct RecentAttack") : light.index("int quiet_score")]
    cpp = (root / "src/search.cpp").read_text()
    cpp = replace(
        cpp,
        '#include "chess/search.hpp"',
        '#include "chess/search.hpp"\n#include "chess/attack_masks.hpp"',
    )
    cpp = replace(
        cpp, "struct MoveEvaluationResult {", helper + "struct MoveEvaluationResult {"
    )
    cpp = replace(
        cpp,
        "  Undo undo = make_move(board, move);\n  if (scratch.tt)",
        """  const bool escaping = quiet_like && ctx.depth >= 3 && move_number > 1 &&
      ctx.parent_move && RecentAttack(board, ctx.parent_move).bonus(move_code) != 0;
  Undo undo = make_move(board, move);
  if (scratch.tt)""",
    )
    cpp = replace(
        cpp,
        "    if (history_score > 8000) {",
        """    if (escaping) {
      scaled -= 0.5;
    }
    if (history_score > 8000) {""",
    )
    return {"src/search.cpp": cpp}


def commands(target):
    return sp.check_output(
        ["ninja", "-t", "commands", target], cwd=build, text=True
    ).splitlines()


def make(name):
    changes = {}
    if "rich" in name:
        changes.update(rich_history())
    if "guard" in name:
        changes.update(threats())
    if "light" in name:
        changes["src/moves.cpp"] = (root / "build/ordercost/light.cpp").read_text()
    assert changes
    overlay = work / (name + "-src")
    patch = []
    for path, code in changes.items():
        dest = overlay / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(code)
        patch.extend(
            difflib.unified_diff(
                (root / path).read_text().splitlines(True),
                code.splitlines(True),
                "a/" + path,
                "b/" + path,
            )
        )
    (work / (name + ".patch")).write_text("".join(patch))
    deps = set()
    if header in changes:
        for line in sp.check_output(
            ["ninja", "-t", "deps"], cwd=build, text=True
        ).splitlines():
            if line and not line.startswith(" "):
                obj = line.split(":")[0]
            if line.strip() == str(root / header):
                deps.add(obj)
        assert len(deps) >= 6, deps
    cache = {}
    for target, suffix in targets:
        lines = commands(target)
        link = shlex.split(lines[-1].split("&&")[1])
        link[link.index("-o") + 1] = str(work / (name + suffix))
        for line in lines:
            if " -c " not in line or " -MD " not in line:
                continue
            cmd = shlex.split(line)
            obj = cmd[cmd.index("-o") + 1]
            path = Path(cmd[-1])
            if not path.is_relative_to(root):
                continue
            rel = str(path.relative_to(root))
            if obj not in deps and rel not in changes:
                continue
            if obj not in cache:
                dest = overlay / (path.name + ".o")
                cache[obj] = str(dest)
                args = cmd[: cmd.index("-MD")]
                args.insert(1, "-I" + str(overlay / "include"))
                source = overlay / rel if rel in changes else path
                sp.run(
                    args + ["-I", path.parent, "-o", dest, "-c", source],
                    cwd=build,
                    check=True,
                )
            if obj in link:
                link[link.index(obj)] = cache[obj]
            else:
                link.insert(link.index("src/libchess_engine_core.a"), cache[obj])
        assert cache
        sp.run(link, cwd=build, check=True)
    assert deps <= cache.keys()
    with (work / (name + ".log")).open("w") as log:
        sp.run([work / (name + "-tests")], stdout=log, stderr=sp.STDOUT, check=True)
    print("verified", name, flush=True)


for name in sys.argv[1:]:
    make(name)
