#include "chess/search_detail.hpp"
#include "chess/board.hpp"
#include "chess/moves.hpp"
#include "chess/quiescence.hpp"
#include "chess/search.hpp"
#include "chess/search_params.hpp"
#include "chess/transposition_table.hpp"
#include "chess/types_io.hpp"

#include <gtest/gtest.h>

namespace {

using chess::SideToMove;

TEST(SearchPruning, DepthSlopesPreserveBaselineAndShallowRules) {
  using namespace chess::search_detail;
  for (int d = 1; d <= 12; ++d) {
    EXPECT_EQ(reverse_margin(400, d, false), 400);
    EXPECT_EQ(capture_floor(d, false), 0);
  }
  EXPECT_EQ(reverse_margin(375, 3, true), 375);
  EXPECT_EQ(reverse_margin(375, 4, true), 415);
  EXPECT_EQ(reverse_margin(375, 8, true), 575);
  EXPECT_EQ(capture_floor(4, true), 0);
  EXPECT_EQ(capture_floor(5, true), -25);
  EXPECT_EQ(capture_floor(8, true), -100);
  EXPECT_EQ(capture_floor(16, true), -100);
}

TEST(SearchPvsRetry, WhiteTriggersOnFailHigh) {
  const bool needs_retry =
      chess::search_detail::should_retry_pvs(SideToMove::White, 25, 10, 20);
  EXPECT_TRUE(needs_retry);
}

TEST(SearchPvsRetry, WhiteDoesNotTriggerOnFailLow) {
  const bool needs_retry =
      chess::search_detail::should_retry_pvs(SideToMove::White, 5, 10, 20);
  EXPECT_FALSE(needs_retry);
}

TEST(SearchPvsRetry, BlackTriggersOnFailLow) {
  const bool needs_retry =
      chess::search_detail::should_retry_pvs(SideToMove::Black, 5, 10, 20);
  EXPECT_TRUE(needs_retry);
}

TEST(SearchPvsRetry, BlackDoesNotTriggerOnFailHigh) {
  const bool needs_retry =
      chess::search_detail::should_retry_pvs(SideToMove::Black, 25, 10, 20);
  EXPECT_FALSE(needs_retry);
}

TEST(SearchSingular, ExchangeMarginMirrorsForBlack) {
  EXPECT_EQ(chess::search_detail::singular_threshold(SideToMove::White, 100,
                                                    6, 8),
            52);
  EXPECT_EQ(chess::search_detail::singular_threshold(SideToMove::Black, -100,
                                                    6, 8),
            -52);
}

TEST(SearchRestrictedTT, ExcludedLineDoesNotPoisonUnrestrictedSearch) {
  auto board = chess::initial_board(chess::kStartFEN);
  const auto stm = board.side_to_move;
  uint16_t count = 0;
  const auto moves = chess::generate_legal_moves(board, stm, count);
  ASSERT_GT(count, 1);
  const auto preferred_move = chess::decode_move(moves[0]);
  const auto undo = chess::make_move(board, preferred_move);
  const auto preferred_key = board.position_key;
  chess::undo_move(board, undo);

  const chess::EvaluatorFn evaluator =
      [preferred_key](const chess::Board& current, chess::NnueAdapter*) {
        return current.position_key == preferred_key ? 150 : 0;
      };
  chess::TranspositionTable tt;
  chess::SearchParameters restricted{};
  restricted.depth = 1;
  restricted.root_excluded_moves = moves.data();
  restricted.root_excluded_count = 1;
  const auto alternate =
      chess::search_position(board, stm, restricted, evaluator, nullptr, &tt);
  EXPECT_EQ(alternate.score, 0);
  chess::TranspositionEntry entry{};
  EXPECT_FALSE(tt.probe(board.position_key, entry));

  chess::SearchParameters full{};
  full.depth = 1;
  const auto result =
      chess::search_position(board, stm, full, evaluator, nullptr, &tt);
  EXPECT_EQ(result.score, 150);
  EXPECT_EQ(result.best_move.from, preferred_move.from);
  EXPECT_EQ(result.best_move.to, preferred_move.to);
}

TEST(SearchRestrictedTT, AllExcludedMovesLeaveNoFallbackMove) {
  auto board = chess::initial_board(chess::kStartFEN);
  const auto stm = board.side_to_move;
  uint16_t count = 0;
  const auto moves = chess::generate_legal_moves(board, stm, count);
  ASSERT_GT(count, 0);
  chess::SearchParameters params{};
  params.depth = 1;
  params.root_excluded_moves = moves.data();
  params.root_excluded_count = count;
  const chess::EvaluatorFn evaluator = [](const chess::Board&,
                                            chess::NnueAdapter*) { return 0; };
  const auto result = chess::search_position(board, stm, params, evaluator);
  EXPECT_EQ(result.best_move.moving_pc, chess::OccupancyType::empty);
  EXPECT_EQ(result.outcome, chess::SearchResult::Outcome::InProgress);
}

TEST(SearchQuiescenceBudget, NodeLimitAbortsAndUnwindsTheCapture) {
  auto board = chess::initial_board("4k3/8/8/3p4/4P3/8/8/4K3 w - - 0 1");
  const auto key = board.position_key;
  const auto stm = board.side_to_move;
  const chess::EvaluatorFn evaluator = [](const chess::Board&,
                                          chess::NnueAdapter*) { return 100; };
  chess::TranspositionTable tt;
  std::uint64_t nodes = 0;
  chess::QuiescenceBudget budget{};
  budget.node_limit = 1;

  EXPECT_FALSE(chess::quiescence(board, -chess::INF, chess::INF, stm,
                                 evaluator, nullptr, nodes, budget, &tt));
  EXPECT_EQ(nodes, 1U);
  EXPECT_EQ(board.position_key, key);
  EXPECT_EQ(board.side_to_move, stm);
  chess::TranspositionEntry entry{};
  EXPECT_FALSE(tt.probe(key, entry));
}

TEST(SearchQuiescenceBudget, PollsCancellationInsideACaptureSequence) {
  auto board = chess::initial_board("4k3/8/8/3p4/4P3/8/8/4K3 w - - 0 1");
  const auto key = board.position_key;
  const chess::EvaluatorFn evaluator = [](const chess::Board&,
                                          chess::NnueAdapter*) { return 100; };
  std::uint64_t nodes = 63;
  chess::QuiescenceBudget budget{};
  budget.stop_requested = [](void*, std::uint64_t) { return true; };

  EXPECT_FALSE(chess::quiescence(board, -chess::INF, chess::INF,
                                 board.side_to_move, evaluator, nullptr, nodes,
                                 budget));
  EXPECT_EQ(nodes, 64U);
  EXPECT_EQ(board.position_key, key);
}

TEST(SearchQuiescence, ScoresCheckmateWithoutStaticEvaluation) {
  auto board = chess::initial_board("7k/6Q1/6K1/8/8/8/8/8 b - - 0 1");
  std::uint64_t nodes = 0;
  const chess::EvaluatorFn evaluator = [](const chess::Board&,
                                          chess::NnueAdapter*) {
    ADD_FAILURE() << "Static evaluation is unused in checkmate";
    return 0;
  };

  EXPECT_EQ(chess::quiescence(board, -chess::INF, chess::INF,
                              board.side_to_move, evaluator, nullptr, nodes),
            chess::MATE_VALUE);
}

TEST(SearchQuiescenceTT, MateDistanceSurvivesCacheHitAtDifferentPly) {
  const chess::EvaluatorFn evaluator = [](const chess::Board&,
                                          chess::NnueAdapter*) { return 0; };
  for (const char* fen : {"7k/6Q1/6K1/8/8/8/8/8 b - - 0 1",
                          "8/8/8/8/8/6k1/6q1/7K w - - 0 1"}) {
    auto board = chess::initial_board(fen);
    const auto stm = board.side_to_move;
    const int sign = stm == SideToMove::White ? -1 : 1;
    chess::TranspositionTable tt;
    std::uint64_t nodes = 0;
    for (const int ply : {7, 19, 3}) {
      const auto score = chess::quiescence(board, -chess::INF, chess::INF, stm,
                                          evaluator, nullptr, nodes, &tt, ply);
      EXPECT_EQ(score, sign * (chess::MATE_VALUE - ply));
    }
  }
}

TEST(SearchQuiescence, FindsQuietMateWithoutCapturesAtThePlyLimit) {
  auto board = chess::initial_board("7k/8/5KQ1/8/8/8/8/8 w - - 0 1");
  const auto saved = chess::search_params();
  auto params = saved;
  params.quiescence_max_quiet_checks = 16;
  params.quiescence_max_ply = 1;
  chess::set_search_params(params);

  std::uint64_t nodes = 0;
  const chess::EvaluatorFn evaluator = [](const chess::Board&,
                                          chess::NnueAdapter*) { return 0; };
  const auto score = chess::quiescence(board, -chess::INF, chess::INF,
                                      board.side_to_move, evaluator, nullptr,
                                      nodes, nullptr, 7);
  chess::set_search_params(saved);
  EXPECT_EQ(score, chess::MATE_VALUE - 8);
}

TEST(SearchQuiescence, IncludesEnPassantOnTheTacticalHorizon) {
  auto board = chess::initial_board("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1");
  const auto initial_key = board.position_key;
  const chess::EvaluatorFn evaluator =
      [initial_key](const chess::Board& current, chess::NnueAdapter*) {
        return current.position_key == initial_key ? 0 : 100;
      };
  std::uint64_t nodes = 0;
  EXPECT_EQ(chess::quiescence(board, -chess::INF, chess::INF,
                              board.side_to_move, evaluator, nullptr, nodes),
            100);
}

TEST(SearchQuiescence, SearchesCapturesLateInTheGame) {
  auto board = chess::initial_board("4k3/8/8/3p4/4P3/8/8/4K3 w - - 0 11");
  const auto initial_key = board.position_key;
  const chess::EvaluatorFn evaluator =
      [initial_key](const chess::Board& current, chess::NnueAdapter*) {
        return current.position_key == initial_key ? 0 : 100;
      };

  for (const int game_ply : {0, 20}) {
    SCOPED_TRACE(game_ply);
    std::uint64_t nodes = 0;
    EXPECT_EQ(chess::quiescence(board, -chess::INF, chess::INF,
                                board.side_to_move, evaluator, nullptr, nodes,
                                nullptr, game_ply),
              100);
    EXPECT_GT(nodes, 1U);
  }
}

TEST(SearchQuiescenceTT, RetainsStandPatWhenTheFirstCaptureIsWorse) {
  const std::string_view positions[] = {
      "4k3/8/8/3p4/4P3/8/8/4K3 w - - 0 1",
      "4k3/8/8/3p4/4P3/8/8/4K3 b - - 0 1",
  };
  for (const auto fen : positions) {
    SCOPED_TRACE(fen);
    auto board = chess::initial_board(fen);
    const auto key = board.position_key;
    const bool white = board.side_to_move == SideToMove::White;
    const chess::EvaluatorFn evaluator =
        [key, white](const chess::Board& current, chess::NnueAdapter*) {
          return current.position_key == key ? 100 : (white ? 50 : 150);
        };
    chess::TranspositionTable tt;
    std::uint64_t nodes = 0;
    EXPECT_EQ(chess::quiescence(board, -chess::INF, chess::INF,
                                board.side_to_move, evaluator, nullptr, nodes,
                                &tt),
              100);
    EXPECT_GT(nodes, 1U);
    chess::TranspositionEntry entry{};
    ASSERT_TRUE(tt.probe(key, entry));
    EXPECT_EQ(entry.flag, chess::TranspositionFlag::Exact);
    EXPECT_EQ(entry.score, 100);
    EXPECT_EQ(entry.best_move.moving_pc, chess::OccupancyType::empty);
  }
}

TEST(SearchQuiescenceTT, RetainsStandPatBoundsAtDepthZero) {
  const std::string_view positions[] = {
      chess::kStartFEN,
      "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR b KQkq - 0 1",
  };
  for (const auto fen : positions) {
    SCOPED_TRACE(fen);
    auto board = chess::initial_board(fen);
    const auto stm = board.side_to_move;
    chess::TranspositionTable tt;
    chess::SearchParameters params{};
    params.depth = 1;
    const chess::EvaluatorFn evaluator = [](const chess::Board&,
                                            chess::NnueAdapter*) { return 25; };
    const auto result =
        chess::search_position(board, stm, params, evaluator, nullptr, &tt);
    ASSERT_EQ(result.searched_depth, 1);
    ASSERT_EQ(result.score, 25);

    uint16_t count = 0;
    const auto moves = chess::generate_legal_moves(board, stm, count);
    const auto expected = stm == SideToMove::White
                              ? chess::TranspositionFlag::UpperBound
                              : chess::TranspositionFlag::LowerBound;
    int bound_count = 0;
    for (uint16_t i = 0; i < count; ++i) {
      const auto undo = chess::make_move(board, chess::decode_move(moves[i]));
      chess::TranspositionEntry entry{};
      if (tt.probe(board.position_key, entry) && entry.flag == expected) {
        ++bound_count;
      }
      chess::undo_move(board, undo);
    }
    EXPECT_EQ(bound_count, count - 1);
  }
}

TEST(SearchRegression, FindsMateWithADefendedQueenCapture) {
  auto board = chess::initial_board(
      "R4r2/Q3bp2/2pk3p/1p2p1p1/1P2Pn2/2PqB2P/5PP1/6K1 w - - 4 31");
  chess::SearchParameters params{};
  params.depth = 2;
  const chess::EvaluatorFn evaluator = [](const chess::Board&,
                                          chess::NnueAdapter*) { return 0; };
  chess::TranspositionTable tt;
  const auto result =
      chess::search_position(board, board.side_to_move, params, evaluator,
                             nullptr, &tt);
  EXPECT_EQ(result.best_move.from, chess::to_index(chess::Square::E3));
  EXPECT_EQ(result.best_move.to, chess::to_index(chess::Square::C5));
  EXPECT_TRUE(chess::is_mate_score(result.score));
}

TEST(SearchRegression, PreservesMateDistanceFromQuiescence) {
  auto board = chess::initial_board(
      "R4r2/Q3bp2/2pk3p/1p2p1p1/1P2Pn2/2PqB2P/5PP1/6K1 w - - 4 31");
  chess::SearchParameters params{};
  params.depth = 1;
  const chess::EvaluatorFn evaluator = [](const chess::Board&,
                                          chess::NnueAdapter*) { return 0; };
  chess::TranspositionTable tt;
  const auto result =
      chess::search_position(board, board.side_to_move, params, evaluator,
                             nullptr, &tt);
  EXPECT_EQ(result.best_move.from, chess::to_index(chess::Square::E3));
  EXPECT_EQ(result.best_move.to, chess::to_index(chess::Square::C5));
  EXPECT_EQ(result.score, chess::MATE_VALUE - 3);
}

TEST(DISABLED_SearchRegression, PrefersShorterMateFromRoot) {
  chess::reset_search_params();

  chess::Board board = chess::initial_board(
      "8/5p2/2K2p2/p3kp2/Rp2p3/4R2B/8/4Q3 w - - 0 1");

  chess::SearchParameters params{};
  params.depth = 10;

  const chess::EvaluatorFn evaluator = [](const chess::Board&,
                                          chess::NnueAdapter*) { return 0; };
  const chess::SearchResult result =
      chess::search_position(board, board.side_to_move, params, evaluator);

  EXPECT_EQ(result.best_move.from, chess::to_index(chess::Square::E3));
  EXPECT_EQ(result.best_move.to, chess::to_index(chess::Square::B3));
  EXPECT_TRUE(chess::is_mate_score(result.score));

  chess::reset_search_params();
}

} // namespace

