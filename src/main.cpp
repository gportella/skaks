#include "chess/attack_masks.hpp"
#include "chess/board.hpp"
#include "chess/build_config.hpp"
#include "chess/cli.hpp"
#include "chess/defaults.hpp"
#include "chess/engine.hpp"
#include "chess/engine_params.hpp"
#include "chess/magic_bitboards.hpp"
#include "chess/moves.hpp"
#include "chess/params_loader.hpp"
#include "chess/perf.hpp"
#include "chess/polyglot.hpp"
#include "chess/pst_tables.hpp"
#include "chess/scoring_rules.hpp"
#include "chess/search.hpp"
#include "chess/search_stats.hpp"
#include "chess/syzygy.hpp"
#include "chess/types.hpp"
#include "chess/types_io.hpp"
#include "chess/uci.hpp"
#include "chess/version.hpp"

#include <algorithm>
#include <array>
#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <filesystem>
#include <iostream>
#include <memory>
#include <optional>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>

namespace {

#if SKAKS_ENABLE_HCE
constexpr std::array<const char*, static_cast<std::size_t>(chess::TermId::Count)>
    kTermNames = {"Material",      "PawnCenter",   "CenterControl",
                  "Attacking",     "KingSafety",   "KingMobility",
                  "Pins",          "PstMg",        "PstEg",
                  "PassedPawns",   "Initiative",   "Hanging",
                  "KingRing",      "BishopPair",   "RookFiles",
                  "MinorMobility", "PawnStructure"};
#endif

bool suppress_info_strings() {
  static bool initialized = false;
  static bool suppressed = false;
  if (!initialized) {
    initialized = true;
    const char* flag = std::getenv("SKAKS_SUPPRESS_INFO_STRINGS");
    if (flag != nullptr && *flag != '\0') {
      std::string value(flag);
      std::transform(
          value.begin(), value.end(), value.begin(),
          [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
      if (value == "1" || value == "true" || value == "yes" || value == "on") {
        suppressed = true;
      }
    }
  }
  return suppressed;
}

std::string compile_month_year() {
  const std::string_view date = __DATE__;
  if (date.size() < 11) {
    return std::string(date);
  }
  std::string out;
  out.reserve(8);
  out.append(date.substr(0, 3));
  out.push_back(' ');
  out.append(date.substr(7, 4));
  return out;
}

chess::SearchLimits to_search_limits(const chess::TimeControlOptions& options);

double game_outcome(chess::Board board) {
  const bool king_captured = board.king_captured != chess::PieceColor::None;
  const bool has_moves = chess::has_legal_moves(board, board.side_to_move);
  const bool side_in_check = chess::is_check(board, board.side_to_move);

  if (king_captured) {
    return board.king_captured == chess::PieceColor::White ? 0.0 : 1.0;
  }
  if (!has_moves && side_in_check) {
    return board.side_to_move == chess::SideToMove::White ? 0.0 : 1.0;
  }
  return 0.5;
}

struct ArenaSummary {
  int wins = 0;
  int losses = 0;
  int draws = 0;
  int games = 0;
  double score = 0.0;
};

ArenaSummary run_internal_arena(const chess::CliOptions& opts,
                                const chess::EngineParams& base_params,
                                const chess::EngineParams& cand_params,
                                chess::EvaluationMode eval_mode,
                                bool show_progress, int thread_count) {
  chess::Engine engine;
  engine.set_thread_count(std::max(thread_count, 1));
  engine.set_evaluation_mode(eval_mode);
  if (eval_mode == chess::EvaluationMode::Stockfish) {
    engine.init_nnue();
  }
  ArenaSummary summary{};

  const bool use_time = opts.time_control.enabled;
  const auto limits = to_search_limits(opts.time_control);

  for (int game_idx = 0; game_idx < opts.arena_games; ++game_idx) {
    chess::Board board{};
    try {
      board = chess::initial_board(opts.fen);
    } catch (const std::exception& ex) {
      throw std::runtime_error(std::string("Failed to load FEN: ") + ex.what());
    }
    engine.reset_history(board);

    const bool cand_white = (game_idx % 2 == 0);
    int plies_played = 0;
    const int max_plies = opts.max_full_moves * 2;

    while (plies_played < max_plies) {
      const bool cand_to_move = (board.side_to_move == chess::SideToMove::White)
                                    ? cand_white
                                    : !cand_white;
      if (cand_to_move) {
        chess::set_engine_params_for_mode(cand_params, eval_mode);
      } else {
        chess::set_engine_params_for_mode(base_params, eval_mode);
      }

      chess::SearchParameters params{};
      if (use_time) {
        params.depth = static_cast<int>(chess::MAX_PLY) - 1;
        params.limits = limits;
      } else {
        params.depth = opts.search_depth;
      }
      params.alpha = -chess::INF;
      params.beta = chess::INF;

      auto result = engine.search(board, params);
      const bool has_move =
          result.best_move.moving_pc != chess::OccupancyType::empty;
      if (!has_move) {
        break;
      }

      const bool irreversible = chess::move_is_irreversible(result.best_move);
      chess::make_move(board, result.best_move);
      engine.record_position(board.position_key, irreversible);
      ++plies_played;

      if (board.is_terminal()) {
        break;
      }
    }

    const double outcome = game_outcome(board);
    if (outcome > 0.5) {
      summary.wins += 1;
    } else if (outcome < 0.5) {
      summary.losses += 1;
    } else {
      summary.draws += 1;
    }
    summary.games += 1;

    if (show_progress) {
      std::cout << "\r[arena] game " << (game_idx + 1) << "/" << opts.arena_games
                << " W/L/D=" << summary.wins << "/" << summary.losses << "/"
                << summary.draws << std::flush;
    }
  }

  if (show_progress) {
    std::cout << "\n";
  }

  const int total = summary.wins + summary.losses + summary.draws;
  summary.score =
      (total > 0) ? (summary.wins + 0.5 * summary.draws) / total : 0.0;
  return summary;
}

chess::SearchLimits to_search_limits(const chess::TimeControlOptions& options) {
  chess::SearchLimits limits{};
  if (!options.enabled) {
    return limits;
  }
  limits.use_time = true;
  limits.per_move = options.per_move;
  limits.move_time_ms = options.move_time_ms;
  limits.white_time_ms = options.white_time_ms;
  limits.black_time_ms = options.black_time_ms;
  limits.white_increment_ms = options.white_increment_ms;
  limits.black_increment_ms = options.black_increment_ms;
  limits.moves_to_go = options.moves_to_go;
  return limits;
}

} // namespace

int main(int argc, char** argv) {
  chess::init_magic_bitboards();
  const auto cli = chess::parse_cli(argc, argv);
  chess::syzygy::init_from_env();
  if (cli.parse_error) {
    std::cerr << "Error: " << cli.message << "\n";
    return EXIT_FAILURE;
  }
  if (cli.show_help) {
    std::cout << cli.message << "\n";
    return EXIT_SUCCESS;
  }

  if (cli.options.show_version) {
    std::cout << chess::kEngineName << " version " << chess::kEngineVersion
              << "\n";
    if (cli.options.show_extended_version) {
      std::cout << "Optimizations:\n";
      for (const auto feature : chess::kOptimizationFeatures) {
        std::cout << " - " << feature << "\n";
      }
      if (chess::kCompiledWithNeon) {
        std::cout << " - Compiled with NEON eval_linear path" << "\n";
      }
    } else {
      std::cout << "Use -vv for details.\n";
    }
    return EXIT_SUCCESS;
  }

  chess::reset_engine_params();

  chess::EngineParams baseline_params = chess::default_engine_params();
  chess::EngineParams candidate_params = baseline_params;
  if (cli.options.params_override) {
    std::string error;
    if (!chess::load_engine_params_from_file(cli.options.params_path,
                                             candidate_params, error)) {
      std::cerr << "Failed to load params: " << error << "\n";
      return EXIT_FAILURE;
    }
  }

  const auto resolve_thread_count = [](int requested) -> int {
    if (requested <= 0) {
      const unsigned hw = std::thread::hardware_concurrency();
      if (hw == 0) {
        return 1;
      }
      return static_cast<int>(hw);
    }
    return std::max(requested, 1);
  };

  const int thread_count = resolve_thread_count(cli.options.thread_count);

  chess::Engine engine;
  engine.set_thread_count(thread_count);
  const chess::EvaluationMode eval_mode = cli.options.use_nnue
                                              ? chess::EvaluationMode::Stockfish
                                              : chess::EvaluationMode::Native;
  engine.set_evaluation_mode(eval_mode);
  if (eval_mode == chess::EvaluationMode::Stockfish) {
    engine.init_nnue();
  }
  chess::set_engine_params_for_mode(candidate_params, eval_mode);

  if (cli.options.arena_mode) {
    try {
      const auto summary =
          run_internal_arena(cli.options, baseline_params, candidate_params,
                             eval_mode, true, thread_count);
      std::cout << "{\"score\":" << summary.score << ","
                << "\"wins\":" << summary.wins << ","
                << "\"losses\":" << summary.losses << ","
                << "\"draws\":" << summary.draws << ","
                << "\"games\":" << summary.games << "}" << std::endl;
      return EXIT_SUCCESS;
    } catch (const std::exception& ex) {
      std::cerr << "Arena failed: " << ex.what() << "\n";
      return EXIT_FAILURE;
    }
  }

  if (cli.options.static_eval || cli.options.eval_breakdown) {
    chess::Board board{};
    try {
      board = chess::initial_board(cli.options.fen);
    } catch (const std::exception& ex) {
      std::cerr << "Failed to load FEN: " << ex.what() << "\n";
      return EXIT_FAILURE;
    }

    engine.reset_history(board);

#if SKAKS_ENABLE_HCE
    const chess::EvalVector eval_vec = chess::compute_eval_vector(board);
    const int raw_linear = chess::eval_linear(eval_vec, chess::phase_weights());
    const int white_eval = engine.evaluate(board, eval_mode, nullptr);
    const int stm_eval = (board.side_to_move == chess::SideToMove::White)
                             ? white_eval
                             : -white_eval;

    if (cli.options.eval_breakdown) {
      const double mg_ratio = static_cast<double>(eval_vec.mg_phase) /
                              static_cast<double>(chess::kPstPhaseMax);
      const double eg_ratio = 1.0 - mg_ratio;
      std::cout << "eval_terms {\"mg_phase\":" << eval_vec.mg_phase
                << ",\"eg_phase\":" << eval_vec.eg_phase
                << ",\"mg_ratio\":" << mg_ratio << ",\"eg_ratio\":" << eg_ratio
                << ",\"raw_linear\":" << raw_linear
                << ",\"static_eval_white\":" << white_eval
                << ",\"static_eval_stm\":" << stm_eval << ",\"term_names\":[";
      for (std::size_t i = 0; i < kTermNames.size(); ++i) {
        if (i > 0) {
          std::cout << ',';
        }
        std::cout << '\"' << kTermNames[i] << '\"';
      }
      std::cout << "],\"term_values\":[";
      for (std::size_t i = 0; i < static_cast<std::size_t>(chess::TermId::Count);
           ++i) {
        if (i > 0) {
          std::cout << ',';
        }
        std::cout << eval_vec.f[i];
      }
      std::cout << "]}" << "\n";
    }

    if (cli.options.static_eval) {
      std::cout << "static_eval_white " << white_eval << "\n";
      std::cout << "static_eval_stm " << stm_eval << "\n";
    }
#else
    if (cli.options.eval_breakdown) {
      std::cerr << "eval-breakdown requires SKAKS_ENABLE_HCE=ON" << "\n";
      return EXIT_FAILURE;
    }
    const int white_eval = engine.evaluate(board, eval_mode, nullptr);
    const int stm_eval = (board.side_to_move == chess::SideToMove::White)
                             ? white_eval
                             : -white_eval;
    if (cli.options.static_eval) {
      std::cout << "static_eval_white " << white_eval << "\n";
      std::cout << "static_eval_stm " << stm_eval << "\n";
    }
#endif
    return EXIT_SUCCESS;
  }

  chess::polyglot::Book opening_book;
  bool opening_book_ready = false;
  std::filesystem::path opening_book_path;
  const bool use_weighted_book = true;
  if (cli.options.polyglot) {
    std::optional<std::filesystem::path> override_path;
    if (cli.options.polyglot_book_override) {
      override_path = cli.options.polyglot_book_path;
    }
    std::vector<std::filesystem::path> attempted_paths;
    auto book_path = chess::polyglot::resolve_book_path(
        cli.options.executable_path, override_path, attempted_paths);
    // A GUI may launch a standalone binary outside the installation tree.
    // Only an explicitly requested book is mandatory for UCI startup.
    if (!book_path && (!cli.options.use_uci || cli.options.polyglot_required ||
                       std::getenv("SKAKS_POLYGLOT_BOOK"))) {
      std::cerr << "Failed to locate Polyglot book.\n";
      if (!attempted_paths.empty()) {
        std::cerr << "Checked paths:\n";
        for (const auto& candidate : attempted_paths) {
          std::cerr << "  - " << candidate << "\n";
        }
      }
      return EXIT_FAILURE;
    }
    if (book_path) {
      const bool loaded =
          chess::polyglot::load_book(book_path->string(), opening_book);
      if (!loaded) {
        std::cerr << "Failed to load Polyglot book from " << book_path->string()
                  << "\n";
        return EXIT_FAILURE;
      }
      opening_book_ready = true;
      opening_book_path = *book_path;
      if (!cli.options.use_uci) {
        std::cout << "Polyglot book loaded from " << opening_book_path.string()
                  << "\n";
      }
    }
  }

  if (cli.options.perf_mode) {
    return run_perf_mode(engine, cli.options);
  }

  if (cli.options.best_move) {
    chess::Board board{};
    try {
      board = chess::initial_board(cli.options.fen);
    } catch (const std::exception& ex) {
      std::cerr << "Failed to load FEN: " << ex.what() << "\n";
      return EXIT_FAILURE;
    }
    engine.reset_history(board);

    auto move_to_uci = [](const chess::Move& move) -> std::string {
      if (move.moving_pc == chess::OccupancyType::empty) {
        return "0000";
      }
      std::string result = chess::square_to_string(move.from);
      result += chess::square_to_string(move.to);
      const auto promo = move.promo_pc;
      char promo_char = '\0';
      switch (promo) {
      case chess::OccupancyType::wQ:
      case chess::OccupancyType::bQ:
        promo_char = 'q';
        break;
      case chess::OccupancyType::wR:
      case chess::OccupancyType::bR:
        promo_char = 'r';
        break;
      case chess::OccupancyType::wB:
      case chess::OccupancyType::bB:
        promo_char = 'b';
        break;
      case chess::OccupancyType::wN:
      case chess::OccupancyType::bN:
        promo_char = 'n';
        break;
      default:
        break;
      }
      if (promo_char != '\0') {
        result.push_back(promo_char);
      }
      return result;
    };

    auto emit_move_and_exit = [&](const std::optional<chess::Move>& move,
                                  bool move_from_book_flag) -> int {
      uint16_t legal_count = 0;
      auto legal_moves =
          chess::generate_legal_moves(board, board.side_to_move, legal_count);

      const auto encode_move_if_present = [](const chess::Move& mv) {
        if (mv.moving_pc == chess::OccupancyType::empty) {
          return uint32_t{0};
        }
        return chess::encode_move(mv.from, mv.to, mv.moving_pc, mv.captured_pc,
                                  mv.promo_pc, mv.flags);
      };

      if (move) {
        const uint32_t encoded_best = encode_move_if_present(*move);
        bool found = false;
        for (uint16_t idx = 0; idx < legal_count; ++idx) {
          if (legal_moves[idx] == encoded_best) {
            found = true;
            break;
          }
        }
        if (!found) {
          std::cerr << "Best move is illegal for provided FEN." << std::endl;
          return EXIT_FAILURE;
        }
      } else if (legal_count > 0) {
        std::cerr << "Engine did not find a move despite legal options."
                  << std::endl;
        return EXIT_FAILURE;
      }

      const std::string output = move ? move_to_uci(*move) : std::string("0000");
      std::cout << output << "\n";
      if (move && move_from_book_flag && !suppress_info_strings()) {
        std::cout << "info string move sourced from polyglot book" << std::endl;
      }
      return EXIT_SUCCESS;
    };

    std::optional<chess::Move> best_move;
    bool move_from_book = false;
    if (opening_book_ready) {
      auto encoded_book_move = chess::polyglot::choose_move(
          opening_book, board, use_weighted_book,
          static_cast<uint64_t>(
              std::chrono::steady_clock::now().time_since_epoch().count()));
      if (encoded_book_move) {
        best_move = chess::decode_move(*encoded_book_move);
        move_from_book = true;
      }
    }

    if (best_move) {
      return emit_move_and_exit(best_move, move_from_book);
    }

    chess::SearchParameters params{};
    if (cli.options.time_control.enabled) {
      params.depth = static_cast<int>(chess::MAX_PLY) - 1;
      params.limits = to_search_limits(cli.options.time_control);
    } else {
      params.depth = cli.options.search_depth;
    }
    params.alpha = -chess::INF;
    params.beta = chess::INF;

    const chess::SearchResult search_result = engine.search(board, params);
    if (search_result.best_move.moving_pc == chess::OccupancyType::empty) {
      return emit_move_and_exit(std::nullopt, false);
    }

    return emit_move_and_exit(search_result.best_move, false);
  }

  if (cli.options.use_uci) {
    std::cout << chess::kEngineName << ' ' << chess::kEngineVersion << " ("
              << compile_month_year() << ") G Portella" << '\n';
    std::optional<chess::UciPolyglotContext> ctx;
    if (opening_book_ready) {
      ctx = chess::UciPolyglotContext{&opening_book, opening_book_path,
                                      use_weighted_book};
    }
    chess::run_uci_loop(engine, cli.options.search_depth, ctx);
    return EXIT_SUCCESS;
  }

  chess::Board board{};
  try {
    board = chess::initial_board(cli.options.fen);
  } catch (const std::exception& ex) {
    std::cerr
        << "Failed to load FEN: " << ex.what()
        << "\nHint: pass custom positions with --fen \"<fen>\" or -f \"<fen>\"."
        << std::endl;
    return EXIT_FAILURE;
  }
  engine.reset_history(board);

  const bool profile =
      (std::getenv("SKAKS_PROFILE") != nullptr) || cli.options.enable_profile;
  std::chrono::steady_clock::time_point total_start{};
  if (profile) {
    total_start = std::chrono::steady_clock::now();
  }

  if (cli.options.only_fen) {
    std::cout << chess::board_to_fen(board) << "\n";
    std::cout.flush();
  } else {
    std::cout << "Board of color to move: " << board.side_to_move << "\n";
    chess::terminal_board_print(board);
  }
  if (chess::search_stats_enabled()) {
    chess::reset_search_stats();
  }
  int move_number = 1;
  const int max_full_moves = cli.options.max_full_moves;
  bool move_limit_reached = false;
  bool result_announced = false;

  struct SelfPlayStats {
    std::uint64_t nodes = 0;
    std::uint64_t elapsed_ms = 0;
    std::uint64_t total_depth = 0;
    std::uint64_t total_seldepth = 0;
    int max_depth = 0;
    int max_seldepth = 0;
    int searches = 0;
    int book_moves = 0;
  } selfplay_stats;

  while (true) {
    std::chrono::steady_clock::time_point move_start{};
    if (profile) {
      move_start = std::chrono::steady_clock::now();
    }
    const int current_full_move = (move_number / 2) + 1;
    if (!cli.options.only_fen) {
      std::cout << "Move: " << current_full_move << " Ply: " << move_number
                << ", " << board.side_to_move << " to move.\n";
    }
    std::optional<chess::Move> move_to_play;
    std::optional<chess::SearchResult> search_result;
    bool move_from_book = false;

    if (opening_book_ready) {
      auto encoded_book_move = chess::polyglot::choose_move(
          opening_book, board, use_weighted_book,
          static_cast<uint64_t>(
              std::chrono::steady_clock::now().time_since_epoch().count()));
      if (encoded_book_move) {
        move_to_play = chess::decode_move(*encoded_book_move);
        move_from_book = true;
        if (!cli.options.only_fen) {
          std::cout << "Book move selected from " << opening_book_path.string()
                    << "\n";
        }
      }
    }

    if (!move_to_play) {
      chess::SearchParameters params{};
      if (cli.options.time_control.enabled) {
        params.depth = static_cast<int>(chess::MAX_PLY) - 1;
        params.limits = to_search_limits(cli.options.time_control);
      } else {
        params.depth = cli.options.search_depth;
      }
      params.alpha = -10000;
      params.beta = 10000;

      auto result = engine.search(board, params);
      move_to_play = result.best_move;
      search_result = result;
      selfplay_stats.nodes += result.nodes;
      selfplay_stats.elapsed_ms += result.elapsed_ms;
      selfplay_stats.total_depth +=
          static_cast<std::uint64_t>(std::max(result.searched_depth, 0));
      selfplay_stats.total_seldepth +=
          static_cast<std::uint64_t>(std::max(result.selective_depth, 0));
      selfplay_stats.max_depth =
          std::max(selfplay_stats.max_depth, result.searched_depth);
      selfplay_stats.max_seldepth =
          std::max(selfplay_stats.max_seldepth, result.selective_depth);
      selfplay_stats.searches += 1;
    }

    if (profile && !cli.options.only_fen && search_result) {
      const auto move_end = std::chrono::steady_clock::now();
      const auto elapsed = std::chrono::duration_cast<std::chrono::milliseconds>(
          move_end - move_start);
      std::cout << "[timing] search_ms=" << elapsed.count() << "\n";
    }

    if (!cli.options.only_fen) {
      if (search_result) {
        std::cout << "Best move score: " << search_result->score << "\n";
      } else if (move_from_book) {
        std::cout << "Best move score: (book)\n";
      }
    }

    const bool has_move =
        move_to_play && move_to_play->moving_pc != chess::OccupancyType::empty;
    const auto outcome = search_result
                             ? search_result->outcome
                             : chess::SearchResult::Outcome::InProgress;
    if (!has_move) {
      if (!cli.options.only_fen) {
        const bool side_in_check = chess::is_check(board, board.side_to_move);
        if (side_in_check) {
          const auto winner = chess::flip_side(board.side_to_move);
          std::cout << "Checkmate! " << chess::to_string(winner) << " wins.\n";
        } else {
          std::cout << "Stalemate.\n";
        }
      }
      result_announced = true;
      break;
    }
    if (!cli.options.only_fen &&
        outcome != chess::SearchResult::Outcome::InProgress) {
      switch (outcome) {
      case chess::SearchResult::Outcome::Mate:
        std::cout << "(search) Mate sequence detected.\n";
        break;
      case chess::SearchResult::Outcome::DrawByRepetition:
        std::cout << "(search) Draw by repetition forecast.\n";
        break;
      case chess::SearchResult::Outcome::DrawByStalemate:
        std::cout << "(search) Stalemate forecast.\n";
        break;
      case chess::SearchResult::Outcome::InProgress:
        break;
      }
    }

    if (!cli.options.only_fen) {
      if (move_to_play) {
        std::cout << "Best move from "
                  << chess::square_to_string(move_to_play->from) << " to "
                  << chess::square_to_string(move_to_play->to);
        if (move_from_book) {
          std::cout << " (book)";
          selfplay_stats.book_moves += 1;
        }
        std::cout << "\n";
      }
    }
    const bool irreversible = chess::move_is_irreversible(*move_to_play);
    chess::make_move(board, *move_to_play);
    engine.record_position(board.position_key, irreversible);
    if (cli.options.only_fen) {
      std::cout << chess::board_to_fen(board) << "\n";
      std::cout.flush();
    } else {
      chess::terminal_board_print(board);
      std::cout << "FEN: " << chess::board_to_fen(board) << "\n\n";
    }
    move_number++;

    const bool limit_hit = ((move_number / 2) + 1 > max_full_moves);
    if (limit_hit || board.is_terminal()) {
      move_limit_reached = limit_hit;
      break;
    }
  }
  if (!cli.options.only_fen && !result_announced) {
    const bool king_was_captured =
        board.king_captured != chess::PieceColor::None;
    const bool has_moves = chess::has_legal_moves(board, board.side_to_move);
    const bool terminal_position =
        king_was_captured || !has_moves || board.is_terminal();

    if (terminal_position) {
      std::cout << "Game over detected.\n";
      if (king_was_captured) {
        if (board.king_captured == chess::PieceColor::White) {
          std::cout << "Black wins!\n";
        } else {
          std::cout << "White wins!\n";
        }
      } else if (!has_moves && chess::is_check(board, board.side_to_move)) {
        const auto winner = chess::flip_side(board.side_to_move);
        std::cout << "Checkmate! " << chess::to_string(winner) << " wins.\n";
      } else {
        std::cout << "Stalemate.\n";
      }
      result_announced = true;
    } else if (move_limit_reached) {
      std::cout << "Move limit reached. Draw!\n";
      result_announced = true;
    }
  }

  if (profile && !cli.options.only_fen) {
    const auto total_end = std::chrono::steady_clock::now();
    const auto elapsed = std::chrono::duration_cast<std::chrono::milliseconds>(
        total_end - total_start);
    std::cout << "[timing] total_ms=" << elapsed.count() << "\n";
  }

  if (!cli.options.only_fen) {
    const std::uint64_t total_nodes = selfplay_stats.nodes;
    const std::uint64_t total_ms =
        std::max<std::uint64_t>(1, selfplay_stats.elapsed_ms);
    const std::uint64_t nps = (total_nodes * 1000ULL) / total_ms;
    const int plies_played = std::max(0, move_number - 1);
    const std::uint64_t avg_nodes_per_ply =
        plies_played > 0 ? total_nodes / static_cast<std::uint64_t>(plies_played)
                         : 0;
    const std::uint64_t avg_ms_per_ply =
        plies_played > 0 ? total_ms / static_cast<std::uint64_t>(plies_played)
                         : 0;
    const std::uint64_t avg_depth =
        selfplay_stats.searches > 0
            ? selfplay_stats.total_depth /
                  static_cast<std::uint64_t>(selfplay_stats.searches)
            : 0;
    const std::uint64_t avg_seldepth =
        selfplay_stats.searches > 0
            ? selfplay_stats.total_seldepth /
                  static_cast<std::uint64_t>(selfplay_stats.searches)
            : 0;
    std::cout << "[selfplay] plies=" << plies_played
              << " searches=" << selfplay_stats.searches
              << " book_moves=" << selfplay_stats.book_moves
              << " nodes=" << total_nodes << " ms=" << total_ms << " nps=" << nps
              << " avg_nodes/ply=" << avg_nodes_per_ply
              << " avg_ms/ply=" << avg_ms_per_ply << " avg_depth=" << avg_depth
              << " avg_seldepth=" << avg_seldepth
              << " max_depth=" << selfplay_stats.max_depth
              << " max_seldepth=" << selfplay_stats.max_seldepth << "\n";
    if (chess::search_stats_enabled()) {
      const auto& stats = chess::search_stats();
      const std::uint64_t eval_calls =
          stats.eval_calls.load(std::memory_order_relaxed);
      const std::uint64_t eval_ns =
          stats.eval_time_ns.load(std::memory_order_relaxed);
      const std::uint64_t movegen_calls =
          stats.movegen_calls.load(std::memory_order_relaxed);
      const std::uint64_t movegen_ns =
          stats.movegen_time_ns.load(std::memory_order_relaxed);
      const std::uint64_t tt_probes =
          stats.tt_probes.load(std::memory_order_relaxed);
      const std::uint64_t tt_hits =
          stats.tt_hits.load(std::memory_order_relaxed);
      const std::uint64_t tt_cutoffs =
          stats.tt_cutoffs.load(std::memory_order_relaxed);
      const std::uint64_t tt_probe_ns =
          stats.tt_probe_time_ns.load(std::memory_order_relaxed);
      const double eval_ms = static_cast<double>(eval_ns) / 1e6;
      const double movegen_ms = static_cast<double>(movegen_ns) / 1e6;
      const double tt_probe_ms = static_cast<double>(tt_probe_ns) / 1e6;
      const double avg_eval_us = eval_calls > 0
                                     ? static_cast<double>(eval_ns) / 1e3 /
                                           static_cast<double>(eval_calls)
                                     : 0.0;
      const double avg_movegen_us = movegen_calls > 0
                                        ? static_cast<double>(movegen_ns) / 1e3 /
                                              static_cast<double>(movegen_calls)
                                        : 0.0;
      const double tt_hit_rate = tt_probes > 0
                                     ? (100.0 * static_cast<double>(tt_hits) /
                                        static_cast<double>(tt_probes))
                                     : 0.0;
      std::cout << "[selfplay-prof] eval_calls=" << eval_calls
                << " eval_ms=" << static_cast<std::uint64_t>(eval_ms)
                << " avg_eval_us=" << avg_eval_us
                << " movegen_calls=" << movegen_calls
                << " movegen_ms=" << static_cast<std::uint64_t>(movegen_ms)
                << " avg_movegen_us=" << avg_movegen_us
                << " tt_probes=" << tt_probes << " tt_hits=" << tt_hits
                << " tt_hit_rate=" << tt_hit_rate << " tt_cutoffs=" << tt_cutoffs
                << " tt_probe_ms=" << static_cast<std::uint64_t>(tt_probe_ms)
                << "\n";
    }
  }

  return 0;
}
