#pragma once

#include "chess/board.hpp"
#include "chess/defaults.hpp"
#include "chess/history.hpp"
#include "chess/types.hpp"

#include <array>
#include <cassert>
#include <cstdint>
#include <limits>

namespace chess {

class ContinuationHistoryTable;

constexpr uint8_t kFlagEnPassant = 1u << 0;
constexpr uint8_t kFlagDoublePush = 1u << 1;
constexpr uint8_t kFlagCastle = 1u << 2;
constexpr uint8_t kFlagCastleLong = 1u << 3;
constexpr uint8_t kFlagQuiet = 1u << 4;

inline constexpr uint32_t encode_move(int from, int to,
                                      OccupancyType moving_piece,
                                      OccupancyType captured_piece,
                                      OccupancyType promo_piece, uint8_t flags) {
  return (uint32_t(from) & 0x3F) | ((uint32_t(to) & 0x3F) << 6) |
         ((uint32_t(moving_piece) & 0x0F) << 12) |
         ((uint32_t(captured_piece) & 0x0F) << 16) |
         ((uint32_t(promo_piece) & 0x0F) << 20) | (uint32_t(flags) << 24);
}

inline constexpr uint16_t move_from(uint32_t m) {
  return m & 0x3F;
}
inline constexpr uint16_t move_to(uint32_t m) {
  return (m >> 6) & 0x3F;
}
inline constexpr uint16_t move_piece(uint32_t m) {
  return (m >> 12) & 0x0F;
}
inline constexpr uint16_t move_captured(uint32_t m) {
  return (m >> 16) & 0x0F;
}
inline constexpr uint16_t move_promo(uint32_t m) {
  return (m >> 20) & 0x0F;
}
inline constexpr uint8_t move_flags(uint32_t m) {
  return static_cast<uint8_t>(m >> 24);
}

inline constexpr bool flag_is_ep(uint8_t flags) {
  return (flags & kFlagEnPassant) != 0;
}
inline constexpr bool flag_is_double_push(uint8_t flags) {
  return (flags & kFlagDoublePush) != 0;
}
inline constexpr bool flag_is_castle(uint8_t flags) {
  return (flags & kFlagCastle) != 0;
}
inline constexpr bool flag_is_long_castle(uint8_t flags) {
  return (flags & kFlagCastleLong) != 0;
}
inline constexpr bool flag_is_quiet(uint8_t flags) {
  return (flags & kFlagQuiet) != 0;
}

inline constexpr bool move_is_ep(uint32_t m) {
  return flag_is_ep(move_flags(m));
}
inline constexpr bool move_is_double_push(uint32_t m) {
  return flag_is_double_push(move_flags(m));
}
inline constexpr bool move_is_castle(uint32_t m) {
  return flag_is_castle(move_flags(m));
}
inline constexpr bool move_is_long_castle(uint32_t m) {
  return flag_is_long_castle(move_flags(m));
}
inline constexpr bool move_is_quiet(uint32_t m) {
  return flag_is_quiet(move_flags(m));
}

struct Move {
  uint16_t from, to;
  OccupancyType moving_pc;
  OccupancyType captured_pc; // OccupancyType::empty if none
  OccupancyType promo_pc;    // OccupancyType::empty if none
  uint8_t flags;
};

inline constexpr bool move_is_irreversible(const Move& move) {
  const bool is_capture = move.captured_pc != OccupancyType::empty;
  const bool is_pawn_move =
      move.moving_pc == OccupancyType::wP || move.moving_pc == OccupancyType::bP;
  const bool is_promotion = move.promo_pc != OccupancyType::empty;
  const bool is_en_passant = flag_is_ep(move.flags);
  const bool is_castle =
      flag_is_castle(move.flags) || flag_is_long_castle(move.flags);
  return is_capture || is_pawn_move || is_promotion || is_en_passant ||
         is_castle;
}

struct KillerTable {
  std::array<uint32_t, MAX_PLY> primary;
  std::array<uint32_t, MAX_PLY> secondary;
};

struct Undo {
  std::uint64_t position_key_before;
  Bitboard ep_square_before;
  std::array<int, 2> king_positions_before;
  int fifty_move_counter_before;
  int en_passant_before;
  uint16_t from;
  uint16_t to;
  uint16_t captured_sq;
  CastlingRights castling_rights_before;
  std::array<bool, 2> castled_before;
  PieceColor king_captured_before;
  OccupancyType captured_pc;
  OccupancyType moving_pc;
  OccupancyType promo_pc;
  uint8_t flags;
  bool was_en_passant;
  bool was_castling;
  bool ep_hash_before;

