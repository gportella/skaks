#include "chess/move_ordering.hpp"

#include <algorithm>

namespace chess {

void HistoryTable::clear() {
  for (auto& row : entries_) {
    row.fill(0);
  }
  max_value_ = 0;
}

void HistoryTable::apply_delta(const Move& move, int delta) {
  const std::size_t from = static_cast<std::size_t>(move.from);
  const std::size_t to = static_cast<std::size_t>(move.to);
  int& entry = entries_[from][to];
  entry = std::clamp(entry + delta, 0, kHistoryMax);
  max_value_ = std::max(max_value_, entry);
}

void HistoryTable::update(const Move& move, int depth, bool success) {
  if (!is_quiet_move(move) || depth <= 0) {
    return;
  }
  const int delta = depth * depth;
  apply_delta(move, success ? delta : -delta);
}

int HistoryTable::score(const Move& move) const {
  if (!is_quiet_move(move)) {
    return 0;
  }
  const std::size_t from = static_cast<std::size_t>(move.from);
  const std::size_t to = static_cast<std::size_t>(move.to);
  return entries_[from][to];
}

const HistoryTable::Matrix& HistoryTable::matrix() const {
  return entries_;
}

HistoryTable::Matrix& HistoryTable::matrix() {
  return entries_;
}

void HistoryTable::maybe_decay() {
  if (max_value_ < kHistoryDecayTrigger) {
    return;
  }
  max_value_ = 0;
  for (auto& row : entries_) {
    for (auto& value : row) {
      value /= kHistoryDecayFactor;
      max_value_ = std::max(max_value_, value);
    }
  }
}

void ContinuationHistoryTable::clear() {
  for (auto& piece_slice : entries_) {
    for (auto& row : piece_slice) {
      row.fill(0);
    }
  }
  max_value_ = 0;
}

void ContinuationHistoryTable::apply_delta(const Move& parent_move,
                                           const Move& move, int delta) {
  const auto piece_index = static_cast<std::size_t>(parent_move.moving_pc);
  if (piece_index == 0 || piece_index >= entries_.size()) {
    return;
  }
  const auto parent_to = static_cast<std::size_t>(parent_move.to);
  const auto move_to = static_cast<std::size_t>(move.to);
  int& entry = entries_[piece_index][parent_to][move_to];
  entry = std::clamp(entry + delta, 0, kHistoryMax);
  max_value_ = std::max(max_value_, entry);
}

void ContinuationHistoryTable::update(const Move& parent_move, const Move& move,
                                      int depth, bool success) {
  if (!is_quiet_move(move) || depth <= 0) {
    return;
  }
  if (parent_move.moving_pc == OccupancyType::empty) {
    return;
  }
  const int delta = depth * depth;
  apply_delta(parent_move, move, success ? delta : -delta);
}

int ContinuationHistoryTable::score(const Move& parent_move,
                                    const Move& move) const {
  if (!is_quiet_move(move)) {
    return 0;
  }
  const auto piece_index = static_cast<std::size_t>(parent_move.moving_pc);
  if (piece_index == 0 || piece_index >= entries_.size()) {
    return 0;
  }
  const auto parent_to = static_cast<std::size_t>(parent_move.to);
  const auto move_to = static_cast<std::size_t>(move.to);
  return entries_[piece_index][parent_to][move_to];
}

void ContinuationHistoryTable::maybe_decay() {
  if (max_value_ < kHistoryDecayTrigger) {
    return;
  }
  max_value_ = 0;
  for (auto& piece_slice : entries_) {
    for (auto& row : piece_slice) {
      for (auto& value : row) {
        value /= kHistoryDecayFactor;
        max_value_ = std::max(max_value_, value);
      }
    }
  }
}

void CounterMoveTable::clear() {
  for (auto& row : entries_) {
    row.fill(0);
  }
}

void CounterMoveTable::store(const Move& previous, const Move& reply) {
  if (!is_quiet_move(reply)) {
    return;
  }
  const auto piece_index = static_cast<std::size_t>(previous.moving_pc);
  if (piece_index == 0 || piece_index >= entries_.size()) {
    return;
  }
  const auto to_index = static_cast<std::size_t>(previous.to);
  entries_[piece_index][to_index] =
      encode_move(reply.from, reply.to, reply.moving_pc, reply.captured_pc,
                  reply.promo_pc, reply.flags);
}

uint32_t CounterMoveTable::lookup(const Move& previous) const {
  const auto piece_index = static_cast<std::size_t>(previous.moving_pc);
  if (piece_index == 0 || piece_index >= entries_.size()) {
    return 0;
  }
  const auto to_index = static_cast<std::size_t>(previous.to);
  return entries_[piece_index][to_index];
}

void MoveOrderingTables::reset() {
  history_.clear();
  continuation_.clear();
  counter_.clear();
}

// Retain the latest replies, but discount old cutoff evidence between roots.
void MoveOrderingTables::age() {
  for (auto& row : history_.entries_)
    for (auto& value : row) value /= 2;
  for (auto& piece : continuation_.entries_)
    for (auto& row : piece)
      for (auto& value : row) value /= 2;
}

// Experimental signed gravity updates. Keep the existing depth-squared
// scale at small depths and damp repeated evidence near the bounds.
void MoveOrderingTables::record_cutoff(const Move* parent, const Move& winner,
                                       int depth, std::span<const uint32_t> failed_quiets) {
  if (depth <= 0) {
    return;
  }
  constexpr int limit = 16384;
  const int d = std::min(depth, 128);
  const int magnitude = d * d;
  auto learn = [&](const Move& move, int bonus) {
    if (!is_quiet_move(move)) {
      return;
    }
    auto adjust = [&](int& value) {
      value += bonus - value * magnitude / limit;
    };
    adjust(history_.entries_[move.from][move.to]);
    if (parent && parent->moving_pc != OccupancyType::empty) {
      const auto piece = static_cast<std::size_t>(parent->moving_pc);
      adjust(continuation_.entries_[piece][parent->to][move.to]);
    }
  };
  for (const auto code : failed_quiets) {
    learn(decode_move(code), -magnitude);
  }
  learn(winner, magnitude);
  if (parent && is_quiet_move(winner)) {
    counter_.store(*parent, winner);
  }
}

void MoveOrderingTables::record_history(const Move& move, int depth,
                                        bool success) {
  history_.update(move, depth, success);
}

int MoveOrderingTables::history_score(const Move& move) const {
  return history_.score(move);
}

const HistoryTable::Matrix* MoveOrderingTables::history_matrix() const {
  return &history_.matrix();
}

void MoveOrderingTables::record_continuation(const Move& parent_move,
                                             const Move& move, int depth,
                                             bool success) {
  continuation_.update(parent_move, move, depth, success);
}

int MoveOrderingTables::continuation_score(const Move& parent_move,
                                           const Move& move) const {
  return continuation_.score(parent_move, move);
}

const ContinuationHistoryTable* MoveOrderingTables::continuation_table() const {
  return &continuation_;
}

void MoveOrderingTables::record_counter(const Move& parent_move,
                                        const Move& reply_move) {
  if (!is_quiet_move(reply_move)) {
    return;
  }
  if (parent_move.moving_pc == OccupancyType::empty) {
    return;
  }
  counter_.store(parent_move, reply_move);
}

uint32_t MoveOrderingTables::counter_move(const Move& parent_move) const {
  if (parent_move.moving_pc == OccupancyType::empty) {
    return 0;
  }
  return counter_.lookup(parent_move);
}

void MoveOrderingTables::maybe_decay_history() {
  history_.maybe_decay();
  continuation_.maybe_decay();
}

} // namespace chess
