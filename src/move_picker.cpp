#include "chess/move_picker.hpp"

#include "chess/attack_masks.hpp"
#include "chess/exchange.hpp"
#include "chess/search_stats.hpp"

#include <chrono>

namespace chess {

namespace {

template <typename Emit> uint16_t timed_generation(Emit emit) {
  if (!search_stats_enabled() || !search_stats_print_enabled()) {
    return emit();
  }
  const auto start = std::chrono::steady_clock::now();
  const auto count = emit();
  const auto elapsed = std::chrono::steady_clock::now() - start;
  const auto ns = std::chrono::duration_cast<std::chrono::nanoseconds>(elapsed);
  search_stats().movegen_calls.fetch_add(1, std::memory_order_relaxed);
  search_stats().movegen_time_ns.fetch_add(
      static_cast<uint64_t>(ns.count()), std::memory_order_relaxed);
  return count;
}

// Ordinary TT moves need only a geometry check and a king safety test.
// Special moves use the generator so castling, EP and promotion rules
// have one source of truth.
bool legal_ordinary_move(const Board& board, SideToMove stm, const Move& m) {
  const Bitboard from = bit_mask(m.from);
  const Bitboard to = bit_mask(m.to);
  const auto friendly = board.occupancy[to_index(stm)];
  const auto enemy = board.occupancy[to_index(flip_side(stm))];
  if (!(friendly & from) || (friendly & to) ||
      board.pieces[m.from] != m.moving_pc ||
      board.pieces[m.to] != m.captured_pc) {
    return false;
  }

  const auto occupied = friendly | enemy;
  const bool pawn = m.moving_pc == OccupancyType::wP ||
                    m.moving_pc == OccupancyType::bP;
  if (pawn && (to & (RANK_1 | RANK_8))) {
    return false;
  }
  if (pawn && m.captured_pc == OccupancyType::empty) {
    const bool white = stm == SideToMove::White;
    const auto step = white ? from << 8 : from >> 8;
    if (m.flags == kFlagDoublePush) {
      if (!(from & (white ? RANK_2 : RANK_7)) || (step & occupied) ||
          to != (white ? step << 8 : step >> 8)) {
        return false;
      }
    } else if (m.flags != kFlagQuiet || to != step) {
      return false;
    }
  } else {
    const auto flags = m.captured_pc == OccupancyType::empty ? kFlagQuiet : 0;
    if (m.flags != flags || !(get_all_attackers(board, m.to, occupied) & from)) {
      return false;
    }
  }

  const int king = board.king_positions[to_index(stm)];
  if (king < 0 || king >= 64) {
    return false;
  }
  const int target = m.from == king ? m.to : king;
  const auto after = (occupied ^ from) | to;
  return !(get_all_attackers(board, target, after) & enemy & ~to);
}

} // namespace

MovePicker::MovePicker(const Board& board, SideToMove stm, const Move* tt_move,
                       const KillerTable* killers,
                       const HistoryTable::Matrix* history_matrix, int ply,
                       uint32_t counter_code,
                       const ContinuationHistoryTable* continuation_table,
                       const Move* parent_move, bool in_check, bool qsearch)
    : board_(board), killers_(killers), history_(history_matrix), ply_(ply),
      counter_(counter_code), continuation_(continuation_table),
      parent_(parent_move), stm_(stm),
      type_(qsearch && !in_check ? MoveGenType::CapturesOnly
                                 : MoveGenType::AllMoves) {
  if (!tt_move && !qsearch && !in_check) {
    stage_ = Stage::Captures;
    return;
  }
  if (!tt_move || tt_move->from >= 64 || tt_move->to >= 64) {
    return;
  }
  const auto& m = *tt_move;
  const auto code = encode_move(m.from, m.to, m.moving_pc, m.captured_pc,
                                m.promo_pc, m.flags);
  if (m.promo_pc != OccupancyType::empty || flag_is_ep(m.flags) ||
      flag_is_castle(m.flags) || flag_is_long_castle(m.flags)) {
    const auto moves = legal_moves();
    if (std::ranges::find(moves, code) != moves.end()) {
      tt_code_ = code;
    }
  } else if ((type_ == MoveGenType::AllMoves ||
              m.captured_pc != OccupancyType::empty) &&
             legal_ordinary_move(board, stm, m)) {
    tt_code_ = code;
  }
}

void MovePicker::generate_captures() {
  count_ = timed_generation([&] {
    return generate_noisy_moves_outside_check(board_, stm_, moves_);
  });
  stage_ = Stage::Quiets;
}

void MovePicker::generate() {
  if (stage_ == Stage::Quiets && count_ != 0) {
    MoveList quiets;
    const auto n = timed_generation([&] {
      return generate_legal_moves(board_, stm_, quiets, MoveGenType::QuietMovesOnly);
    });
    assert(static_cast<std::size_t>(count_ + n) <= moves_.size());
    std::copy_n(quiets.begin(), n, moves_.begin() + count_);
    count_ += n;
    if (ranked_) {
      ranked_->append_quiets(moves_, count_, good_count_, killers_, history_,
                             ply_, counter_, continuation_, parent_);
    }
  } else {
    const auto type = stage_ == Stage::Quiets ? MoveGenType::QuietMovesOnly : type_;
    count_ = timed_generation([&] {
      return generate_legal_moves(board_, stm_, moves_, type);
    });
  }
  stage_ = Stage::Done;
}

RankedMoves& MovePicker::ranked() {
  if (!ranked_) {
    ranked_.emplace(board_, moves_, count_, tt_code_, killers_, history_, ply_,
                    counter_, continuation_, parent_);
  }
  return *ranked_;
}

uint32_t MovePicker::operator[](uint16_t index) {
  if (index == 0 && tt_code_) {
    return tt_code_;
  }
  if (!has_move(index)) {
    return 0;
  }
  if (stage_ == Stage::Quiets && index >= good_count_) {
    auto& order = ranked();
    const auto code = order[index];
    if (index == good_count_ && move_captured(code) &&
        order.staged_capture_see(index) > 0) {
      ++good_count_;
      return code;
    }
    ensure_generated();
  }
  return ranked()[index];
}

Move MovePicker::nextMove() {
  return has_move(next_) ? decode_move((*this)[next_++]) : Move{};
}

int MovePicker::capture_see(uint16_t index) const {
  if (index == 0 && tt_code_) {
    return static_exchange_eval(board_, decode_move(tt_code_));
  }
  assert(ranked_);
  return ranked_->capture_see(board_, index);
}

void MovePicker::copy_sorted_to(MoveList& out) {
  ensure_generated();
  ranked().copy_sorted_to(out);
}

} // namespace chess
