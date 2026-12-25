#pragma once
#include <fstream>
#include <cstdint>
#include <string>

// Offline, single-thread only. Each go command starts with a fresh TT and
// replays at most one override. No observation from its suffix is sampled.
struct DecisionProbe {
  std::uint64_t target = 0, index = 0;
  bool done = false;
  std::ofstream out;

  void start() {
    const char* path = std::getenv("SKAKS_DECISION_PATH");
    if (!path) return;
    std::ifstream(std::string(path) + ".target") >> target;
    out.open(std::string(path) + ".events");
  }

  template<typename... Fields>
  bool pick(const char* kind, Fields... fields) {
    if (!out.is_open() || done) return false;
    ++index;
    if (target && index != target) return false;
    out << index << ' ' << kind;
    ((out << ' ' << fields), ...);
    out << '\n';
    done = target != 0;
    return done;
  }

  void result(int score, std::uint64_t cost, bool aborted) {
    out << "result " << score << ' ' << cost << ' ' << aborted << '\n';
  }
};
