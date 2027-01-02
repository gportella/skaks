#include "chess/aspiration_window.hpp"
#include "chess/search_detail.hpp"
#include "chess/board.hpp"
#include "chess/moves.hpp"
#include "chess/quiescence.hpp"
#include "chess/search.hpp"
#include "chess/search_params.hpp"
#include "chess/search_policy.hpp"
#include "chess/transposition_table.hpp"
#include "chess/types_io.hpp"

#include <atomic>
#include <thread>

#include <gtest/gtest.h>

namespace {

using chess::SideToMove;

using chess::search_detail::AspirationWindow;

TEST(AspirationWindow, StableRetriesKeepTheOppositeBound) {
  chess::SearchParams params;
  params.aspiration_window_max = 80;
  AspirationWindow window(params, 10, 50, true, true);
  EXPECT_EQ(window.alpha(), 40);
  EXPECT_EQ(window.beta(), 60);
  EXPECT_FALSE(window.retrying());
  EXPECT_TRUE(window.retry(40));
  EXPECT_TRUE(window.retrying());
  EXPECT_EQ(window.alpha(), 20);
  EXPECT_EQ(window.beta(), 60);
  EXPECT_TRUE(window.retry(65));
  EXPECT_EQ(window.alpha(), 20);
  EXPECT_EQ(window.beta(), 105);
  EXPECT_FALSE(window.retry(30));
  EXPECT_EQ(window.next_width(7), 80);
}

TEST(AspirationWindow, RecentersBothBoundsWhenStableRetryIsOff) {
  chess::SearchParams params;
  params.aspiration_window_max = 60;
  AspirationWindow window(params, 20, -50, true, false);
  EXPECT_TRUE(window.retry(-80));
  EXPECT_EQ(window.alpha(), -120);
  EXPECT_EQ(window.beta(), -40);
  EXPECT_TRUE(window.retry(-40));
  EXPECT_EQ(window.alpha(), -100);
  EXPECT_EQ(window.beta(), 20);
}

TEST(AspirationWindow, MateRetriesOnceWithFullBounds) {
  chess::SearchParams params;
  AspirationWindow window(params, 18, 30, true, true);
  EXPECT_TRUE(window.retry(chess::MATE_VALUE - 3));
  EXPECT_EQ(window.alpha(), -chess::INF);
  EXPECT_EQ(window.beta(), chess::INF);
  EXPECT_FALSE(window.retry(chess::MATE_VALUE));
}

TEST(AspirationWindow, NoPreviousMoveStartsWideAndSettledWidthsShrink) {
  chess::SearchParams params;
  params.aspiration_window_initial = 20;
  AspirationWindow window(params, 60, 30, false, true);
  EXPECT_EQ(window.alpha(), -chess::INF);
  EXPECT_EQ(window.beta(), chess::INF);
  EXPECT_FALSE(window.retry(50));
  EXPECT_EQ(window.next_width(2), 60);
  EXPECT_EQ(window.next_width(3), 30);
}

TEST(SearchCorrection, BoundsMustProveDirectionOfEvaluationError) {
  using chess::search_detail::informative_correction;
  // An exact score can correct in either direction.
  EXPECT_TRUE(informative_correction(10, -50, 0, 20));
  EXPECT_TRUE(informative_correction(10, 50, 0, 20));
  // A lower bound of 20 says nothing about an estimate of 30.
  EXPECT_FALSE(informative_correction(20, 30, 0, 20));
  EXPECT_FALSE(informative_correction(20, 20, 0, 20));
  EXPECT_TRUE(informative_correction(21, 20, 0, 20));
  // An upper bound of -20 says nothing about an estimate of -30.
  EXPECT_FALSE(informative_correction(-20, -30, -20, 0));
  EXPECT_FALSE(informative_correction(-20, -20, -20, 0));
  EXPECT_TRUE(informative_correction(-21, -20, -20, 0));
}

TEST(SearchPruning, MobilityBeforeEarlyCutoffsRespectsPinsAndStalemate) {
  using namespace chess;
  for (const char* fen : {
           "7k/5Q2/6K1/8/8/8/8/8 b - - 0 1",
           "4r2k/8/8/8/8/8/4P3/4K3 w - - 0 1",
           "4k3/4p3/8/8/8/8/8/K3R3 b - - 0 1",
           "7k/8/8/8/8/2R5/8/1K6 w - - 0 1",
           "7k/8/8/8/8/2B5/8/1K6 w - - 0 1",
           "knR5/8/1K6/8/8/8/8/8 b - - 0 1",
           "knR5/6p1/1K6/8/8/8/8/8 b - - 0 1",
           "knR5/8/1K6/8/6n1/8/8/8 b - - 0 1",
           "8/8/8/8/8/1k6/6P1/KNr5 w - - 0 1"}) {
    SCOPED_TRACE(fen);
    auto board = initial_board(fen);
    const auto stm = board.side_to_move;
    const auto before = board_to_fen(board);
    const bool expected = has_legal_moves(board, stm);
    EXPECT_EQ(search_detail::has_move_outside_check(board, stm), expected);
    EXPECT_EQ(board_to_fen(board), before);
  }
}

TEST(SearchPruning, MobilityMatchesGeneratedMovesOutsideCheck) {
  using namespace chess;
  std::uint32_t seed = 93751;
  for (int game = 0; game < 48; ++game) {
    auto board = initial_board(kStartFEN);
    for (int ply = 0; ply < 180; ++ply) {
      const auto stm = board.side_to_move;
      uint16_t count = 0;
      const auto moves = generate_legal_moves(board, stm, count);
      if (!is_check(board, stm)) {
        ASSERT_EQ(search_detail::has_move_outside_check(board, stm), count != 0)
            << board_to_fen(board);
      }
      if (!count) break;
      seed = 1664525u * seed + 1013904223u;
      auto move = decode_move(moves[seed % count]);
      (void)make_move(board, move);
    }
  }
}

TEST(SearchPruning, StaticCutoffDiscountsOnlyTheSurplusAboveBeta) {
  using namespace chess::search_policy;
  EXPECT_FALSE(reverse_futility(2, 169, 0, false));
  EXPECT_TRUE(reverse_futility(2, 170, 0, false));
  EXPECT_TRUE(reverse_futility(2, 120, 0, true));
  EXPECT_FALSE(reverse_futility(8, 900, 0, true));
  EXPECT_EQ(reverse_futility_score(171, 0), 57);
  EXPECT_EQ(reverse_futility_score(-29, -200), -143);
  EXPECT_EQ(reverse_futility_score(101, 100), 100);
}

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

TEST(SearchRoot, ReducesOnlyLateMovesAndReservesTwoPliesForStableLeads) {
  using chess::search_detail::root_reduction;
  EXPECT_EQ(root_reduction(4, 20, 3), 0);
  EXPECT_EQ(root_reduction(8, 8, 0), 0);
  EXPECT_EQ(root_reduction(8, 9, 0), 1);
  EXPECT_EQ(root_reduction(8, 4, 2), 0);
  EXPECT_EQ(root_reduction(8, 5, 2), 1);
  EXPECT_EQ(root_reduction(7, 13, 2), 1);
  EXPECT_EQ(root_reduction(8, 13, 1), 1);
  EXPECT_EQ(root_reduction(8, 13, 2), 2);
}

TEST(SearchRoot, ReordersQuietChallengersWithoutDisplacingTacticsOrTies) {
  using namespace chess;
  using enum OccupancyType;
  const auto tt = encode_move(1, 18, wN, empty, empty, 0);
  const auto first = encode_move(6, 21, wN, empty, empty, 0);
  const auto capture = encode_move(3, 35, wQ, bP, empty, 0);
  const auto second = encode_move(6, 23, wN, empty, empty, 0);
  const auto promotion = encode_move(48, 56, wP, empty, wQ, 0);
  const auto expensive = encode_move(12, 28, wP, empty, empty, kFlagDoublePush);
  std::array<uint32_t, kMaxMovementCount> moves{
      tt, first, capture, second, promotion, expensive};
  search_detail::RootEffort effort{};
  effort[12 * 64 + 28] = 900;
  search_detail::order_root_quiets(moves, 6, tt, effort);
  const std::array<uint32_t, kMaxMovementCount> expected{
      tt, expensive, capture, first, promotion, second};
  EXPECT_EQ(moves, expected);
}

TEST(SearchChecks, MatchesPlayedMovesAndRestoresPosition) {
  using namespace chess;
  for (const char* fen : {
           "8/8/8/RPp4k/8/8/8/K7 w - c6 0 1",    // En passant opens a rank.
           "5k2/8/8/8/8/8/8/4K2R w K - 0 1",     // Castling gives rook check.
           "8/8/8/3k4/8/8/8/KN6 w - - 0 1",      // Knight.
           "8/3k4/8/4P3/8/8/8/K7 w - - 0 1",     // Pawn.
           "k7/8/8/8/8/8/3p4/7K b - - 0 1",  // Black pawn promotion.
           "k7/8/8/8/3p4/8/4K3/8 b - - 0 1",  // Black pawn push.
           "4k3/8/8/8/4B3/8/8/K3R3 w - - 0 1",  // Discovered rook.
           "7k/8/8/4N3/8/8/8/B5K1 w - - 0 1",  // Discovered bishop.
           "3k4/8/8/3p4/8/8/3R4/K7 w - - 0 1",  // Checking capture.
           "7k/P7/8/8/8/8/8/K7 w - - 0 1",       // Promotions.
           "7k/8/8/8/8/8/p7/7K b - - 0 1",       // Black promotions.
           "2r2r1k/p5p1/2R1Q2p/3pBn2/3P4/3q4/P5PP/2R3K1 b - - 0 27",
       }) {
    SCOPED_TRACE(fen);
    auto board = initial_board(fen);
    const auto key = board.position_key;
    const auto original = board_to_fen(board);
    uint16_t count = 0;
    const auto moves = generate_legal_moves(board, board.side_to_move, count);
    int checks = 0;
    for (uint16_t i = 0; i < count; ++i) {
      auto move = decode_move(moves[i]);
      const auto predicted = search_detail::gives_check(board, move);
      ASSERT_EQ(board.position_key, key);
      ASSERT_EQ(board_to_fen(board), original);
      const auto undo = make_move(board, move);
      const bool actual = is_check(board, board.side_to_move);
      undo_move(board, undo);
      EXPECT_EQ(predicted, actual);
      checks += actual;
    }
    EXPECT_GT(checks, 0);
  }

  // Walk legal positions to exercise blocked rays, captures and both colours.
  std::uint32_t seed = 193717;
  for (int game = 0; game < 16; ++game) {
    auto board = initial_board(kStartFEN);
    for (int ply = 0; ply < 80; ++ply) {
      uint16_t count = 0;
      const auto moves = generate_legal_moves(board, board.side_to_move, count);
      if (!count) break;
      for (uint16_t i = 0; i < count; ++i) {
        auto move = decode_move(moves[i]);
        const bool predicted = search_detail::gives_check(board, move);
        const auto undo = make_move(board, move);
        const bool actual = is_check(board, board.side_to_move);
        undo_move(board, undo);
        ASSERT_EQ(predicted, actual) << board_to_fen(board) << " move " << moves[i];
      }
      seed = 1664525u * seed + 1013904223u;
      auto selected = decode_move(moves[seed % count]);
      (void)make_move(board, selected);
    }
  }
}

TEST(SearchPruning, ProtectsCheckingCapturesAndNonCheckingPromotions) {
  using namespace chess;
  // Qxd7+ sacrifices the queen. Qxg4 is an ordinary capture. axb8=N
  // promotes without checking the king on e8.
  auto board = initial_board("1r2k3/P2p4/8/8/6p1/8/8/K2Q4 w - - 0 1");
  const auto original = board_to_fen(board);
  const auto key = board.position_key;
  uint16_t count = 0;
  const auto moves = generate_legal_moves(board, board.side_to_move, count);
  int captures = 0;
  for (uint16_t i = 0; i < count; ++i) {
    const auto move = decode_move(moves[i]);
    if (move.captured_pc == OccupancyType::empty) {
      continue;
    }
    ++captures;
    EXPECT_EQ(search_detail::forcing_capture(board, move),
              move.captured_pc == OccupancyType::bR || move.to == 51);
    EXPECT_EQ(board.position_key, key);
    EXPECT_EQ(board_to_fen(board), original);
  }
  EXPECT_EQ(captures, 6);
}

TEST(SearchRoot, PutsChecksAfterHashMoveAndKeepsTiesStable) {
  using namespace chess;
  using enum OccupancyType;
  auto board = initial_board("7k/8/8/8/8/8/8/K2Q4 w - - 0 1");
  const auto queen = [](int to) { return encode_move(3, to, wQ, empty, empty, 0); };
  const auto tt = queen(11); // Qd2
  const auto quiet = queen(19); // Qd3
  const auto file_check = queen(7); // Qh1+
  const auto rank_check = queen(59); // Qd8+
  std::array<uint32_t, kMaxMovementCount> moves{
      tt, quiet, file_check, rank_check};
  search_detail::prioritize_checks(board, moves, 4, tt);
  const std::array<uint32_t, kMaxMovementCount> expected{
      tt, file_check, rank_check, quiet};
  EXPECT_EQ(moves, expected);
}

TEST(SearchRoot, QuietChallengerCanReplaceTheFirstIterationLeader) {
  // At depth one all moves tie. Only after Black replies does the
  // evaluator prefer the chosen pawn push. Try enough pushes to hit
  // late challengers regardless of the initial move ordering.
  for (int file = 0; file < 8; ++file) {
    auto board = chess::initial_board(chess::kStartFEN);
    const int target = 16 + file;
    const chess::EvaluatorFn evaluator =
        [target](const chess::Board& current, chess::NnueAdapter*) {
          const auto pawns = current.pieces_bb[static_cast<std::size_t>(
              chess::Piece::wP)];
          return current.side_to_move == SideToMove::White &&
                         (pawns & (1ULL << target))
                     ? 40
                     : 0;
        };
    // Keep the depth-one root move in the TT so that internal iterative
    // reduction does not turn the second iteration into another depth one.
    chess::TranspositionTable tt;
    chess::SearchParameters params{};
    params.depth = 2;
    const auto result = chess::search_position(
        board, board.side_to_move, params, evaluator, nullptr, &tt);
    EXPECT_EQ(result.score, 40) << file;
    EXPECT_EQ(result.best_move.to, target) << file;
    EXPECT_GE(result.pv_length, 2) << file;
  }
}

TEST(SearchPvsRetry, RetriesOnFailHigh) {
  EXPECT_TRUE(chess::search_detail::should_retry_pvs(20, 20));
  EXPECT_TRUE(chess::search_detail::should_retry_pvs(25, 20));
  EXPECT_FALSE(chess::search_detail::should_retry_pvs(19, 20));
}

TEST(SearchSingular, SubtractsMarginFromSideToMoveScore) {
  EXPECT_EQ(chess::search_detail::singular_threshold(100, 6, 8), 52);
  EXPECT_EQ(chess::search_detail::singular_threshold(-100, 6, 8), -148);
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

TEST(SearchClock, FastRootSavesTimeOnlyOnForcedClockedReplies) {
  auto board = chess::initial_board(
      "r1b1k2r/pp3pbp/2n3p1/2p5/1P2N3/P1P3P1/4PPBP/R1BqK2R w KQkq - 0 12");
  uint16_t count = 0;
  const auto moves = chess::generate_legal_moves(board, board.side_to_move, count);
  ASSERT_EQ(count, 1);
  chess::SearchParameters params{};
  params.depth = 5;
  params.fast_root_search = true;
  const auto run = [&] {
    const auto result = chess::search_position(
        board, board.side_to_move, params,
        [](const chess::Board&, chess::NnueAdapter*) { return 0; });
    EXPECT_EQ(result.best_move.to, chess::decode_move(moves[0]).to);
    EXPECT_EQ(result.best_move.from, chess::decode_move(moves[0]).from);
    return result.searched_depth;
  };
  EXPECT_EQ(run(), 5);
  params.limits.use_time = true;
  params.limits.white_time_ms = 60000;
  EXPECT_EQ(run(), 4);
  params.limits.per_move = true;
  EXPECT_EQ(run(), 5);
  params.limits.per_move = false;
  std::atomic<std::chrono::steady_clock::rep> start{0};
  params.ponder_start = &start;
  EXPECT_EQ(run(), 5);
  params.ponder_start = nullptr;
  params.limits.use_nodes = true;
  EXPECT_EQ(run(), 5);
  params.limits.use_nodes = false;
  params.pv_count = 2;
  EXPECT_EQ(run(), 5);
  params.pv_count = 1;
  params.fast_root_search = false;
  EXPECT_EQ(run(), 5);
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

TEST(SearchQuiescenceTT, ReusesEntryProbeOnlyAtTheHandoff) {
  auto board = chess::initial_board("4k3/8/8/3p4/4P3/8/8/4K3 w - - 0 1");
  const auto child = chess::initial_board("4k3/8/8/3P4/8/8/8/4K3 b - - 0 1");
  chess::TranspositionTable tt;
  tt.store(chess::search_detail::tt_key(child), 1, 125,
           chess::TranspositionFlag::Exact, chess::Move{}, 1);
  chess::TranspositionEntry prior{};
  prior.key = chess::search_detail::tt_key(board);
  prior.depth = 1;
  prior.flag = chess::TranspositionFlag::Exact;
  prior.score = 75;
  chess::QuiescenceBudget budget{};
  budget.entry_tt = &prior;
  std::uint64_t nodes = 0;
  const chess::EvaluatorFn evaluator =
      [](const chess::Board&, chess::NnueAdapter*) { return 0; };
  const auto search = [&] {
    return chess::quiescence(board, -chess::INF, chess::INF, SideToMove::White,
                             evaluator, nullptr, nodes, budget, &tt);
  };
  EXPECT_EQ(search(), 75);
  EXPECT_EQ(nodes, 1U);
  // A root miss must not suppress the cached reply to exd5.
  prior = {};
  EXPECT_EQ(search(), 125);
  EXPECT_EQ(nodes, 3U);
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

TEST(SearchQuiescence, DrawsStalemateEvenWhenStandPatWouldCut) {
  for (const char* fen : {
           "7k/5Q2/6K1/8/8/8/8/8 b - - 0 1",
           "8/8/8/8/8/6k1/5q2/7K w - - 0 1",
           // b2-b3 would expose the king to the rook on c2.
           "8/8/8/8/k7/8/KPr5/7r w - - 0 1",
       }) {
    SCOPED_TRACE(fen);
    auto board = chess::initial_board(fen);
    const chess::EvaluatorFn evaluator = [](const chess::Board&,
                                            chess::NnueAdapter*) { return 900; };
    std::uint64_t nodes = 0;
    EXPECT_EQ(chess::quiescence(board, -100, 100, board.side_to_move,
                                evaluator, nullptr, nodes), 0);
  }
}

TEST(SearchQuiescence, MatingCaptureSurvivesDeltaPruning) {
  // After ...Qe3+ Kh1 Qxc1+ Rxc1, material alone undervalues ...Rxc1#.
  auto board = chess::initial_board(
      "2r2r1k/p5p1/4Q2p/3pBn2/3P4/8/P5PP/2R4K b - - 0 30");
  const auto key = board.position_key;
  const chess::EvaluatorFn evaluator = [](const chess::Board&,
                                          chess::NnueAdapter*) { return 1000; };
  std::uint64_t nodes = 0;
  EXPECT_EQ(chess::quiescence(board, -1, 0, board.side_to_move, evaluator,
                              nullptr, nodes), -chess::MATE_VALUE + 1);
  EXPECT_EQ(board.position_key, key);
}

TEST(SearchQuiescence, SearchesQueenCaptureAcrossLargeAlphaGap) {
  auto board = chess::initial_board("7k/8/8/3q4/4P3/8/8/K7 w - - 0 1");
  const auto key = board.position_key;
  const chess::EvaluatorFn evaluator =
      [key](const chess::Board& current, chess::NnueAdapter*) {
        return current.position_key == key ? -800 : 100;
      };
  std::uint64_t nodes = 0;
  EXPECT_EQ(chess::quiescence(board, 0, 1, board.side_to_move, evaluator,
                              nullptr, nodes), 100);
  EXPECT_EQ(board.position_key, key);
}

TEST(SearchQuiescence, ReusesOnlyTheEntryEvaluationAndOrientsItForBlack) {
  auto board = chess::initial_board("7k/8/8/3p4/4P3/8/8/K7 b - - 0 1");
  const auto key = board.position_key;
  int calls = 0;
  const chess::EvaluatorFn evaluator =
      [&](const chess::Board& current, chess::NnueAdapter*) {
        EXPECT_NE(current.position_key, key);
        ++calls;
        return -80;
      };
  std::uint64_t nodes = 0;
  const auto search = [&](int raw_eval) {
    return chess::search_detail::quiescence_negamax(
        board, -chess::INF, chess::INF, board.side_to_move, evaluator, nullptr,
        nodes, {}, nullptr, 0, nullptr, raw_eval);
  };
  EXPECT_EQ(search(-100), 100); // Stand pat.
  EXPECT_EQ(search(0), 80);     // Capture.
  EXPECT_EQ(calls, 2);
  EXPECT_EQ(board.position_key, key);
}

TEST(SearchQuiescence, ResolvesCheckBeforeEvaluatingAtPlyLimit) {
  // Rxh7+ reaches the limit. The evaluator must see a legal king reply.
  // Keep a pawn on the board so Kxh7 still needs static evaluation.
  auto board = chess::initial_board("7k/7q/8/8/8/8/P7/K6R w - - 0 1");
  const auto key = board.position_key;
  const auto saved = chess::search_params();
  auto params = saved;
  params.quiescence_max_ply = 1;
  chess::set_search_params(params);

  const chess::EvaluatorFn evaluator =
      [key](const chess::Board& current, chess::NnueAdapter*) {
        EXPECT_FALSE(chess::is_check(current, current.side_to_move));
        return current.position_key == key ? 0 : 125;
      };
  std::uint64_t nodes = 0;
  const int score = chess::quiescence(board, -chess::INF, chess::INF,
                                      board.side_to_move, evaluator, nullptr,
                                      nodes);
  chess::set_search_params(saved);
  EXPECT_EQ(score, 125);
  EXPECT_GE(nodes, 3u);
  EXPECT_EQ(board.position_key, key);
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

TEST(SearchRegression, PrefersShorterMateFromRoot) {
  chess::reset_search_params();
  struct Position {
    std::string_view fen;
    chess::Square from;
    chess::Square to;
    int score;
  };
  const Position positions[] = {
      {"8/5p2/2K2p2/p3kp2/Rp2p3/4R2B/8/4Q3 w - - 0 1",
       chess::Square::E3, chess::Square::B3, chess::MATE_VALUE - 3},
      {"4q3/8/4r2b/rP2P3/P3KP2/2k2P2/5P2/8 b - - 0 1",
       chess::Square::E6, chess::Square::B6, -chess::MATE_VALUE + 3},
  };
  chess::SearchParameters params{};
  params.depth = 10;
  const chess::EvaluatorFn evaluator = [](const chess::Board&,
                                          chess::NnueAdapter*) { return 0; };

  for (const auto& position : positions) {
    SCOPED_TRACE(position.fen);
    auto board = chess::initial_board(position.fen);
    const auto result =
        chess::search_position(board, board.side_to_move, params, evaluator);
    EXPECT_EQ(result.best_move.from, chess::to_index(position.from));
    EXPECT_EQ(result.best_move.to, chess::to_index(position.to));
    EXPECT_EQ(result.score, position.score);
  }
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

TEST(TranspositionStorage, RoundTripsBoundsMatesAndMovesInOneCluster) {
  using namespace chess;
  TranspositionTable tt(4);
  TranspositionEntry entry;
  EXPECT_FALSE(tt.probe(0, entry));
  const Move promo{49, 56, OccupancyType::wP, OccupancyType::bR,
                   OccupancyType::wN, 0};
  const Move quiet{1, 18, OccupancyType::wN, OccupancyType::empty,
                   OccupancyType::empty, kFlagQuiet};
  tt.store(0, 0, 0, TranspositionFlag::Exact, Move{}, 0);
  tt.store(1, MAX_PLY, MATE_VALUE - 12, TranspositionFlag::LowerBound, promo, 12);
  tt.store(2, 7, -MATE_VALUE + 5, TranspositionFlag::UpperBound, quiet, 5);
  tt.store(3, 5, -127, TranspositionFlag::Exact, Move{}, 3);
  ASSERT_TRUE(tt.probe(0, entry));
  EXPECT_EQ(entry.depth, 0);
  ASSERT_TRUE(tt.probe(1, entry));
  EXPECT_EQ(entry.depth, MAX_PLY);
  EXPECT_EQ(entry.score, MATE_VALUE);
  EXPECT_EQ(entry.flag, TranspositionFlag::LowerBound);
  EXPECT_EQ(entry.best_move.promo_pc, promo.promo_pc);
  EXPECT_EQ(entry.best_move.captured_pc, promo.captured_pc);
  ASSERT_TRUE(tt.probe(2, entry));
  EXPECT_EQ(entry.flag, TranspositionFlag::UpperBound);
  EXPECT_EQ(entry.score, -MATE_VALUE);
  EXPECT_EQ(entry.best_move.flags, kFlagQuiet);
  tt.store(3, 1, 999, TranspositionFlag::LowerBound, quiet, 0);
  ASSERT_TRUE(tt.probe(3, entry));
  EXPECT_EQ(entry.score, -127);
  tt.store(4, 6, 12, TranspositionFlag::Exact, quiet, 0);
  EXPECT_FALSE(tt.probe(0, entry));
  EXPECT_TRUE(tt.probe(4, entry));
  tt.clear();
  EXPECT_FALSE(tt.probe(4, entry));
}

TEST(SearchDraw, LastReversibleMoveDrawsButPawnPushResetsClock) {
  using namespace chess;
  const EvaluatorFn eval = [](const Board&, NnueAdapter*) { return 500; };
  SearchParameters params{};
  params.depth = 3;
  TranspositionTable tt;
  auto board = initial_board("7k/8/8/8/8/8/8/KR6 w - - 0 90");
  const auto ordinary =
      search_position(board, board.side_to_move, params, eval, nullptr, &tt);
  EXPECT_GT(ordinary.score, 0);
  board.fifty_move_counter = 99;
  const auto draw =
      search_position(board, board.side_to_move, params, eval, nullptr, &tt);
  EXPECT_EQ(draw.score, 0);
  EXPECT_NE(draw.best_move.moving_pc, OccupancyType::empty);

  board = initial_board("7k/8/8/8/8/8/1P6/KR6 w - - 99 90");
  const auto win = search_position(board, board.side_to_move, params, eval);
  EXPECT_GT(win.score, 0);
  EXPECT_EQ(win.best_move.moving_pc, OccupancyType::wP);
}

TEST(SearchDraw, QuiescenceHonorsDrawsButMateTakesPrecedence) {
  using namespace chess;
  const EvaluatorFn eval = [](const Board&, NnueAdapter*) { return 500; };
  const auto score = [&](const char* fen) {
    auto board = initial_board(fen);
    std::uint64_t nodes = 0;
    return quiescence(board, -INF, INF, board.side_to_move, eval, nullptr, nodes);
  };
  EXPECT_EQ(score("7k/8/8/8/8/8/8/KR6 w - - 100 90"), 0);
  EXPECT_EQ(score("7k/8/8/8/8/8/8/KB6 w - - 0 1"), 0);
  EXPECT_EQ(score("7k/8/8/8/8/8/8/KN6 w - - 0 1"), 0);
  EXPECT_EQ(score("7k/8/8/8/8/8/8/K7 w - - 0 1"), 0);
  EXPECT_EQ(score("7k/8/8/8/8/8/2b5/KB6 w - - 0 1"), 0);
  EXPECT_NE(score("7k/8/8/8/8/8/8/KNN5 w - - 0 1"), 0);
  EXPECT_NE(score("7k/8/8/8/8/8/3b4/KB6 w - - 0 1"), 0);
  EXPECT_EQ(score("7k/6Q1/6K1/8/8/8/8/8 b - - 100 90"), MATE_VALUE);
}

// A depth-five coordinator can finish before the OS schedules its helper.
// Wait only in tests which explicitly require a worker observation.
void await_helper(const std::atomic<int>& observation) {
  const auto deadline = std::chrono::steady_clock::now() + std::chrono::seconds(2);
  while (!observation.load() && std::chrono::steady_clock::now() < deadline) {
    std::this_thread::yield();
  }
}

TEST(SearchWorkers, ReusesHelperAfterCancellationAndReplacesItOnReset) {
  using namespace chess;
  SearchWorkers workers;
  const auto main_thread = std::this_thread::get_id();
  std::atomic<int> created{0};

  auto search = [&](const char* fen, bool cancel) {
    auto board = initial_board(fen);
    const auto key = board.position_key;
    SearchParameters params{};
    params.depth = 5;
    std::atomic<bool> stop{false};
    params.abort_flag = &stop;
    std::atomic<int> observed{0};
    params.info_callback = [&](const SearchResult& info) {
      if (info.searched_depth == 1) await_helper(observed);
    };
    const EvaluatorFn evaluate = [&](const Board&, NnueAdapter*) {
      if (std::this_thread::get_id() != main_thread) {
        // OS thread IDs can be recycled. This token lasts for one worker.
        thread_local const int token = ++created;
        observed.store(token);
        if (cancel) {
          stop.store(true);
        }
      }
      return 0;
    };
    const auto result = workers.run(board, board.side_to_move, params, evaluate,
                                    nullptr, nullptr, 0, 1);
    EXPECT_EQ(board.position_key, key);
    EXPECT_NE(result.best_move.moving_pc, OccupancyType::empty);
    EXPECT_EQ(stop.load(), cancel);
    if (!cancel) {
      EXPECT_EQ(result.searched_depth, params.depth);
    }
    return observed.load();
  };

  // Keep the worker involved even with local seven-piece tablebases.
  const auto first = search("7k/4ppp1/8/8/8/8/1PPP4/KR6 w - - 0 1", true);
  ASSERT_NE(first, 0);
  EXPECT_EQ(search("kr6/1ppp4/8/8/8/8/4PPP1/7K b - - 0 1", false), first);
  workers.reset();
  EXPECT_GT(search("7k/4ppp1/8/8/8/8/1PPP4/KR6 w - - 0 1", false), first);
}

TEST(SearchWorkers, CorrectionHistorySurvivesSearchUntilNewGame) {
  using namespace chess;
  SearchWorkers workers;
  auto board = initial_board(kStartFEN);
  SearchParameters params{};
  params.depth = 5;
  params.limits.use_nodes = true;
  params.limits.node_limit = 200000;
  // Give static evaluation a systematic side-to-move bias to learn.
  const EvaluatorFn evaluate = [](const Board& position, NnueAdapter*) {
    return position.material_score +
           (position.side_to_move == SideToMove::White ? 150 : -150);
  };
  for (int helpers : {0, 1}) {
    const auto run = [&] {
      return workers.run(board, board.side_to_move, params, evaluate,
                         nullptr, nullptr, 0, helpers);
    };
    const auto cold = run();
    const auto warm = run();
    EXPECT_NE(warm.nodes, cold.nodes);
    workers.clear_correction_history();
    const auto cleared = run();
    EXPECT_EQ(cleared.nodes, cold.nodes);
    EXPECT_EQ(cleared.score, cold.score);
    EXPECT_EQ(cleared.best_move.from, cold.best_move.from);
    EXPECT_EQ(cleared.best_move.to, cold.best_move.to);
  }
}

TEST(SearchWorkers, SerialCoordinatorResetsAfterNodeLimitAndBoardChange) {
  using namespace chess;
  SearchWorkers workers;
  const auto owner = std::this_thread::get_id();
  NnueAdapter* adapter = nullptr;
  const EvaluatorFn evaluate = [&](const Board& board, NnueAdapter* current) {
    EXPECT_EQ(owner, std::this_thread::get_id());
    EXPECT_NE(current, nullptr);
    if (!adapter) {
      adapter = current;
    }
    EXPECT_EQ(adapter, current);
    return board.material_score;
  };
  auto board = initial_board("7k/8/8/8/8/8/8/KR6 w - - 0 1");
  const auto original = board.position_key;
  SearchParameters params{};
  params.depth = 8;
  params.limits.use_nodes = true;
  params.limits.node_limit = 100;
  const auto limited = workers.run(board, board.side_to_move, params, evaluate,
                                   nullptr, nullptr, 0, 0);
  EXPECT_EQ(limited.nodes, 100u);
  EXPECT_EQ(board.position_key, original);
  ASSERT_NE(adapter, nullptr);

  auto next = initial_board("kr6/8/8/8/8/8/8/7K b - - 0 1");
  params.limits = {};
  params.depth = 4;
  // Move ordering history is meant to carry between searches. Clear it so the
  // node count is comparable with a fresh search.
  workers.clear_correction_history();
  const auto reused = workers.run(next, next.side_to_move, params, evaluate,
                                  nullptr, nullptr, 0, 0);
  const auto fresh = search_position(
      next, next.side_to_move, params,
      [](const Board& position, NnueAdapter*) { return position.material_score; });
  EXPECT_EQ(reused.searched_depth, params.depth);
  EXPECT_EQ(reused.nodes, fresh.nodes);
  EXPECT_EQ(reused.score, fresh.score);
  EXPECT_EQ(reused.best_move.from, fresh.best_move.from);
  EXPECT_EQ(reused.best_move.to, fresh.best_move.to);
}

TEST(SearchDepth, ImmediateMateEndsBudgetedSearchAtNonzeroRootPly) {
  using namespace chess;
  for (const auto* fen : {"7k/8/5KQ1/8/8/8/8/8 w - - 0 1",
                          "8/8/8/8/8/5kq1/8/7K b - - 0 1"}) {
    SCOPED_TRACE(fen);
    auto board = initial_board(fen);
    MoveHistory history{};
    history.ply_count = 11;
    SearchParameters params{};
    params.depth = 12;
    params.limits.use_nodes = true;
    params.limits.node_limit = 12000;
    const EvaluatorFn evaluate = [](const Board&, NnueAdapter*) { return 0; };
    auto run = [&] {
      return search_position(board, board.side_to_move, params, evaluate,
                             &history);
    };
    const auto mate = run();
    EXPECT_EQ(orient_score(board.side_to_move, mate.score), MATE_VALUE - 11);
    EXPECT_EQ(mate.searched_depth, 1);
    EXPECT_LT(mate.nodes, params.limits.node_limit);
    params.limits.use_nodes = false;
    const auto fixed = run();
    EXPECT_EQ(fixed.searched_depth, params.depth);
    EXPECT_EQ(fixed.score, mate.score);
    EXPECT_LT(fixed.selective_depth, fixed.searched_depth);
  }
}

TEST(SearchDepth, ReportsDeepestVisitedPlyRelativeToRoot) {
  using namespace chess;
  auto board = initial_board("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1");
  MoveHistory history{};
  history.ply_count = 11;
  SearchParameters params{};
  params.depth = 1;
  const EvaluatorFn evaluate = [](const Board& position, NnueAdapter*) {
    return position.material_score;
  };
  auto result = search_position(board, board.side_to_move, params, evaluate,
                                &history);
  EXPECT_EQ(result.selective_depth, 1);
  int peak = 0;
  params.depth = 8;
  params.limits.use_nodes = true;
  params.limits.node_limit = 5000;
  params.info_callback = [&](const SearchResult& info) {
    EXPECT_GE(info.selective_depth, peak);
    peak = info.selective_depth;
  };
  result = search_position(board, board.side_to_move, params, evaluate, &history);
  EXPECT_GT(peak, 0);
  EXPECT_GE(result.selective_depth, peak);
}

TEST(SearchQuiescence, SeesMatingSacrificeWithNegativeExchange) {
  // 1.Qxg8+ Rxg8 2.Nxf7#. Material on g8 alone cannot justify the queen.
  auto board = chess::initial_board("5rbk/5p1p/5P1N/8/8/8/8/K5Q1 w - - 0 1");
  const auto key = board.position_key;
  const chess::EvaluatorFn evaluate =
      [](const chess::Board&, chess::NnueAdapter*) { return 0; };
  std::uint64_t nodes = 0;
  EXPECT_EQ(chess::quiescence(board, -chess::INF, chess::INF, board.side_to_move,
                              evaluate, nullptr, nodes), chess::MATE_VALUE - 3);
  EXPECT_EQ(board.position_key, key);
}

TEST(SearchPruning, MateDistanceKeepsAnImprovingMateInsideTheWindow) {
  using namespace chess;
  using search_detail::mate_distance_cutoff;
  for (const int ply : {1, 7, 99}) {
    const int winning = MATE_VALUE - ply - 1;
    const int losing = -MATE_VALUE + ply;
    EXPECT_EQ(mate_distance_cutoff(winning, INF, ply), winning);
    EXPECT_EQ(mate_distance_cutoff(-INF, losing, ply), losing);
    EXPECT_FALSE(mate_distance_cutoff(winning - 1, INF, ply));
    EXPECT_FALSE(mate_distance_cutoff(-INF, losing + 1, ply));
    EXPECT_FALSE(mate_distance_cutoff(-1, 0, ply));
  }
}

TEST(SearchWorkers, ParallelSearchPublishesOnlyCoordinatorInfoAndRespectsNodeCaps) {
  using namespace chess;
  SearchWorkers workers;
  auto board = initial_board(kStartFEN);
  const auto original = board.position_key;
  const auto owner = std::this_thread::get_id();
  std::atomic<int> helper_evals{0};
  const EvaluatorFn evaluate = [&](const Board& position, NnueAdapter*) {
    if (std::this_thread::get_id() != owner)
      ++helper_evals;
    return position.material_score;
  };
  SearchParameters params{};
  params.depth = 5;
  std::uint64_t last_nodes = 0;
  params.info_callback = [&](const SearchResult& info) {
    ASSERT_EQ(std::this_thread::get_id(), owner);
    if (!params.limits.use_nodes && info.searched_depth == 1) {
      await_helper(helper_evals);
    }
    EXPECT_GE(info.nodes, last_nodes);
    last_nodes = info.nodes;
  };
  for (int pass = 0; pass < 2; ++pass) {
    last_nodes = 0;
    helper_evals = 0;
    params.limits = {};
    auto result = workers.run(board, board.side_to_move, params, evaluate,
                              nullptr, nullptr, 0, 2);
    EXPECT_EQ(result.searched_depth, params.depth);
    EXPECT_GT(helper_evals.load(), 0);
    EXPECT_GT(last_nodes, 0u);
    EXPECT_GE(result.nodes, last_nodes);
    EXPECT_EQ(board.position_key, original);

    last_nodes = 0;
    helper_evals = 0;
    params.limits.use_nodes = true;
    params.limits.node_limit = 200;
    result = workers.run(board, board.side_to_move, params, evaluate,
                         nullptr, nullptr, 0, 2);
    EXPECT_EQ(result.nodes, 200u);
    EXPECT_EQ(helper_evals.load(), 0);
    EXPECT_LE(last_nodes, result.nodes);
    EXPECT_EQ(board.position_key, original);
  }
}

TEST(SearchWorkers, JoinsRootWorkersIfInfoCallbackThrows) {
  using namespace chess;
  SearchWorkers workers;
  auto board = initial_board(kStartFEN);
  const auto original = board.position_key;
  const EvaluatorFn evaluate = [](const Board& position, NnueAdapter*) {
    return position.material_score;
  };
  SearchParameters params{};
  params.depth = 4;
  struct Stop {};
  params.info_callback = [](const SearchResult&) { throw Stop{}; };
  EXPECT_THROW(workers.run(board, board.side_to_move, params, evaluate,
                           nullptr, nullptr, 0, 2), Stop);
  params.info_callback = nullptr;
  const auto result = workers.run(board, board.side_to_move, params, evaluate,
                                  nullptr, nullptr, 0, 2);
  EXPECT_EQ(result.searched_depth, params.depth);
  EXPECT_EQ(board.position_key, original);
}

TEST(NovaSearch, CountsHorizonOnceAndStopsAtExactBudget) {
  using namespace chess;
  auto board = initial_board(kStartFEN);
  const auto original = board_to_fen(board);
  SearchParameters params{};
  params.depth = 1;
  const EvaluatorFn flat = [](const Board&, NnueAdapter*) { return 0; };
  const auto result = search_position(board, board.side_to_move, params, flat);
  // One root and 20 legal quiet moves. No captures, checks or scout retries.
  EXPECT_EQ(result.nodes, 21u);
  EXPECT_EQ(result.searched_depth, 1);
  params.depth = 10;
  params.limits.use_nodes = true;
  params.limits.node_limit = 22;
  const auto limited = search_position(board, board.side_to_move, params, flat);
  EXPECT_EQ(limited.nodes, 22u);
  EXPECT_EQ(limited.searched_depth, 1);
  EXPECT_EQ(board_to_fen(board), original);
}

TEST(NovaSearch, ReplaysPrincipalVariationAfterScoutsAndRetries) {
  using namespace chess;
  for (const char* fen : {kStartFEN.data(),
           "r1bq1rk1/pp2bppp/2n1pn2/2pp4/3P4/2PBPN2/PP1N1PPP/R1BQ1RK1 b - - 0 9"}) {
    auto board = initial_board(fen);
    const auto original = board_to_fen(board);
    TranspositionTable table;
    SearchParameters params{};
    params.depth = 5;
    params.fast_root_search = true;
    const auto result = search_position(
        board, board.side_to_move, params,
        [](const Board& b, NnueAdapter*) { return b.material_score; },
        nullptr, &table);
    ASSERT_EQ(board_to_fen(board), original);
    ASSERT_FALSE(result.principal_variation.empty());
    EXPECT_EQ(result.principal_variation.front().from, result.best_move.from);
    EXPECT_EQ(result.principal_variation.front().to, result.best_move.to);
    EXPECT_EQ(result.principal_variation.size(), static_cast<size_t>(result.pv_length));
    for (const auto& move : result.principal_variation) {
      uint16_t count = 0;
      const auto moves = generate_legal_moves(board, board.side_to_move, count);
      const auto code = encode_move(move.from, move.to, move.moving_pc, move.captured_pc,
                                    move.promo_pc, move.flags);
      ASSERT_NE(std::find(moves.begin(), moves.begin() + count, code), moves.begin() + count);
      (void)make_move(board, move);
    }
  }
}
