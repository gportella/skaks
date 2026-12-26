"""Compile isolated lab engines with the current Release flags and objects."""

from pathlib import Path
import sys
import shlex
import subprocess as sp
from experiments.depth.build_trials import root, build

work = root / "build/nnue_lab"
work.mkdir(exist_ok=True)
header = "include/chess/transposition_table.hpp"
adapter = "sf_nnue/stockfish18/skaks_adapter.cpp"
eval_cpp = "sf_nnue/stockfish18/src/evaluate.cpp"
sources = {}


def edit(path, old, new):
    text = sources.get(path, (root / path).read_text())
    assert text.count(old) == 1, old
    sources[path] = text.replace(old, new)


edit(
    header,
    "class TranspositionTable {\npublic:",
    "class TranspositionTable {\npublic:\n  nnue_lab::Scores raw;",
)
edit(
    "src/transposition_table.cpp",
    "  mask_ = cluster_count - 1U;",
    """  mask_ = cluster_count - 1U;
  // One sixteenth of the hash budget in additional entries, disabled by default.
  raw.resize(std::getenv("LAB_SHARED") ? std::max<std::size_t>(1,cluster_count / 4) : 0);""",
)
edit(
    "src/transposition_table.cpp",
    "void TranspositionTable::clear() {",
    "void TranspositionTable::clear() {\n  raw.clear();",
)
edit(
    "src/search.cpp",
    "  scratch.tt = tt;",
    """  scratch.tt = tt;
  nnue_lab::Scope eval_scope(tt && !tt->raw.slots.empty() ? &tt->raw : nullptr);""",
)
edit(
    adapter,
    "  int cached_score() {",
    """#ifdef LAB_COUNTS
  unsigned long long evals = 0;
  std::array<unsigned long long, nnue::AccumulatorStack::MaxSize> at_push{};
#endif
  int cached_score() {
    LAB_COUNT(probes);""",
)
edit(
    adapter,
    """    if (entry.key == key && entry.clock == clock)
      return entry.score;
    const auto score = eval->evaluate(position);""",
    """    if (entry.key == key && entry.clock == clock) {
      LAB_COUNT(local);
      return entry.score;
    }
    auto* store = nnue_lab::current;
    auto* slot = store ? &store->slots[key & (store->slots.size() - 1)] : nullptr;
    if (slot) {
      auto hit = slot->load(std::memory_order_relaxed);
      if (hit.key == key && hit.clock == clock) {
        LAB_COUNT(shared);
        entry = {key, clock, hit.cp};
        return hit.cp;
      }
    }
#ifdef LAB_COUNTS
    ++evals;
#endif
    const auto score = eval->evaluate(position);
    if (slot) slot->store({key, clock, score},std::memory_order_relaxed);""",
)
edit(
    adapter,
    "    auto [piece, threats] = impl.eval->accumulators.push();",
    """#ifdef LAB_COUNTS
    LAB_COUNT(pushes);
    impl.at_push[impl.moves.size()] = impl.evals;
#endif
    auto [piece, threats] = impl.eval->accumulators.push();""",
)
edit(
    adapter,
    "    impl.position.undo_move(move);",
    """#ifdef LAB_COUNTS
    if (impl.at_push[impl.moves.size()] == impl.evals) LAB_COUNT(unused);
#endif
    impl.position.undo_move(move);""",
)
edit(
    eval_cpp,
    "    bool smallNet           = use_smallnet(pos);",
    """    static const char* policy = std::getenv("LAB_THRESHOLD");
    static const int threshold = policy ? std::atoi(policy) : 962;
    bool smallNet = std::abs(simple_eval(pos)) > threshold;
    if (smallNet) { LAB_COUNT(small); } else { LAB_COUNT(big); }""",
)
edit(
    eval_cpp,
    "    if (smallNet && (std::abs(nnue) < 277))",
    """    if (smallNet && threshold >= 0 && (std::abs(nnue) < 277))""",
)
edit(
    eval_cpp,
    "        smallNet                   = false;",
    """        LAB_COUNT(retry);
        LAB_COUNT(big);
        smallNet                   = false;""",
)
search_only = sys.argv[1:] == ["search"]
if search_only:
    from .search import prepare

    work = work / "search"
    header = "include/chess/nnue_sf.hpp"
    sources.clear()
    prepare(edit, header, adapter, root)
for path, text in sources.items():
    dest = work / path
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(text)


def ninja(*args):
    return sp.check_output(["ninja", "-t", *args], cwd=build, text=True).splitlines()


deps = set()
for line in ninja("deps"):
    if line and not line.startswith(" "):
        obj = line.split(":")[0]
    if line.strip() == str(root / header):
        deps.add(obj)
assert len(deps) >= 6
cached = {}
for target, name in [
    ("src/skaks", "lab"),
    ("tests/chess_engine_tests", "lab-tests"),
    ("src/skaks", "counts"),
]:
    if search_only and name == "counts":
        continue
    lines = ninja("commands", target)
    link = shlex.split(lines[-1].split("&&")[1])
    link[link.index("-o") + 1] = str(work / name)
    for line in lines:
        if " -c " not in line or " -MD " not in line:
            continue
        cmd = shlex.split(line)
        obj = cmd[cmd.index("-o") + 1]
        path = Path(cmd[-1])
        if not path.is_relative_to(root):
            continue
        rel = str(path.relative_to(root))
        if obj not in deps and rel not in sources:
            continue
        counted = name == "counts" and rel in (adapter, eval_cpp)
        key = (obj, counted)
        if key not in cached:
            dest = work / (path.name + (".counts" if counted else "") + ".o")
            args = cmd[: cmd.index("-MD")]
            args[1:1] = [
                "-I" + str(work / "include"),
                "-include",
                str(Path(__file__).with_name("lab.hpp").resolve()),
            ]
            if counted:
                args.append("-DLAB_COUNTS")
            src = work / rel if rel in sources else path
            sp.run(
                args + ["-I", path.parent, "-o", dest, "-c", src], cwd=build, check=True
            )
            cached[key] = str(dest)
        if obj in link:
            link[link.index(obj)] = cached[key]
        else:
            link.insert(link.index("src/libchess_engine_core.a"), cached[key])
    assert deps.issubset({k[0] for k in cached}) or name == "lab"
    sp.run(link, cwd=build, check=True)
    print("linked", name, flush=True)
