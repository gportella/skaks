#include "chess/moves.hpp"

#include "chess/attack_masks.hpp"
#include "chess/board.hpp"
#include "chess/board_arithmetic.hpp"
#include "chess/casteling.hpp"
#include "chess/exchange.hpp"
#include "chess/history.hpp"
#include "chess/move_ordering.hpp"
#include "chess/piece_values.hpp"
#include "chess/ray_tables.hpp"
#include "chess/pst_tables.hpp"
#include "chess/scoring_rules.hpp"
#include "chess/types.hpp"
#include "chess/types_io.hpp"
#include "chess/zobrist.hpp"

#include <algorithm>
#include <array>
#include <iostream>

namespace chess {

inline int killer_priority(uint32_t code, const KillerTable* killers, int ply) {
  if (killers == nullptr || ply < 0 || ply >= MAX_PLY) {
    return 0;
  }

  const uint32_t primary = killers->primary[static_cast<std::size_t>(ply)];
  if (code == primary) {
    return 40'000;
  }
  const uint32_t secondary = killers->secondary[static_cast<std::size_t>(ply)];
  if (code == secondary) {
    return 20'000;
  }
  return 0;
}

inline int mvv_lva_score(OccupancyType captured, OccupancyType piece) {
  static const int scores[13] = {0,   100, 320, 330, 500, 900,  20000,
                                 100, 320, 330, 500, 900, 20000};
  return scores[static_cast<size_t>(captured)] * 10 -
         scores[static_cast<size_t>(piece)];
}

namespace {

int quiet_score(uint32_t m, const KillerTable* killers,
                const std::array<std::array<int, 64>, 64>* history_heuristic,
                int ply, uint32_t counter_move_code,
                const ContinuationHistoryTable* continuation_heuristic,
                const Move* parent_move) {
  int key = 100'000;
  key += killer_priority(m, killers, ply);
  if (history_heuristic != nullptr) {
    const auto from = static_cast<std::size_t>(move_from(m));
    const auto to = static_cast<std::size_t>(move_to(m));
    key += (*history_heuristic)[from][to];
  }
  if (continuation_heuristic != nullptr && parent_move != nullptr &&
      parent_move->moving_pc != OccupancyType::empty) {
    key += continuation_heuristic->score(*parent_move, decode_move(m));
  }
  if (counter_move_code != 0 && m == counter_move_code) {
    key += 30'000;
  }
  return key;
}

} // namespace

void RankedMoves::append_quiets(
    const MoveList& moves, uint16_t count, uint16_t prefix,
    const KillerTable* killers,
    const std::array<std::array<int, 64>, 64>* history, int ply,
    uint32_t counter, const ContinuationHistoryTable* continuation,
    const Move* parent) {
  ordered_count_ = prefix;
  for (uint16_t i = move_count_; i < count; ++i) {
    const auto score = quiet_score(moves[i], killers, history, ply, counter,
                                   continuation, parent);
    keys_[i] = {moves[i], score, i, kNotScored};
  }
  move_count_ = count;
}

// Order: ttMove first, then captures by MVV-LVA + SEE, then quiets (killer
// quiets boosted)
RankedMoves::RankedMoves(
    const Board& board, const std::array<uint32_t, kMaxMovementCount>& moves,
    uint16_t move_count, uint32_t tt_code, const KillerTable* killers,
    const std::array<std::array<int, 64>, 64>* history_heuristic, int ply,
    uint32_t counter_move_code,
    const ContinuationHistoryTable* continuation_heuristic,
    const Move* parent_move)
    : board_(board), move_count_(move_count) {
  for (uint16_t i = 0; i < move_count_; ++i) {
    uint32_t m = moves[i];
    int key = 0;

    if (tt_code != 0 && m == tt_code) {
      key = std::numeric_limits<int>::max(); // reserve first for the TT move
    } else {
      const uint16_t cap_raw = move_captured(m);
      const bool is_capture =
          cap_raw != static_cast<uint8_t>(OccupancyType::empty);
      if (is_capture) {
        auto cap = static_cast<OccupancyType>(cap_raw);
        auto pc = static_cast<OccupancyType>(move_piece(m));
        const int capture_score = mvv_lva_score(cap, pc);
        // A recapture can only lower this gain. Resolve the optimistic
        // score when it competes for the next slot.
        const auto promo = static_cast<OccupancyType>(move_promo(m));
        const int gain = piece_material_magnitude(cap) +
                         (promo == OccupancyType::empty
                              ? 0
                              : piece_material_magnitude(promo) -
                                    piece_material_magnitude(pc));
        key = 1'000'000 + capture_score + gain * 100;
      } else {
        key = quiet_score(m, killers, history_heuristic, ply, counter_move_code,
                          continuation_heuristic, parent_move);
      }
    }

    keys_[i] = {m, key, i, kNotScored};
  }
}

int RankedMoves::capture_see(const Board& board, uint16_t index) const {
  assert(index < ordered_count_);
  const auto& key = keys_[index];
  if (key.see != kNotScored) {
    return key.see;
  }
  // A TT move or the sole remaining move needs no SEE for ordering.
  return static_exchange_eval(board, decode_move(key.code));
}

bool RankedMoves::resolve_capture(MoveKey& key) {
  if (key.see != kNotScored || !move_captured(key.code) ||
      key.score == std::numeric_limits<int>::max()) {
    return false;
  }
  const auto move = decode_move(key.code);
  const int see = static_exchange_eval(board_, move);
  key.see = static_cast<int16_t>(see);
  const int mvv = mvv_lva_score(move.captured_pc, move.moving_pc);
  const int bound = key.score;
  // Keep even exchanges ahead of ordinary quiet moves.
  key.score = see < 0 ? 80'000 + std::min(mvv, 15'000)
                      : 1'000'000 + mvv + see * 100;
  assert(key.score <= bound);
  return key.score < bound;
}

