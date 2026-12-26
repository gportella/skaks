"""Count NNUE board updates that never feed a query before undo."""

from experiments.depth import build_trials as trials
from .measure import work, positions, request
import os
import json
import subprocess as sp

trials.work = work.resolve()
trials.variant(
    "usage",
    "sf_nnue/stockfish18/skaks_adapter.cpp",
    [
        (
            "  const Board* board = nullptr;",
            """  const Board* board = nullptr;
  struct Usage {
    uint64_t checks = 0, requests = 0, forwards = 0;
  };
  Usage calls{};
  uint64_t pushes = 0, no_forward = 0, no_request = 0, unused = 0;
  std::vector<Usage> snapshots;
  ~Impl() {
    if (pushes)
      std::cerr << "[usage] " << pushes << " " << no_forward << " " << no_request
                << " " << unused << " " << calls.requests << " " << calls.forwards
                << std::endl;
  }""",
        ),
        ("  int cached_score() {", "  int cached_score() {\n    ++calls.requests;"),
        (
            "    const auto score = eval->evaluate(position);",
            "    ++calls.forwards;\n    const auto score = eval->evaluate(position);",
        ),
        (
            "    return impl.position.checkers() != 0;",
            "    ++impl_->calls.checks;\n    return impl.position.checkers() != 0;",
        ),
        ("  impl.moves.clear();", "  impl.moves.clear();\n  impl.snapshots.clear();"),
        (
            "  impl.moves.push_back(translated);",
            "  impl.snapshots.push_back(impl.calls);\n  impl.moves.push_back(translated);",
        ),
        (
            "  impl.moves.push_back(sf::Move::null());",
            "  impl.snapshots.push_back(impl.calls);\n  impl.moves.push_back(sf::Move::null());",
        ),
        (
            "  const auto move = impl.moves.back();",
            """  const auto move = impl.moves.back();
  const auto before = impl.snapshots.back();
  impl.snapshots.pop_back();
  if (move != sf::Move::null()) {
    ++impl.pushes;
    impl.no_forward += before.forwards == impl.calls.forwards;
    impl.no_request += before.requests == impl.calls.requests;
    impl.unused += before.checks == impl.calls.checks && before.requests == impl.calls.requests;
  }""",
        ),
    ],
)
refs = json.loads((work / "shape.json").read_text())
assert len(refs) == len(positions)
with sp.Popen(
    [work / "usage", "--uci", "--no-polyglot"],
    stdin=sp.PIPE,
    stdout=sp.PIPE,
    stderr=sp.STDOUT,
    text=True,
    env=dict(os.environ, SKAKS_UCI_LOG=os.devnull),
) as p:
    request(p, "uci", "uciok")
    request(
        p,
        "setoption name Threads value 1\nsetoption name Hash value 128\nsetoption name Fast Root Search value true\nisready",
        "readyok",
    )
    for fen, r in zip(positions, refs):
        request(p, "ucinewgame\nposition fen " + fen + "\nisready", "readyok")
        lines = request(p, "go depth 12", "bestmove")
        assert lines[-1].split()[1] == r["base"]["move"]
        assert any("nodes " + str(r["base"]["nodes"]) + " " in line for line in lines)
    print("quit", file=p.stdin, flush=True)
    for line in p.stdout:
        if line.startswith("[usage]"):
            print(line.strip())