TEST(SearchTTPolicy, PreserveRetryWindowUnlessBoundCuts) {
  using namespace chess;
  int alpha = -235;
  int beta = 1365;
  EXPECT_FALSE(apply_tt_score(TTScorePolicy::CutoffOnly,
                              TranspositionFlag::LowerBound, 565, alpha, beta));
  EXPECT_FALSE(apply_tt_score(TTScorePolicy::CutoffOnly,
                              TranspositionFlag::UpperBound, 639, alpha, beta));
  EXPECT_EQ(alpha, -235);
  EXPECT_EQ(beta, 1365);
  EXPECT_TRUE(apply_tt_score(TTScorePolicy::CutoffOnly,
                             TranspositionFlag::LowerBound, beta, alpha, beta));
  EXPECT_TRUE(apply_tt_score(TTScorePolicy::CutoffOnly,
                             TranspositionFlag::UpperBound, alpha, alpha, beta));
  EXPECT_TRUE(apply_tt_score(TTScorePolicy::CutoffOnly,
                             TranspositionFlag::Exact, 74, alpha, beta));
}

TEST(SearchTTPolicy, ProtectedPvIgnoresScoresAndControlStillTightens) {
  using namespace chess;
  int alpha = -100;
  int beta = 100;
  for (auto flag : {TranspositionFlag::Exact, TranspositionFlag::LowerBound,
                    TranspositionFlag::UpperBound}) {
    for (int score : {-200, 0, 200}) {
      EXPECT_FALSE(apply_tt_score(TTScorePolicy::MoveOnly, flag, score,
                                  alpha, beta));
    }
  }
  EXPECT_EQ(alpha, -100);
  EXPECT_EQ(beta, 100);
  EXPECT_FALSE(apply_tt_score(TTScorePolicy::Tighten,
                              TranspositionFlag::LowerBound, -20, alpha, beta));
  EXPECT_FALSE(apply_tt_score(TTScorePolicy::Tighten,
                              TranspositionFlag::UpperBound, 40, alpha, beta));
  EXPECT_EQ(alpha, -20);
  EXPECT_EQ(beta, 40);
}