  // Incremental scores restoration
  int material_score_before;
  int pst_midgame_score_before;
  int pst_endgame_score_before;
  int phase_before;
};

struct UndoNull {
  uint64_t position_key_before;
  int en_passant_before;
  int fifty_move_counter_before;
};

struct UndoSEE {
  uint16_t from;
  uint16_t to;
  uint16_t captured_sq;
  Bitboard moving_bb_before{0};
  Bitboard captured_bb_before{0};
  Bitboard promo_bb_before{0};
  Bitboard occupancy_before[3]{};
  std::array<int, 2> king_positions_before;
  PieceColor king_captured_before{PieceColor::None};
  OccupancyType captured_pc{OccupancyType::empty};
  OccupancyType moving_pc{OccupancyType::empty};
  OccupancyType promo_pc{OccupancyType::empty};
};

struct ThreadState {
  Board board; // mutated in-place
  MoveHistory move_history;
  int repetition_start = 0; // index after last irreversible move
};

inline constexpr Move decode_move(uint32_t encoded_move) {
  Move m;
  m.from = move_from(encoded_move);
  m.to = move_to(encoded_move);
  m.moving_pc = static_cast<OccupancyType>(move_piece(encoded_move));
  m.captured_pc = static_cast<OccupancyType>(move_captured(encoded_move));
  m.promo_pc = static_cast<OccupancyType>(move_promo(encoded_move));
  m.flags = move_flags(encoded_move);
  return m;
}
void undo_null_move(Board& b, const UndoNull& u);
UndoNull make_null_move(Board& b);
bool allow_null_move_outside_check(const Board& b, int depth, int min_depth);
bool allow_null_move(Board& b, int depth, int min_depth);

Undo make_move(Board& b, const Move& m);
int update_castling_rights(Board& b, const Move&);
void undo_move(Board& b, const Undo& u);
std::array<uint32_t, kMaxMovementCount>
generate_all_moves(const Board& board, SideToMove stm, uint16_t& move_count,
                   MoveGenType::Type type = MoveGenType::AllMoves);
using MoveList = std::array<uint32_t, kMaxMovementCount>;
uint16_t generate_legal_moves(const Board& board, SideToMove stm, MoveList& moves,
                              MoveGenType::Type type = MoveGenType::AllMoves);
// Captures and promotions only. The caller has ruled out check.
uint16_t generate_noisy_moves_outside_check(const Board& board, SideToMove stm,
                                            MoveList& moves);
MoveList generate_legal_moves(const Board& board, SideToMove stm,
                              uint16_t& move_count,
                              MoveGenType::Type type = MoveGenType::AllMoves);
bool is_quiet_position(Board& board, SideToMove stm);
inline bool is_quiet_position(Board& board) {
  return is_quiet_position(board, board.side_to_move);
}

class RankedMoves {
public:
  RankedMoves(
      const Board& board, const std::array<uint32_t, kMaxMovementCount>& moves,
      uint16_t move_count, uint32_t tt_code = 0,
      const KillerTable* killers = nullptr,
      const std::array<std::array<int, 64>, 64>* history_heuristic = nullptr,
      int ply = -1, uint32_t counter_move_code = 0,
      const ContinuationHistoryTable* continuation_heuristic = nullptr,
      const Move* parent_move = nullptr);

  // History is sampled at construction. The board must be restored before
  // requesting another move because SEE is evaluated on demand.
  uint32_t operator[](uint16_t index) {
    assert(index < move_count_);
    if (index >= ordered_count_) {
      order_through(index);
    }
    return keys_[index].code;
  }

  void copy_sorted_to(std::array<uint32_t, kMaxMovementCount>& moves);
  int capture_see(const Board& board, uint16_t index) const;

private:
  static constexpr int16_t kNotScored = std::numeric_limits<int16_t>::min();

  struct MoveKey {
    uint32_t code;
    int score;
    uint16_t emission_index;
    int16_t see;

    bool operator<(const MoveKey& other) const {
      if (score == other.score) {
        return emission_index < other.emission_index;
      }
      return score > other.score;
    }
  };

  friend class MovePicker;
  void append_quiets(const MoveList& moves, uint16_t count, uint16_t prefix,
                     const KillerTable* killers,
                     const std::array<std::array<int, 64>, 64>* history,
                     int ply, uint32_t counter,
                     const ContinuationHistoryTable* continuation,
                     const Move* parent);
  bool resolve_capture(MoveKey& key);
  // The last capture may need no SEE for ranking. Resolve it before the
  // stage boundary so pruning and the quiet-move merge reuse the result.
  int staged_capture_see(uint16_t index) {
    assert(index < ordered_count_);
    auto& key = keys_[index];
    if (key.see == kNotScored) {
      resolve_capture(key);
    }
    return key.see;
  }
  void order_through(uint16_t index);
  void sort_remaining();

  const Board& board_;
  std::array<MoveKey, kMaxMovementCount> keys_;
  uint16_t move_count_;
  uint16_t ordered_count_ = 0;
};

void sort_moves(
    const Board& board, std::array<uint32_t, kMaxMovementCount>& moves,
    uint16_t move_count, uint32_t tt_code = 0,
    const KillerTable* killers = nullptr,
    const std::array<std::array<int, 64>, 64>* history_heuristic = nullptr,
    int ply = -1, uint32_t counter_move_code = 0,
    const ContinuationHistoryTable* continuation_heuristic = nullptr,
    const Move* parent_move = nullptr);
} // namespace chess