void RankedMoves::order_through(uint16_t index) {
  // Most cutoffs occur in the first few moves. Beyond that point a single
  // sort costs less than repeatedly scanning all remaining quiet moves.
  if (index >= 3) {
    sort_remaining();
    return;
  }
  while (ordered_count_ <= index) {
    auto begin = keys_.begin() + ordered_count_;
    auto end = keys_.begin() + move_count_;
    auto best = std::min_element(begin, end);
    while (end - begin > 1 && resolve_capture(*best)) {
      best = std::min_element(begin, end);
    }
    std::iter_swap(begin, best);
    ++ordered_count_;
  }
}

void RankedMoves::sort_remaining() {
  for (uint16_t i = ordered_count_; i < move_count_; ++i) {
    resolve_capture(keys_[i]);
  }
  std::sort(keys_.begin() + ordered_count_, keys_.begin() + move_count_);
  ordered_count_ = move_count_;
}

void RankedMoves::copy_sorted_to(
    std::array<uint32_t, kMaxMovementCount>& moves) {
  sort_remaining();
  for (uint16_t i = 0; i < move_count_; ++i) {
    moves[i] = keys_[i].code;
  }
}

void sort_moves(const Board& board,
                std::array<uint32_t, kMaxMovementCount>& moves,
                uint16_t move_count, uint32_t tt_code,
                const KillerTable* killers,
                const std::array<std::array<int, 64>, 64>* history_heuristic,
                int ply, uint32_t counter_move_code,
                const ContinuationHistoryTable* continuation_heuristic,
                const Move* parent_move) {
  RankedMoves ranked(board, moves, move_count, tt_code, killers,
                     history_heuristic, ply, counter_move_code,
                     continuation_heuristic, parent_move);
  ranked.copy_sorted_to(moves);
}

std::array<uint32_t, kMaxMovementCount>
generate_all_moves(const Board& board, SideToMove stm, uint16_t& move_count,
                   MoveGenType::Type type) {
  std::array<uint32_t, kMaxMovementCount> moves{};
  move_count = 0;
  emit_all_moves(board, stm, moves, move_count, type);
  return moves;
}

