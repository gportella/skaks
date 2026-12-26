#pragma once
#include <atomic>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <vector>

namespace nnue_lab {

struct Score {
  std::uint64_t key;
  int clock;
  int cp;
};

// Supplement the TT without truncating keys, bounds, moves or mate distances.
struct Scores {
  using Slot = std::atomic<Score>;
  static_assert(Slot::is_always_lock_free && sizeof(Slot) == 16);
  std::vector<Slot> slots;
  void resize(std::size_t n) {
    slots = std::vector<Slot>(n);
  }
  void clear() {
    for (auto& s : slots)
      s.store({0, -1, 0}, std::memory_order_relaxed);
  }
};

inline thread_local Scores* current = nullptr;
struct Scope {
  Scores* saved = current;
  explicit Scope(Scores* next) { current = next; }
  ~Scope() { current = saved; }
};

#ifdef LAB_COUNTS
struct Counters {
  unsigned long long probes{}, local{}, shared{}, pushes{}, unused{}, big{}, small{}, retry{};
  ~Counters() {
    if (probes)
      std::fprintf(stderr, "[eval-lab] %llu %llu %llu %llu %llu %llu %llu %llu\n",
                   probes, local, shared, pushes, unused, big, small, retry);
  }
};
inline thread_local Counters stats;
#define LAB_COUNT(field) (++nnue_lab::stats.field)
#else
#define LAB_COUNT(field) ((void)0)
#endif
} // namespace nnue_lab
