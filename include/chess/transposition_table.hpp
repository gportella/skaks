#pragma once

#include "chess/defaults.hpp"
#include "chess/moves.hpp"
#include "chess/score.hpp"

#include <array>
#include <atomic>
#include <cstddef>
#include <cstdint>
#include <vector>

namespace chess {

enum class TranspositionFlag { None, Exact, LowerBound, UpperBound };

// TT entries are White-relative. Negating a score reverses its bound.
inline constexpr TranspositionFlag orient_tt_flag(SideToMove stm,
                                                  TranspositionFlag flag) {
  if (stm == SideToMove::Black) {
    if (flag == TranspositionFlag::LowerBound) {
      return TranspositionFlag::UpperBound;
    }
    if (flag == TranspositionFlag::UpperBound) {
      return TranspositionFlag::LowerBound;
    }
  }
  return flag;
}

// Even when a score is unusable, its move can still seed move ordering.
enum class TTScorePolicy { Tighten, CutoffOnly, MoveOnly };

inline bool apply_tt_score(TTScorePolicy policy, TranspositionFlag flag,
                           int score, int& alpha, int& beta) {
  if (policy == TTScorePolicy::MoveOnly) {
    return false;
  }
  switch (flag) {
  case TranspositionFlag::Exact:
    return true;
  case TranspositionFlag::LowerBound:
    if (score >= beta) {
      return true;
    }
    if (policy == TTScorePolicy::Tighten && score > alpha) {
      alpha = score;
    }
    break;
  case TranspositionFlag::UpperBound:
    if (score <= alpha) {
      return true;
    }
    if (policy == TTScorePolicy::Tighten && score < beta) {
      beta = score;
    }
    break;
  case TranspositionFlag::None:
    break;
  }
  return false;
}

struct TranspositionEntry {
  std::uint64_t key = 0;
  Move best_move{};
  int depth = -1;
  int score = 0;
  TranspositionFlag flag = TranspositionFlag::None;
};

class TranspositionTable {
public:
  static constexpr std::size_t kClusterSize = 4;

  struct Slot {
    // XOR the full key with the payload so concurrent replacement
    // normally turns an inconsistent pair of reads into a cache miss.
    std::atomic<std::uint64_t> signature{0};
    std::atomic<std::uint64_t> payload{0};
  };

  struct alignas(64) Cluster {
    std::array<Slot, kClusterSize> slots{};
  };

  static_assert(sizeof(Cluster) == 64);

  void prefetch(std::uint64_t key) const {
#if defined(__GNUC__) || defined(__clang__)
    __builtin_prefetch(&clusters_[index(key)], 0, 1);
#else
    (void)key;
#endif
  }

  explicit TranspositionTable(std::size_t entry_count = 1 << 16);

  void resize(std::size_t entry_count);
  void resize_mb(std::size_t megabytes);
  void clear();
  bool probe(std::uint64_t key, TranspositionEntry& out) const;
  void store(std::uint64_t key, int depth, int score, TranspositionFlag flag,
             const Move& move, int ply);

  static int decode_score(int stored_score, int ply);
  static int encode_score(int score, int ply);

private:
  std::size_t index(std::uint64_t key) const {
    return static_cast<std::size_t>(key) & mask_;
  }

  std::vector<Cluster> clusters_;
  std::size_t mask_ = 0;
};

} // namespace chess