namespace {

// Squares strictly between aligned endpoints, or zero for a leaper check.
constexpr Bitboard between(int from, int to) {
  const auto& r = ROOK_RAYS[to_index(from)];
  const auto& other = ROOK_RAYS[to_index(to)];
  const auto& b = BISHOP_RAYS[to_index(from)];
  const auto& opposite = BISHOP_RAYS[to_index(to)];
  return (r.north & other.south) | (r.south & other.north) |
         (r.east & other.west) | (r.west & other.east) |
         (b.northeast & opposite.southwest) |
         (b.northwest & opposite.southeast) |
         (b.southeast & opposite.northwest) |
         (b.southwest & opposite.northeast);
}

} // namespace

uint16_t generate_legal_moves(const Board& board, SideToMove stm, MoveList& moves,
                              MoveGenType::Type type) {
  const int king = board.king_positions[to_index(stm)];
  if (king < 0 || king >= 64) {
    return 0;
  }
  const Bitboard friendly = board.occupancy[to_index(stm)];
  const Bitboard enemy = board.occupancy[to_index(flip_side(stm))];
  const Bitboard occupied = friendly | enemy;
  const Bitboard checkers = get_all_attackers(board, king, occupied) & enemy;
  Bitboard targets = ~Bitboard{0};
  if (checkers) {
    targets = std::has_single_bit(checkers)
                  ? checkers | between(king, lsb_index(checkers))
                  : 0;
  }

  // Only a slider with exactly one friendly blocker can pin a piece.
  const bool white = stm == SideToMove::White;
  const auto enemy_bb = [&](Piece black, Piece light) {
    return board.pieces_bb[static_cast<std::size_t>(white ? black : light)];
  };
  const auto& rays = ROOK_RAYS[to_index(king)];
  const Bitboard straight = rays.north | rays.south | rays.east | rays.west;
  const Bitboard all = queen_rays(to_index(king));
  Bitboard sliders = (straight & enemy_bb(Piece::bR, Piece::wR)) |
                     ((all ^ straight) & enemy_bb(Piece::bB, Piece::wB)) |
                     (all & enemy_bb(Piece::bQ, Piece::wQ));
  Bitboard pinned = 0;
  std::array<Bitboard, 64> pin_line;
  while (sliders) {
    const int slider = poplsb(sliders);
    const Bitboard line = between(king, slider);
    const Bitboard blockers = occupied & line;
    if ((blockers & friendly) && std::has_single_bit(blockers)) {
      pinned |= blockers;
      pin_line[to_index(lsb_index(blockers))] = line | bit_mask(slider);
    }
  }

  uint16_t count = 0;
  emit_all_moves(board, stm, moves, count, type);
  uint16_t legal = 0;
  for (uint16_t i = 0; i < count; ++i) {
    const auto code = moves[i];
    const int from = move_from(code);
    const int to = move_to(code);
    if (from == king) {
      // Castling transit squares are already checked by the emitter.
      if (get_all_attackers(board, to, occupied ^ bit_mask(king)) & enemy) {
        continue;
      }
    } else if (flag_is_ep(move_flags(code))) {
      // Both pawns disappear from their rank. The captured pawn can itself
      // be the checker, so evaluate the resulting occupancy directly.
      const auto captured = bit_mask(to + (white ? -8 : 8));
      const auto after = (occupied & ~bit_mask(from) & ~captured) | bit_mask(to);
      if (get_all_attackers(board, king, after) & enemy & ~captured) {
        continue;
      }
    } else if (!(targets & bit_mask(to)) ||
               ((pinned & bit_mask(from)) &&
                !(pin_line[to_index(from)] & bit_mask(to)))) {
      continue;
    }
    moves[legal++] = code;
  }
  return legal;
}

