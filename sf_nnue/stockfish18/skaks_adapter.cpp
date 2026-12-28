#include "chess/nnue_sf.hpp"
#include "../probe.h"

#include "src/bitboard.h"
#include "src/evaluate.h"
#include "src/nnue/network.h"
#include "src/position.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <iostream>
#include <mutex>
#include <vector>

namespace {
namespace sf = Stockfish;
namespace nnue = Stockfish::Eval::NNUE;

std::once_flag initialize_once;
std::unique_ptr<nnue::Networks> networks;

sf::PieceType promotion_type(chess::OccupancyType piece) {
  using chess::OccupancyType;
  switch (piece) {
  case OccupancyType::wN: case OccupancyType::bN: return sf::KNIGHT;
  case OccupancyType::wB: case OccupancyType::bB: return sf::BISHOP;
  case OccupancyType::wR: case OccupancyType::bR: return sf::ROOK;
  default: return sf::QUEEN;
  }
}

sf::Move translate(const chess::Move& move) {
  const auto from = static_cast<sf::Square>(move.from);
  const auto to = static_cast<sf::Square>(move.to);
  if (chess::flag_is_castle(move.flags) || chess::flag_is_long_castle(move.flags)) {
    const auto rook = sf::make_square(chess::flag_is_long_castle(move.flags) ? sf::FILE_A : sf::FILE_H,
                                      sf::rank_of(from));
    return sf::Move::make<sf::CASTLING>(from, rook);
  }
  if (chess::flag_is_ep(move.flags))
    return sf::Move::make<sf::EN_PASSANT>(from, to);
  if (move.promo_pc != chess::OccupancyType::empty)
    return sf::Move::make<sf::PROMOTION>(from, to, promotion_type(move.promo_pc));
  return sf::Move(from, to);
}

struct EvaluationState {
  nnue::AccumulatorStack accumulators;
  nnue::AccumulatorCaches caches{*networks};
  int evaluate(const sf::Position& position) {
    // Stockfish's optimism belongs to its search. Use zero in Skaks.
    const int value = sf::Eval::evaluate(*networks, position, accumulators, caches, 0);
    return convert(position, value);
  }

  static int convert(const sf::Position& position, int value) {
    // Stockfish 18 UCIEngine::to_cp, using the material model from
    // src/uci.cpp. Skaks uses centipawns for material and pruning margins.
    const int material = position.count<sf::PAWN>() +
        3 * (position.count<sf::KNIGHT>() + position.count<sf::BISHOP>()) +
        5 * position.count<sf::ROOK>() + 9 * position.count<sf::QUEEN>();
    const double m = std::clamp(material, 17, 78) / 58.0;
    const double units = ((-72.32565836 * m + 185.93832038) * m -
                          144.58862193) * m + 416.44950446;
    const int cp = static_cast<int>(std::round(100.0 * value / units));
    return position.side_to_move() == sf::WHITE ? cp : -cp;
  }
};
} // namespace

void Stockfish::Probe::init(const char* big_path, const char* small_path) {
  std::call_once(initialize_once, [&] {
    sf::Bitboards::init();
    sf::Position::init();
    auto loaded = std::make_unique<nnue::Networks>(
        nnue::EvalFile{"nn-c288c895ea92.nnue", "", ""},
        nnue::EvalFile{"nn-37f18f62d772.nnue", "", ""});
    const auto log = [](std::string_view message) { std::cerr << message << '\n'; };
    loaded->big.load("", big_path);
    loaded->small.load("", small_path);
    loaded->big.verify(big_path, log);
    loaded->small.verify(small_path, log);
    networks = std::move(loaded);
  });
}

namespace chess {

struct NnueAdapter::Impl {
  const Board* board = nullptr;
  sf::Position position;
  // Position links each state to its parent by address. Keep storage
  // stable and reuse each ply instead of constructing a state per node.
  std::array<sf::StateInfo, nnue::AccumulatorStack::MaxSize> states;
  std::vector<sf::Move> moves;
  std::unique_ptr<EvaluationState> eval;

