#pragma once

#include "chess/move_ordering.hpp"
#include "chess/moves.hpp"

#include <algorithm>
#include <optional>
#include <span>

namespace chess {

// A legal TT move proves mobility. Materialize the remaining moves only
// when needed for a second choice, exclusions, or a full-list operation.
class MovePicker {
public:
  MovePicker(const Board& board, SideToMove stm, const Move* tt_move,
             const KillerTable* killers,
             const HistoryTable::Matrix* history_matrix, int ply,
             uint32_t counter_code,
             const ContinuationHistoryTable* continuation_table,
             const Move* parent_move, bool in_check, bool qsearch = false);

  // Apply root and singular exclusions before requesting any moves.
  template <typename Predicate> void exclude(Predicate excluded) {
    assert(!ranked_ && next_ == 0);
    ensure_generated();
    const auto end = std::remove_if(moves_.begin(), moves_.begin() + count_,
                                    excluded);
    count_ = static_cast<uint16_t>(end - moves_.begin());
    if (tt_code_ && excluded(tt_code_)) {
      tt_code_ = 0;
    }
  }

  uint16_t size() {
    ensure_generated();
    return count_;
  }
  bool has_move(uint16_t index) {
    if (index == 0 && tt_code_) {
      return true;
    }
    if (stage_ == Stage::Captures) {
      generate_captures();
    }
    return index < count_ || index < size();
  }
  uint32_t tt_code() const { return tt_code_; }
  std::span<const uint32_t> legal_moves() {
    ensure_generated();
    return std::span(moves_).first(count_);
  }

  uint32_t operator[](uint16_t index);
  Move nextMove();
  int capture_see(uint16_t index) const;
  void copy_sorted_to(MoveList& out);

private:
  enum class Stage { Captures, Quiets, All, Done };
  void generate_captures();
  void generate();
  void ensure_generated() {
    if (stage_ != Stage::Done) {
      generate();
    }
  }
  RankedMoves& ranked();

  const Board& board_;
  const KillerTable* killers_;
  const HistoryTable::Matrix* history_;
  int ply_;
  uint32_t counter_;
  const ContinuationHistoryTable* continuation_;
  const Move* parent_;
  MoveList moves_;
  SideToMove stm_;
  MoveGenType::Type type_;
  Stage stage_ = Stage::All;
  uint16_t good_count_ = 0;
  uint16_t count_ = 0;
  uint16_t next_ = 0;
  uint32_t tt_code_ = 0;
  std::optional<RankedMoves> ranked_;
};

} // namespace chess