uint16_t generate_noisy_moves_outside_check(const Board& board, SideToMove stm,
                                            MoveList& moves) {
  uint16_t move_count = 0;
  emit_all_moves(board, stm, moves, move_count, MoveGenType::CapturesOnly);
  // CapturesOnly includes promotions. Outside check, only an origin
  // on a king ray, a king move or EP can expose our king.
  const int king = board.king_positions[to_index(stm)];
  if (king < 0 || king >= 64) {
    return 0;
  }
  const auto rays = queen_rays(to_index(king)) | bit_mask(king);
  const auto enemy = board.occupancy[to_index(flip_side(stm))];
  const auto occupied = board.occupancy[to_index(PieceColor::Both)];
  uint16_t legal = 0;
  for (uint16_t i = 0; i < move_count; ++i) {
    const auto code = moves[i];
    const int from = move_from(code);
    if ((rays & bit_mask(from)) || move_is_ep(code)) {
      const int to = move_to(code);
      const auto captured = move_is_ep(code)
                                ? bit_mask(to + (stm == SideToMove::White ? -8 : 8))
                                : bit_mask(to);
      const auto after = (occupied & ~bit_mask(from) & ~captured) | bit_mask(to);
      if (get_all_attackers(board, from == king ? to : king, after) &
          enemy & ~captured) {
        continue;
      }
    }
    moves[legal++] = code;
  }
  return legal;
}

MoveList generate_legal_moves(const Board& board, SideToMove stm,
                              uint16_t& move_count, MoveGenType::Type type) {
  MoveList moves{};
  move_count = generate_legal_moves(board, stm, moves, type);
  return moves;
}

bool is_quiet_position(Board& board, SideToMove stm) {
  if (is_check(board, stm)) {
    return false; // in check is never quiet
  }

  MoveList moves;
  const auto move_count = generate_legal_moves(board, stm, moves);
  for (uint16_t i = 0; i < move_count; ++i) {
    const Move m = decode_move(moves[i]);
    const bool tactical = (m.captured_pc != OccupancyType::empty) ||
                          (m.promo_pc != OccupancyType::empty) ||
                          flag_is_ep(m.flags) || flag_is_castle(m.flags) ||
                          flag_is_long_castle(m.flags);
    if (tactical) {
      return false;
    }

    // Check if the move gives check; if so, position has tactical tension.
    const Undo u = make_move(board, m);
    const bool gives_check = is_check(board, board.side_to_move);
    undo_move(board, u);
    if (gives_check) {
      return false;
    }
  }

  return true;
}

namespace {

// A move and its inverse toggle the same squares. Both callers set
// side_to_move to the mover before applying this delta.
void toggle_bitboards(Board& b, const Undo& u) {
  const auto side = to_index(b.side_to_move);
  const auto enemy = to_index(flip_side(b.side_to_move));
  const auto delta = bit_mask(u.from) | bit_mask(u.to);
  auto& moving = b.pieces_bb[static_cast<std::size_t>(u.moving_pc) - 1];
  if (u.promo_pc == OccupancyType::empty) {
    moving ^= delta;
  } else {
    moving ^= bit_mask(u.from);
    b.pieces_bb[static_cast<std::size_t>(u.promo_pc) - 1] ^= bit_mask(u.to);
  }
  b.occupancy[side] ^= delta;
  if (u.captured_pc != OccupancyType::empty) {
    const auto captured = bit_mask(u.captured_sq);
    b.pieces_bb[static_cast<std::size_t>(u.captured_pc) - 1] ^= captured;
    b.occupancy[enemy] ^= captured;
  }
  b.occupancy[to_index(PieceColor::Both)] = b.occupancy[0] | b.occupancy[1];
}

void move_castling_rook(Board& b, uint8_t flags, bool reverse) {
  const auto side = to_index(b.side_to_move);
  const auto& cfg = kCastlingSideConfigs[side];
  const bool short_side = flag_is_castle(flags);
  auto from = short_side ? cfg.rook_kingside_start : cfg.rook_queenside_start;
  auto to = short_side ? cfg.rook_kingside_target : cfg.rook_queenside_target;
  if (reverse) {
    std::swap(from, to);
  }
  const auto rook = b.side_to_move == SideToMove::White ? OccupancyType::wR
                                                        : OccupancyType::bR;
  const auto delta = bit_mask(from) | bit_mask(to);
  b.pieces_bb[static_cast<std::size_t>(rook) - 1] ^= delta;
  b.occupancy[side] ^= delta;
  b.occupancy[to_index(PieceColor::Both)] ^= delta;
  b.pieces[to_index(from)] = OccupancyType::empty;
  b.pieces[to_index(to)] = rook;
}

} // namespace