  // The network and material blend are independent of the halfmove clock.
  // Cache that value and always apply Stockfish's rule-50 scaling on read.
  struct CachedEval {
    sf::Key key = 0;
    int blended = 0;
    bool valid = false;
  };
  static constexpr std::size_t score_count = 1u << 16;
  std::array<CachedEval, score_count> scores{};

  int cached_score() {
    const auto key = position.state()->key;
    auto& entry = scores[key & (score_count - 1)];
    if (!entry.valid || entry.key != key) {
      const int score = sf::Eval::evaluate_before_rule50(
          *networks, position, eval->accumulators, eval->caches, 0);
      entry = {key, score, true};
    }
    const int value = sf::Eval::adjust_rule50(entry.blended, position.rule50_count());
    return EvaluationState::convert(position, value);
  }

  // Skaks permits a longer search stack than Stockfish. Refresh from the
  // Skaks board at extreme depths while keeping the parent stack intact.
  bool can_push() const {
    return moves.size() < nnue::AccumulatorStack::MaxSize - 1;
  }
};

NnueAdapter::NnueAdapter() : impl_(std::make_unique<Impl>()) {}
NnueAdapter::NnueAdapter(const Board& board) : NnueAdapter() { reset(board); }
NnueAdapter::~NnueAdapter() = default;
NnueAdapter::NnueAdapter(NnueAdapter&&) noexcept = default;
NnueAdapter& NnueAdapter::operator=(NnueAdapter&&) noexcept = default;

void NnueAdapter::reset(const Board& board) {
  auto& impl = *impl_;
  impl.board = &board;
  impl.moves.clear();
  impl.moves.reserve(nnue::AccumulatorStack::MaxSize);
  if (!networks)
    return;
  if (!impl.eval)
    impl.eval = std::make_unique<EvaluationState>();
  impl.eval->accumulators.reset();
  impl.position.set(board_to_fen(board), false, &impl.states.front());
}

bool NnueAdapter::in_check(const Board& board, SideToMove stm) const {
  const auto& impl = *impl_;
  if (impl.eval && impl.board == &board && stm == board.side_to_move &&
      impl.moves.size() < nnue::AccumulatorStack::MaxSize) {
    return impl.position.checkers() != 0;
  }
  return is_check(board, stm);
}

void NnueAdapter::push_move(const Move& move) {
  auto& impl = *impl_;
  if (!impl.eval)
    return;
  const auto translated = translate(move);
  if (impl.can_push()) {
    auto [piece, threats] = impl.eval->accumulators.push();
    impl.position.do_move(translated, impl.states[impl.moves.size() + 1],
                          impl.position.gives_check(translated), piece, threats, nullptr, nullptr);
  }
  impl.moves.push_back(translated);
}

void NnueAdapter::push_null() {
  auto& impl = *impl_;
  if (!impl.eval)
    return;
  if (impl.can_push()) {
    auto& state = impl.states[impl.moves.size() + 1];
    impl.position.do_null_move(state, nullptr);
    state.rule50 = impl.board->fifty_move_counter;
  }
  impl.moves.push_back(sf::Move::null());
}

void NnueAdapter::pop_move() {
  auto& impl = *impl_;
  if (impl.moves.empty())
    return;
  const auto move = impl.moves.back();
  impl.moves.pop_back();
  if (!impl.can_push())
    return;
  if (move == sf::Move::null()) {
    impl.position.undo_null_move();
  } else {
    impl.position.undo_move(move);
    impl.eval->accumulators.pop();
  }
}

void NnueAdapter::pop_null() { pop_move(); }

int evaluate_nnue_stockfish(const Board& board) {
  if (!networks)
    return 0;
  thread_local EvaluationState eval;
  sf::StateInfo state;
  sf::Position position;
  position.set(board_to_fen(board), false, &state);
  eval.accumulators.reset();
  return eval.evaluate(position);
}

int evaluate_nnue_stockfish_incremental(const NnueAdapter& adapter, bool, int* complexity) {
  if (complexity)
    *complexity = 0;
  auto& impl = *adapter.impl_;
  if (!impl.board)
    return 0;
  if (!impl.eval || impl.moves.size() >= nnue::AccumulatorStack::MaxSize)
    return evaluate_nnue_stockfish(*impl.board);
  return impl.cached_score();
}

} // namespace chess
