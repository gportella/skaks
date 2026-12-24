#pragma once

#include "chess/attack_masks.hpp"
#include "chess/moves.hpp"

#include <algorithm>

namespace chess::search_detail {

// The caller has already generated legal moves. A direct check lands on a
// king attack ray or knight square. Only a vacated ray can uncover a slider.
inline bool gives_check(Board& board, const Move& move) {
  const auto enemy = flip_side(board.side_to_move);
  const auto king = static_cast<std::size_t>(board.king_positions[to_index(enemy)]);
  const auto rays = queen_rays(king);
  const bool special = flag_is_ep(move.flags) || flag_is_castle(move.flags) ||
                       flag_is_long_castle(move.flags);
  if (!special && !(bb_of(move.from) & rays) &&
      !(bb_of(move.to) & (rays | KNIGHT_ATTACKS[king]))) {
    return false;
  }
  const auto undo = make_move(board, move);
  const bool check = is_check(board, enemy);
  undo_move(board, undo);
  return check;
}

// Called only for legal captures that would otherwise fail the SEE threshold.
inline bool forcing_capture(Board& board, const Move& move) {
  return move.promo_pc != OccupancyType::empty || gives_check(board, move);
}

// Reduce only late challengers, with a second ply reserved for stable roots.
inline constexpr int root_reduction(int depth, int number, int stability) {
  if (depth < 5 || number <= (stability > 0 ? 4 : 8)) {
    return 0;
  }
  return depth >= 8 && number > 12 && stability >= 2 ? 2 : 1;
}

using RootEffort = std::array<std::uint64_t, 64 * 64>;

// Sort within quiet slots. TT moves, captures and promotions keep their rank.
inline void order_root_quiets(
    std::array<uint32_t, kMaxMovementCount>& moves, uint16_t count,
    uint32_t tt_code, const RootEffort& effort) {
  std::array<uint32_t, kMaxMovementCount> quiet;
  auto eligible = [tt_code](uint32_t m) {
    return m != tt_code && !move_captured(m) && !move_promo(m);
  };
  auto end = std::copy_if(moves.begin(), moves.begin() + count, quiet.begin(),
                          eligible);
  auto cost = [&](uint32_t m) {
    return effort[move_from(m) * 64u + move_to(m)];
  };
  std::stable_sort(quiet.begin(), end, [&](uint32_t a, uint32_t b) {
    return cost(a) > cost(b);
  });
  auto next = quiet.begin();
  for (uint16_t i = 0; i < count; ++i) {
    if (eligible(moves[i])) {
      moves[i] = *next++;
    }
  }
}

// Keep the TT move first and prefer forcing moves within the remaining
// list. Preserve the existing order within each group.
inline void prioritize_checks(
    Board& board, std::array<uint32_t, kMaxMovementCount>& moves,
    uint16_t count, uint32_t tt_code) {
  std::stable_partition(moves.begin(), moves.begin() + count, [&](uint32_t m) {
    return m == tt_code || move_promo(m) || gives_check(board, decode_move(m));
  });
}

// Experimental slopes, in engine score units per additional ply.
// Preserve the tuned shallow rules and cap the deep SEE allowance.
inline constexpr int reverse_margin(int base, int depth, bool scale) {
  return base + (scale && depth > 3 ? 40 * (depth - 3) : 0);
}

inline constexpr int capture_floor(int depth, bool scale) {
  return scale && depth > 4 ? -25 * (depth >= 8 ? 4 : depth - 4) : 0;
}

inline constexpr bool should_retry_pvs(int score, int scout_beta) {
  return score >= scout_beta;
}

inline constexpr int singular_threshold(int tt_score, int depth,
                                        int margin_per_depth) {
  return tt_score - depth * margin_per_depth;
}

} // namespace chess::search_detail