Undo make_move(Board& b, const Move& m) {
  const bool white = b.side_to_move == SideToMove::White;
  const auto mover_index = to_index(b.side_to_move);
  const auto enemy_index = to_index(flip_side(b.side_to_move));
  Undo undo;
  if (b.side_to_move == SideToMove::Black) {
    ++b.ply_count;
  }
  undo.position_key_before = b.position_key;
  undo.fifty_move_counter_before = b.fifty_move_counter;
  undo.en_passant_before = b.en_passant;
  undo.ep_square_before = b.ep_square;
  undo.captured_pc = m.captured_pc;
  undo.castling_rights_before = b.castling_rights;
  undo.moving_pc = m.moving_pc;
  undo.promo_pc = m.promo_pc;
  undo.was_en_passant = flag_is_ep(m.flags);
  undo.was_castling = flag_is_castle(m.flags) || flag_is_long_castle(m.flags);
  undo.from = m.from;
  undo.to = m.to;
  undo.flags = m.flags;
  undo.captured_sq =
      undo.was_en_passant ? (white ? (m.to - 8) : (m.to + 8)) : m.to;
  if (undo.was_en_passant) {
    undo.captured_pc = white ? OccupancyType::bP : OccupancyType::wP;
  }
  undo.king_positions_before = b.king_positions;
  undo.castled_before = b.has_castled;
  undo.king_captured_before = b.king_captured;

  undo.ep_hash_before = (b.en_passant >= 0 && ep_capture_available(b));

#if SKAKS_ENABLE_HCE
  // Incremental score updates
  undo.material_score_before = b.material_score;
  undo.pst_midgame_score_before = b.pst_midgame_score;
  undo.pst_endgame_score_before = b.pst_endgame_score;
  undo.phase_before = b.phase;

  const auto& mg_tables = midgame_pst();
  const auto& eg_tables = endgame_pst();

  auto update_score = [&](OccupancyType pc, int sq, bool add) {
    int sign = add ? 1 : -1;
    b.material_score += sign * piece_material_value(pc);

    const bool white_piece = is_white(pc);
    const int type_index = (static_cast<int>(pc) - 1) % 6;
    const int oriented_sq = white_piece ? sq : mirror_rank(sq);

    const int mg = mg_tables[static_cast<std::size_t>(type_index)]
                            [static_cast<std::size_t>(oriented_sq)];
    const int eg = eg_tables[static_cast<std::size_t>(type_index)]
                            [static_cast<std::size_t>(oriented_sq)];

    b.pst_midgame_score += sign * (white_piece ? mg : -mg);
    b.pst_endgame_score += sign * (white_piece ? eg : -eg);

    b.phase += sign * kPstPhaseWeights[static_cast<std::size_t>(type_index)];
  };

  // 1. Remove moving piece from 'from'
  update_score(m.moving_pc, m.from, false);

  // 2. Add moving piece to 'to' (or promoted piece)
  OccupancyType placed_pc =
      (m.promo_pc != OccupancyType::empty) ? m.promo_pc : m.moving_pc;
  update_score(placed_pc, m.to, true);

  // 3. Handle Capture
  if (undo.captured_pc != OccupancyType::empty) {
    update_score(undo.captured_pc, undo.captured_sq, false);
  }

  // 4. Handle Castling (Rook move)
  if (undo.was_castling) {
    const auto& cfg = kCastlingSideConfigs[mover_index];
    const bool short_side = flag_is_castle(m.flags);
    const auto rook_from = short_side ? cfg.rook_kingside_start
                                      : cfg.rook_queenside_start;
    const auto rook_to = short_side ? cfg.rook_kingside_target
                                    : cfg.rook_queenside_target;
    OccupancyType rook = white ? OccupancyType::wR : OccupancyType::bR;

    update_score(rook, static_cast<int>(to_index(rook_from)), false);
    update_score(rook, static_cast<int>(to_index(rook_to)), true);
  }
#endif

  assert(b.pieces[m.from] == m.moving_pc);
  assert(b.pieces[undo.captured_sq] == undo.captured_pc);
  toggle_bitboards(b, undo);
  b.pieces[m.from] = OccupancyType::empty;
  if (undo.was_en_passant) {
    b.pieces[undo.captured_sq] = OccupancyType::empty;
  }
  b.pieces[m.to] = m.promo_pc == OccupancyType::empty ? m.moving_pc : m.promo_pc;
  if (m.moving_pc == OccupancyType::wK || m.moving_pc == OccupancyType::bK) {
    b.king_positions[mover_index] = m.to;
  }
  if (undo.captured_pc == OccupancyType::wK ||
      undo.captured_pc == OccupancyType::bK) {
    b.king_positions[enemy_index] = -1;
    b.king_captured = piece_color(undo.captured_pc);
  }
  if (undo.was_castling) {
    move_castling_rook(b, m.flags, false);
    b.has_castled[mover_index] = true;
  }

  b.fifty_move_counter =
      (m.moving_pc == OccupancyType::wP || m.moving_pc == OccupancyType::bP ||
       m.captured_pc != OccupancyType::empty)
          ? 0
          : b.fifty_move_counter + 1;
  b.en_passant = -1;
  b.ep_square = 0;
  if (flag_is_double_push(m.flags)) {
    const int mid = (m.from + m.to) / 2;
    b.en_passant = mid;
    b.ep_square = bb_of(mid);
  }
  const int castle_mask_after = update_castling_rights(b, m);

  // Switch side to move
  b.side_to_move = flip_side(b.side_to_move);
  const bool ep_hash_after = (b.en_passant >= 0 && ep_capture_available(b));
  update_key_for_move(b, undo, castle_mask_after, undo.ep_hash_before,
                      ep_hash_after);

#ifndef NDEBUG
  {
    std::string reason;
    if (!validate_board(b, &reason)) {
      std::cerr << "validate_board failed after make_move: " << reason
                << " fen=" << board_to_fen(b) << "\n";
      std::abort();
    }
  }
#endif

  return undo;
}

