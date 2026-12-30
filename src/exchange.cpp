
#include "chess/exchange.hpp"

#include "chess/attack_masks.hpp"
#include "chess/piece_values.hpp"
#include "chess/ray_tables.hpp"

namespace chess {

int static_exchange_eval(const Board& board, const Move& move) {
  int gain[32];
  int d = 0;

  uint64_t occupancy = board.occupancy[to_index(PieceColor::Both)];
  auto captured = move.captured_pc;
  if (flag_is_ep(move.flags)) {
    const bool white = board.side_to_move == SideToMove::White;
    const int captured_square = white ? move.to - 8 : move.to + 8;
    occupancy &= ~(1ULL << captured_square);
    captured = white ? OccupancyType::bP : OccupancyType::wP;
  }
  uint64_t attackers = 0;
  const auto pieces = [&](Piece p) {
    return board.pieces_bb[static_cast<std::size_t>(p)];
  };
  const auto queens = pieces(Piece::wQ) | pieces(Piece::bQ);
  const auto diagonal = queens | pieces(Piece::wB) | pieces(Piece::bB);
  const auto straight = queens | pieces(Piece::wR) | pieces(Piece::bR);
  const auto target = 1ULL << move.to;
  const auto sq = static_cast<std::uint8_t>(move.to);

  const bool promotes = move.promo_pc != OccupancyType::empty;
  gain[d] = piece_material_magnitude(captured);
  if (promotes) {
    gain[d] += piece_material_magnitude(move.promo_pc) -
               piece_material_magnitude(move.moving_pc);
  }

  uint64_t from_bb = 1ULL << move.from;
  SideToMove stm = flip_side(board.side_to_move);

  // Iteratively find the next smallest attacker
  while (from_bb) {
    const auto piece =
        board.pieces[static_cast<std::size_t>(lsb_index(from_bb))];
    if (d > 0 && (piece == OccupancyType::wK || piece == OccupancyType::bK)) {
      // The exchange ends at a legal king recapture. Test attacks after the
      // king leaves its square so newly opened slider rays count as well.
      const auto attackers_side =
          piece == OccupancyType::wK ? SideToMove::Black : SideToMove::White;
      const auto remaining = occupancy & ~from_bb;
      if ((get_all_attackers(board, move.to, remaining) & remaining &
           board.occupancy[to_index(attackers_side)]) == 0) {
        ++d;
      }
      break;
    }

    const auto placed_piece = d == 0 && promotes ? move.promo_pc : piece;
    ++d;
    gain[d] = piece_material_magnitude(placed_piece) - gain[d - 1];

    // Follow the whole exchange for promotions so a recapture can account
    // for the value gained on promotion and then taken off the board.
    if (!promotes && std::max(-gain[d - 1], gain[d]) < 0)
      break;

    occupancy ^= from_bb;
    // The first lookup already includes sliders exposed by the mover.
    if (d == 1) {
      attackers = get_all_attackers(board, move.to, occupancy);
    } else if (piece != OccupancyType::wN && piece != OccupancyType::bN) {
      // Only the ray through the recapturing piece can have opened. Knights
      // never depart from a ray; a queen can depart from either family.
      const auto& r = ROOK_RAYS[sq];
      if (from_bb & (r.north | r.south | r.east | r.west)) {
        attackers |= rook_attacks_from(sq, occupancy) & straight;
      } else {
        attackers |= bishop_attacks_from(sq, occupancy) & diagonal;
      }
    }
    attackers &= occupancy;

    // Reject recaptures that expose the king. Keep the target occupied
    // (a pinned piece can still slide along its pin) and exclude its
    // original occupant from the surviving enemy sliders.
    auto candidates = attackers & board.occupancy[to_index(stm)];
    if (!candidates) {
      break;
    }
    const int king = board.king_positions[to_index(stm)];
    while ((from_bb = get_smallest_attacker_from_mask(board, candidates, stm))) {
      if (king < 0 || king >= 64 || from_bb == (1ULL << king)) {
        break;
      }
      const auto remaining = occupancy & ~from_bb & ~target;
      const auto enemy = board.occupancy[to_index(flip_side(stm))] & remaining;
      if (!(enemy & (straight | diagonal) & queen_rays(to_index(king)))) {
        break;
      }
      if (!(get_xray_attackers(board, king, remaining | target) & enemy)) {
        break;
      }
      candidates &= ~from_bb;
    }
    stm = flip_side(stm);
  }

  // Negamax the swap list back up
  while (--d > 0) {
    gain[d - 1] = -std::max(-gain[d - 1], gain[d]);
  }

  return gain[0];
}

} // namespace chess
