#include "chess/transposition_table.hpp"

#include "chess/score.hpp"

#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <limits>

namespace chess {

namespace {

// Layout from low to high: move (29), bound (2), biased score (21),
// depth + 1 (12). Zero depth field denotes an unused slot.
constexpr uint64_t kMoveMask = (1ULL << 29) - 1;
constexpr int kScoreBias = 1 << 20;
constexpr uint64_t kScoreMask = (1ULL << 21) - 1;
static_assert(MATE_VALUE < kScoreBias && MAX_PLY < 4095);
static_assert(kFlagQuiet < 32);

int slot_depth(uint64_t payload) {
  return static_cast<int>(payload >> 52) - 1;
}

uint64_t pack_entry(const Move& move, int depth, int encoded_score,
                    TranspositionFlag flag) {
  const auto code = encode_move(move.from, move.to, move.moving_pc,
                                move.captured_pc, move.promo_pc, move.flags);
  assert(code <= kMoveMask && depth >= 0 && depth < 4095);
  assert(encoded_score >= -kScoreBias && encoded_score < kScoreBias);
  return code | (static_cast<uint64_t>(flag) << 29) |
         (static_cast<uint64_t>(encoded_score + kScoreBias) << 31) |
         (static_cast<uint64_t>(depth + 1) << 52);
}

std::size_t next_pow2(std::size_t value) {
  if (value == 0) {
    return 1;
  }
  std::size_t pow_two = 1;
  while (pow_two < value) {
    pow_two <<= 1U;
  }
  return pow_two;
}

std::size_t clusters_for_entries(std::size_t entry_count) {
  if (entry_count == 0) {
    entry_count = 1;
  }
  const std::size_t clusters =
      (entry_count + TranspositionTable::kClusterSize - 1) /
      TranspositionTable::kClusterSize;
  return next_pow2(clusters);
}

std::size_t entries_for_megabytes(std::size_t megabytes) {
  if (megabytes == 0) {
    return 1;
  }
  const std::size_t bytes = megabytes * 1024ULL * 1024ULL;
  const std::size_t entry_size = sizeof(TranspositionTable::Slot);
  return std::max<std::size_t>(1, bytes / entry_size);
}

} // namespace

TranspositionTable::TranspositionTable(std::size_t entry_count) {
  resize(entry_count);
}

void TranspositionTable::resize(std::size_t entry_count) {
  const std::size_t cluster_count = clusters_for_entries(entry_count);
  clusters_ = std::vector<Cluster>(cluster_count);
  mask_ = cluster_count - 1U;
  clear();
}

void TranspositionTable::resize_mb(std::size_t megabytes) {
  resize(entries_for_megabytes(megabytes));
}

void TranspositionTable::clear() {
  for (auto& cluster : clusters_) {
    for (auto& slot : cluster.slots) {
      slot.signature.store(0, std::memory_order_relaxed);
      slot.payload.store(0, std::memory_order_relaxed);
    }
  }
}

bool TranspositionTable::probe(std::uint64_t key,
                               TranspositionEntry& out) const {
  const auto& cluster = clusters_[index(key)];
  for (const auto& slot : cluster.slots) {
    const auto signature = slot.signature.load(std::memory_order_acquire);
    const auto data = slot.payload.load(std::memory_order_relaxed);
    if ((signature ^ data) == key && data != 0) {
      out.key = key;
      out.best_move = decode_move(static_cast<uint32_t>(data & kMoveMask));
      out.depth = slot_depth(data);
      out.score = static_cast<int>((data >> 31) & kScoreMask) - kScoreBias;
      out.flag = static_cast<TranspositionFlag>((data >> 29) & 3);
      return true;
    }
  }
  return false;
}

void TranspositionTable::store(std::uint64_t key, int depth, int score,
                               TranspositionFlag flag, const Move& move,
                               int ply) {
  auto& cluster = clusters_[index(key)];
  Slot* replacement = nullptr;
  int lowest_depth = std::numeric_limits<int>::max();

  for (auto& slot : cluster.slots) {
    const auto signature = slot.signature.load(std::memory_order_acquire);
    const auto data = slot.payload.load(std::memory_order_relaxed);
    const int old_depth = slot_depth(data);
    if (data && (signature ^ data) == key) {
      replacement = &slot;
      lowest_depth = old_depth;
      break;
    }
    if (old_depth < lowest_depth) {
      lowest_depth = old_depth;
      replacement = &slot;
    }
  }

  if (!replacement || lowest_depth > depth) {
    return;
  }
  const int normalized = normalize_mate_score(score, ply);
  const auto data = pack_entry(move, depth, encode_score(normalized, ply), flag);
  replacement->payload.store(data, std::memory_order_relaxed);
  replacement->signature.store(key ^ data, std::memory_order_release);
}

int TranspositionTable::decode_score(int stored_score, int ply) {
  return decode_mate_score(stored_score, ply);
}

int TranspositionTable::encode_score(int score, int ply) {
  return encode_mate_score(score, ply);
}

} // namespace chess