bool allow_null_move_outside_check(const Board& b, int depth, int min_depth) {
  if (depth < min_depth || b.king_captured != PieceColor::None ||
      b.fifty_move_counter < 2) {
    return false;
  }
  const bool white = b.side_to_move == SideToMove::White;
  const auto pawns = b.pieces_bb[static_cast<std::size_t>(
      white ? Piece::wP : Piece::bP)];
  const auto king = b.pieces_bb[static_cast<std::size_t>(
      white ? Piece::wK : Piece::bK)];
  return pawns && (b.occupancy[to_index(b.side_to_move)] & ~(pawns | king));
}

bool allow_null_move(Board& b, int depth, int min_depth) {
  return allow_null_move_outside_check(b, depth, min_depth) &&
         !is_check(b, b.side_to_move);
}

UndoNull make_null_move(Board& b) {
  UndoNull undo;
  undo.position_key_before = b.position_key;
  undo.fifty_move_counter_before = b.fifty_move_counter;
  undo.en_passant_before = b.en_passant;

  if (b.side_to_move == SideToMove::Black) {
    ++b.ply_count;
  }

  const bool ep_hash_before = (b.en_passant >= 0 && ep_capture_available(b));
  const int ep_file_before = b.en_passant;
  const Zobrist& zobrist = zobrist_table();
  std::uint64_t key = undo.position_key_before;
  if (ep_hash_before && ep_file_before >= 0) {
    key ^= zobrist.enPassantFile[file_of(ep_file_before)];
  }

  b.en_passant = -1;
  b.ep_square = 0;
  b.fifty_move_counter += 1;

  // Switch side to move
  b.side_to_move = flip_side(b.side_to_move);
  key ^= zobrist.sideToMove;

  b.position_key = key;

  return undo;
}

