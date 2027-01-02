#pragma once

#include "chess/attack_masks.hpp"
#include "chess/moves.hpp"
#include "chess/ray_tables.hpp"

#include <algorithm>
#include <optional>

namespace chess::search_detail {

// A file pin cannot prevent a forward push: the pawn stays on the ray.
struct MobilityMasks {
  Bitboard off_ray;
  Bitboard push_safe;
};
inline constexpr auto mobility_masks = [] {
  std::array<MobilityMasks, 64> masks{};
  for (std::size_t sq = 0; sq < masks.size(); ++sq) {
    const auto off = ~queen_rays(sq);
    masks[sq] = {off, off | ROOK_RAYS[sq].north | ROOK_RAYS[sq].south};
  }
  return masks;
}();

// Prove one legal move cheaply; absence of a witness is not stalemate.
inline bool has_move_outside_check(Board& board, SideToMove stm) {
  const bool white = stm == SideToMove::White;
  const auto king = board.king_positions[white ? 0 : 1];
  const auto pieces = [&](Piece w, Piece b) {
    return board.pieces_bb[static_cast<std::size_t>(white ? w : b)];
  };
  const auto& masks = mobility_masks[to_index(king)];
  const auto mobile = pieces(Piece::wP, Piece::bP) & masks.push_safe;
  const auto pushes = white ? mobile << 8 : mobile >> 8;
  const auto occupied = board.occupancy[static_cast<std::size_t>(PieceColor::Both)];
  if (pushes & ~occupied) {
    return true;
  }
  auto knights = pieces(Piece::wN, Piece::bN) & masks.off_ray;
  while (knights) {
    if (KNIGHT_ATTACKS[to_index(poplsb(knights))] & ~board.occupancy[to_index(stm)]) {
      return true;
    }
  }
  const auto targets = ~board.occupancy[to_index(stm)];
  const auto queens = pieces(Piece::wQ, Piece::bQ);
  auto rooks = (queens | pieces(Piece::wR, Piece::bR)) & masks.off_ray;
  while (rooks) {
    if (rook_attacks_from(static_cast<uint8_t>(poplsb(rooks)), occupied) & targets)
      return true;
  }
  auto bishops = (queens | pieces(Piece::wB, Piece::bB)) & masks.off_ray;
  while (bishops) {
    if (bishop_attacks_from(static_cast<uint8_t>(poplsb(bishops)), occupied) & targets)
      return true;
  }
  return has_legal_moves(board, stm);
}

// Mate distances use the same absolute ply as normalize_mate_score.
// The side to move can already be mated, but cannot win before its next move.
// Return a bound only when the entire window is out of reach.
inline constexpr std::optional<int> mate_distance_cutoff(int alpha, int beta,
                                                        int ply) {
  if (ply < 0 || ply >= MAX_PLY) {
    return std::nullopt;
  }
  const int worst = -MATE_VALUE + ply;
  const int best = MATE_VALUE - ply - 1;
  if (beta <= worst) {
    return worst;
  }
  if (alpha >= best) {
    return best;
  }
  return std::nullopt;
}

// A fail-low only proves an overestimate if its upper bound is below
// the evaluation. A fail-high must prove the opposite.
inline constexpr bool informative_correction(int score, int evaluation,
                                             int alpha, int beta) {
  if (score <= alpha) {
    return score < evaluation;
  }
  if (score >= beta) {
    return score > evaluation;
  }
  return true;
}

// Keep repetition keys independent of the clock. Near a claim, searches
// of the same position with different time left need distinct TT bounds.
inline std::uint64_t tt_key(const Board& board) {
  if (board.fifty_move_counter < 80) {
    return board.position_key;
  }
  return board.position_key ^
         (static_cast<std::uint64_t>(board.fifty_move_counter) *
          0x9e3779b97f4a7c15ULL);
}

inline bool drawn_position(Board& board, SideToMove stm) {
  // A mating move takes priority over a fifty-move claim.
  if (board.fifty_move_counter >= 100) {
    return !is_check(board, stm) || has_legal_moves(board, stm);
  }
  const auto pieces = [&](Piece piece) {
    return board.pieces_bb[static_cast<std::size_t>(piece)];
  };
  if (pieces(Piece::wP) | pieces(Piece::bP) | pieces(Piece::wR) |
      pieces(Piece::bR) | pieces(Piece::wQ) | pieces(Piece::bQ)) {
    return false;
  }
  const auto knights = pieces(Piece::wN) | pieces(Piece::bN);
  const auto bishops = pieces(Piece::wB) | pieces(Piece::bB);
  if (knights) {
    return !bishops && !(knights & (knights - 1));
  }
  // Bare kings or only bishops confined to a single square color.
  constexpr Bitboard color = 0x55aa55aa55aa55aaULL;
  return !(bishops & color) || !(bishops & ~color);
}

// The caller has already generated legal moves. A direct check lands on a
// king attack ray or knight square. Only a vacated ray can uncover a slider.
inline bool gives_check(Board& board, const Move& move) {
  const auto enemy = flip_side(board.side_to_move);
  const auto king = static_cast<std::uint8_t>(board.king_positions[to_index(enemy)]);
  const auto rays = queen_rays(king);
  const bool special = flag_is_ep(move.flags) || flag_is_castle(move.flags) ||
                       flag_is_long_castle(move.flags);
  if (!special && !(bb_of(move.from) & rays) &&
      !(bb_of(move.to) & (rays | KNIGHT_ATTACKS[king]))) {
    return false;
  }
  if (special) {
    // Castling and en passant change a third square.
    const auto undo = make_move(board, move);
    const bool check = is_check(board, enemy);
    undo_move(board, undo);
    return check;
  }

  const auto from = bb_of(move.from);
  const auto to = bb_of(move.to);
  const auto pc = move.promo_pc == OccupancyType::empty ? move.moving_pc
                                                       : move.promo_pc;
  const bool white = board.side_to_move == SideToMove::White;
  if ((pc == OccupancyType::wN || pc == OccupancyType::bN) &&
      (KNIGHT_ATTACKS[king] & to)) {
    return true;
  }
  if (pc == OccupancyType::wP || pc == OccupancyType::bP) {
    const auto ahead = white ? to << 8 : to >> 8;
    const auto attacks = ((ahead & NOT_FILE_A) >> 1) | ((ahead & NOT_FILE_H) << 1);
    if (attacks & bb_of(king)) {
      return true;
    }
  }

  // Test both the arriving slider and any line opened by its departure.
  const auto occupied = (board.occupancy[to_index(PieceColor::Both)] & ~from) | to;
  const auto pieces = [&](Piece w, Piece b) {
    return board.pieces_bb[static_cast<std::size_t>(white ? w : b)] & ~from;
  };
  auto queens = pieces(Piece::wQ, Piece::bQ);
  auto bishops = pieces(Piece::wB, Piece::bB);
  auto rooks = pieces(Piece::wR, Piece::bR);
  if (pc == OccupancyType::wQ || pc == OccupancyType::bQ) queens |= to;
  if (pc == OccupancyType::wB || pc == OccupancyType::bB) bishops |= to;
  if (pc == OccupancyType::wR || pc == OccupancyType::bR) rooks |= to;
  return ((bishops | queens) & bishop_attacks_from(king, occupied)) ||
         ((rooks | queens) & rook_attacks_from(king, occupied));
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