void undo_null_move(Board& b, const UndoNull& u) {
  // Restore position key and board state
  b.position_key = u.position_key_before;
  b.fifty_move_counter = u.fifty_move_counter_before;
  b.en_passant = u.en_passant_before;
  b.ep_square = b.en_passant < 0 ? 0 : bit_mask(b.en_passant);

  // Switch side to move back
  b.side_to_move = flip_side(b.side_to_move);
  if (b.side_to_move == SideToMove::Black) {
    --b.ply_count;
  }
}

int update_castling_rights(Board& b, const Move& m) {
  int mask = to_mask(b.castling_rights);
  if (!mask) {
    return 0;
  }

  // 1) King moves: lose both rights for that side
  if (m.moving_pc == OccupancyType::wK) {
    mask &= ~to_mask(CastlingRights::WhiteKingside);
    mask &= ~to_mask(CastlingRights::WhiteQueenside);
  }
  if (m.moving_pc == OccupancyType::bK) {
    mask &= ~to_mask(CastlingRights::BlackKingside);
    mask &= ~to_mask(CastlingRights::BlackQueenside);
  }

  // 2) Rook moves from home squares: lose that side's relevant right
  if (m.moving_pc == OccupancyType::wR) {
    if (m.from == to_index(Square::H1))
      mask &= ~to_mask(CastlingRights::WhiteKingside);
    if (m.from == to_index(Square::A1))
      mask &= ~to_mask(CastlingRights::WhiteQueenside);
  }
  if (m.moving_pc == OccupancyType::bR) {
    if (m.from == to_index(Square::H8))
      mask &= ~to_mask(CastlingRights::BlackKingside);
    if (m.from == to_index(Square::A8))
      mask &= ~to_mask(CastlingRights::BlackQueenside);
  }

  // (EP cannot capture a rook, so no special-case needed)
  if (m.captured_pc == OccupancyType::wR) {
    if (m.to == to_index(Square::H1))
      mask &= ~to_mask(CastlingRights::WhiteKingside);
    if (m.to == to_index(Square::A1))
      mask &= ~to_mask(CastlingRights::WhiteQueenside);
  }
  if (m.captured_pc == OccupancyType::bR) {
    if (m.to == to_index(Square::H8))
      mask &= ~to_mask(CastlingRights::BlackKingside);
    if (m.to == to_index(Square::A8))
      mask &= ~to_mask(CastlingRights::BlackQueenside);
  }

  b.castling_rights = from_mask(mask);
  return mask;
}

void undo_move(Board& b, const Undo& u) {
  // Switch side to move back
  b.side_to_move = flip_side(b.side_to_move);
  if (b.side_to_move == SideToMove::Black) {
    --b.ply_count;
  }
  // Restore position key and board state
  b.position_key = u.position_key_before;
  b.fifty_move_counter = u.fifty_move_counter_before;
  b.en_passant = u.en_passant_before;
  b.ep_square = u.ep_square_before;
  b.castling_rights = u.castling_rights_before;
  b.has_castled = u.castled_before;

#if SKAKS_ENABLE_HCE
  // Restore incremental scores
  b.material_score = u.material_score_before;
  b.pst_midgame_score = u.pst_midgame_score_before;
  b.pst_endgame_score = u.pst_endgame_score_before;
  b.phase = u.phase_before;
#endif

  toggle_bitboards(b, u);
  b.king_positions = u.king_positions_before;
  b.king_captured = u.king_captured_before;
  b.pieces[u.from] = u.moving_pc;
  b.pieces[u.to] = OccupancyType::empty;
  if (u.captured_pc != OccupancyType::empty) {
    b.pieces[u.captured_sq] = u.captured_pc;
  }
  if (u.was_castling) {
    move_castling_rook(b, u.flags, true);
  }

#ifndef NDEBUG
  {
    std::string reason;
    if (!validate_board(b, &reason)) {
      std::cerr << "validate_board failed after undo_move: " << reason
                << " fen=" << board_to_fen(b) << "\n";
      std::abort();
    }
  }
#endif
}
} // namespace chess