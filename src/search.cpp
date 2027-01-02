#include "chess/search_trace.hpp"
#include "chess/search.hpp"
#include "chess/aspiration_window.hpp"
#include "chess/search_policy.hpp"

#include "chess/board_arithmetic.hpp"
#include "chess/complexity.hpp"
#include "chess/exchange.hpp"
#include "chess/move_ordering.hpp"
#include "chess/move_picker.hpp"
#include "chess/moves.hpp"
#include "chess/nnue_sf.hpp"
#include "chess/piece_values.hpp"
#include "chess/quiescence.hpp"
#include "chess/score.hpp"
#if SKAKS_ENABLE_HCE
#include "chess/scoring_rules.hpp"
#endif
#include "chess/search_detail.hpp"
#include "chess/search_params.hpp"
#include "chess/search_stats.hpp"
#include "chess/syzygy.hpp"
#include "chess/time_manager.hpp"
#include "chess/types_io.hpp"

#include <algorithm>
#include <array>
#include <atomic>
#include <chrono>
#include <cmath>
#include <condition_variable>
#include <cstdlib>
#include <functional>
#include <iostream>
#include <memory>
#include <mutex>
#include <optional>
#include <thread>
#include <utility>
#include <vector>

#if defined(__APPLE__) || defined(__linux__)
#define CHESS_USE_POSIX_THREADS 1
#include <pthread.h>
#else
#define CHESS_USE_POSIX_THREADS 0
#endif

// Persistent Lazy SMP workers search private copies of the root. Only the
// coordinator controls time and reports the PV. The shared TT transfers
// bounds and move hints between searches without synchronizing each node.

namespace chess {

namespace {

namespace policy = search_policy;
constexpr int kCorrectionClamp = 1024;
constexpr int kCorrectionUpdateClamp = 256;
constexpr int kCorrectionScale = 8;

struct LazySmpThread;

#if CHESS_USE_POSIX_THREADS
constexpr std::size_t kLazyWorkerStackSize = 16 * 1024 * 1024;
#endif

bool experiment_enabled(const char* name, bool default_enabled = false) {
  const char* value = std::getenv(name);
  return value ? value[0] == '1' && value[1] == '\0' : default_enabled;
}

struct SearchScratch {
  bool protect_pv = experiment_enabled("SKAKS_TT_PV", true);
  bool cutoff_only = experiment_enabled("SKAKS_TT_CUTOFF_ONLY", true);
  bool stable_retry = experiment_enabled("SKAKS_STABLE_RETRY", true);
  bool retrying = false;

  TTScorePolicy tt_policy(bool is_pv) const {
    if (protect_pv && is_pv) {
      return TTScorePolicy::MoveOnly;
    }
    return cutoff_only || retrying ? TTScorePolicy::CutoffOnly
                                   : TTScorePolicy::Tighten;
  }

  MoveHistory* history = nullptr;
  KillerTable* killers = nullptr;
  TranspositionTable* tt = nullptr;
  MoveOrderingTables* ordering = nullptr;
  NnueAdapter* nnue_adapter = nullptr;
  TimeManager* time_manager = nullptr;
  std::uint64_t root_best_nodes = 0;
  bool root_lmr = false;
  std::uint64_t node_limit = 0;
  bool use_nodes = false;
  int max_ply = 0;
  std::atomic<bool>* abort_requested = nullptr;
  LazySmpThread* thread = nullptr;
  struct EvalCorrectionHistory* corr = nullptr;
};

inline bool should_abort_due_to_time(SearchScratch& scratch,
                                     std::uint64_t nodes, bool poll_clock) {
  if (scratch.use_nodes && scratch.node_limit > 0 &&
      nodes >= scratch.node_limit) {
    if (scratch.abort_requested) {
      scratch.abort_requested->store(true, std::memory_order_relaxed);
    }
    return true;
  }
  if (scratch.abort_requested &&
      scratch.abort_requested->load(std::memory_order_relaxed)) {
    return true;
  }
  if (!poll_clock || !scratch.time_manager || !scratch.time_manager->enabled()) {
    return false;
  }
  if (scratch.time_manager->hard_limit_reached()) {
    if (scratch.abort_requested) {
      scratch.abort_requested->store(true, std::memory_order_relaxed);
    }
    return true;
  }
  return false;
}

std::optional<int> search_quiescence(
    Board& board, int alpha, int beta, SideToMove stm,
    const EvaluatorFn& evaluator, SearchScratch& scratch, std::uint64_t& nodes,
    TranspositionTable* tt, int ply, bool is_pv,
    std::optional<int> raw_eval = std::nullopt,
    const TranspositionEntry* entry_tt = nullptr) {
  QuiescenceBudget budget{};
  budget.entry_tt = entry_tt;
  budget.tt_policy = scratch.tt_policy(is_pv);
  budget.node_limit = scratch.use_nodes ? scratch.node_limit : 0;
  budget.context = &scratch;
  budget.stop_requested = [](void* context, std::uint64_t current_nodes) {
    return should_abort_due_to_time(*static_cast<SearchScratch*>(context),
                                    current_nodes, true);
  };
  const auto score = search_detail::quiescence_negamax(
      board, alpha, beta, stm, evaluator, scratch.nnue_adapter, nodes, budget,
      tt, ply, &scratch.max_ply, raw_eval);
  if (!score && budget.node_limit > 0 && nodes >= budget.node_limit &&
      scratch.abort_requested) {
    scratch.abort_requested->store(true, std::memory_order_relaxed);
  }
  return score;
}

struct EvalCorrectionHistory {
  static constexpr std::size_t kCorrTableSize = 1 << 14;
  std::array<std::array<int, kCorrTableSize>, 2> pawn_corr{};
  std::array<std::array<int, kCorrTableSize>, 2> nonpawn_corr{};
  std::array<std::array<int, 64>, 2> cont_corr{};
};

inline std::size_t corr_index(std::uint64_t key) {
  return static_cast<std::size_t>(key) &
         (EvalCorrectionHistory::kCorrTableSize - 1);
}

inline std::uint64_t pawn_key(const Board& board) {
  const Bitboard wp = board.pieces_bb[static_cast<std::size_t>(Piece::wP)];
  const Bitboard bp = board.pieces_bb[static_cast<std::size_t>(Piece::bP)];
  const std::uint64_t key =
      static_cast<std::uint64_t>(wp) ^ (static_cast<std::uint64_t>(bp) << 1);
  return key ^ (key >> 32);
}

inline std::uint64_t nonpawn_key(const Board& board) {
  const Bitboard wp = board.pieces_bb[static_cast<std::size_t>(Piece::wP)];
  const Bitboard bp = board.pieces_bb[static_cast<std::size_t>(Piece::bP)];
  const Bitboard occ = board.occupancy[to_index(PieceColor::Both)];
  const std::uint64_t key = static_cast<std::uint64_t>(occ ^ wp ^ bp);
  return key ^ (key >> 32);
}

inline int correction_delta(SearchScratch& scratch, SideToMove stm,
                            const Move* parent_move, std::uint64_t pkey,
                            std::uint64_t npkey) {
  if (!scratch.corr) {
    return 0;
  }
  const std::size_t side = to_index(stm);
  const std::size_t pidx = corr_index(pkey);
  const std::size_t nidx = corr_index(npkey);
  int corr = scratch.corr->pawn_corr[side][pidx] +
             scratch.corr->nonpawn_corr[side][nidx];
  if (parent_move && parent_move->moving_pc != OccupancyType::empty) {
    const std::size_t idx = static_cast<std::size_t>(parent_move->to);
    corr += scratch.corr->cont_corr[side][idx];
  }
  return corr / kCorrectionScale;
}

inline void update_correction_history(SearchScratch& scratch, SideToMove stm,
                                      const Move* parent_move,
                                      std::uint64_t pkey, std::uint64_t npkey,
                                      int depth, int diff) {
  if (!scratch.corr) {
    return;
  }
  const std::size_t side = to_index(stm);
  const std::size_t pidx = corr_index(pkey);
  const std::size_t nidx = corr_index(npkey);
  const int delta = std::clamp(diff * depth / 16, -kCorrectionUpdateClamp,
                               kCorrectionUpdateClamp);
  scratch.corr->pawn_corr[side][pidx] =
      std::clamp(scratch.corr->pawn_corr[side][pidx] + delta, -kCorrectionClamp,
                 kCorrectionClamp);
  scratch.corr->nonpawn_corr[side][nidx] =
      std::clamp(scratch.corr->nonpawn_corr[side][nidx] + delta,
                 -kCorrectionClamp, kCorrectionClamp);
  if (parent_move && parent_move->moving_pc != OccupancyType::empty) {
    const std::size_t idx = static_cast<std::size_t>(parent_move->to);
    scratch.corr->cont_corr[side][idx] =
        std::clamp(scratch.corr->cont_corr[side][idx] + delta, -kCorrectionClamp,
                   kCorrectionClamp);
  }
}

// Each evaluation is relative to the side to move at that ancestor.
// Improving compares positions two plies apart. A null move resets the chain.
struct AncestorEvaluations {
  std::optional<int> parent;
  std::optional<int> grandparent;
};

struct LazySmpContext {
  std::mutex mutex;
  std::condition_variable start, idle;
  std::function<void(LazySmpThread&)> job;
  std::size_t helpers = 0;
  std::size_t remaining = 0;
  std::uint64_t generation = 0;
  bool shutdown = false;
  std::atomic<bool> stop_helpers{false};
  std::atomic<std::uint64_t> helper_nodes{0};

  // Publish one immutable job per generation. A fast helper cannot claim
  // a second worker's slot, even if it finishes before that worker wakes.
  void launch(std::function<void(LazySmpThread&)> next) {
    {
      std::lock_guard lock(mutex);
      stop_helpers.store(false, std::memory_order_relaxed);
      helper_nodes.store(0, std::memory_order_relaxed);
      job = std::move(next);
      remaining = helpers;
      ++generation;
    }
    start.notify_all();
  }

  void finish() {
    stop_helpers.store(true, std::memory_order_relaxed);
    std::unique_lock lock(mutex);
    idle.wait(lock, [&] { return remaining == 0; });
    job = {};
  }

  void stop() {
    std::lock_guard lock(mutex);
    shutdown = true;
    start.notify_all();
  }
};

// owned by each worker thread
struct LazySmpThread {
  LazySmpContext* context = nullptr;
  std::unique_ptr<NnueAdapter> nnue_adapter = nullptr;
  std::unique_ptr<EvalCorrectionHistory> corr = nullptr;
  std::unique_ptr<MoveOrderingTables> ordering = std::make_unique<MoveOrderingTables>();
  int id = 0;
};

thread_local LazySmpThread* tls_lazy_thread = nullptr;

void lazy_worker_loop(LazySmpThread& thread) {
  tls_lazy_thread = &thread;
  auto& ctx = *thread.context;
  std::uint64_t seen = 0;
  std::unique_lock lock(ctx.mutex);
  for (;;) {
    ctx.start.wait(lock, [&] { return ctx.shutdown || seen != ctx.generation; });
    if (ctx.shutdown) {
      break;
    }
    seen = ctx.generation;
    lock.unlock();
    ctx.job(thread);
    lock.lock();
    if (--ctx.remaining == 0) {
      ctx.idle.notify_one();
    }
  }
  tls_lazy_thread = nullptr;
}

#if CHESS_USE_POSIX_THREADS
void* lazy_worker_entry(void* thread) {
  lazy_worker_loop(*static_cast<LazySmpThread*>(thread));
  return nullptr;
}
#endif

inline void store_killer_move(SearchScratch& scratch, int ply,
                              const Move& move) {
  if (scratch.killers == nullptr || ply < 0 || ply >= MAX_PLY) {
    return;
  }
  const bool quiet = (move.captured_pc == OccupancyType::empty) &&
                     (move.promo_pc == OccupancyType::empty);
  if (!quiet) {
    return;
  }

  const uint32_t code = encode_move(move.from, move.to, move.moving_pc,
                                    move.captured_pc, move.promo_pc, move.flags);

  auto& primary = scratch.killers->primary[static_cast<std::size_t>(ply)];
  auto& secondary = scratch.killers->secondary[static_cast<std::size_t>(ply)];

  if (primary == code) {
    return;
  }
  if (secondary == code) {
    std::swap(primary, secondary);
    return;
  }
  secondary = primary;
  primary = code;
}

// Keep borrowed worker tables alive across moves. Standalone searches own
// the same resources for the duration of a single call.
struct SearchStorage {
  KillerTable killers{};
  std::atomic<bool> abort_requested{false};
  SearchScratch scratch{};
  std::unique_ptr<NnueAdapter> nnue_adapter_owner;
  std::unique_ptr<EvalCorrectionHistory> corr_owner;
  std::unique_ptr<MoveOrderingTables> local_ordering;

  SearchStorage(Board& board, const SearchParameters& params,
                MoveHistory* history, TranspositionTable* tt) {
    scratch.history = history;
    scratch.killers = &killers;
    scratch.tt = tt;
    scratch.time_manager = params.time_manager;
    scratch.use_nodes = params.limits.use_nodes && params.limits.node_limit > 0;
    scratch.node_limit = params.limits.node_limit;
    scratch.abort_requested = params.abort_flag ? params.abort_flag : &abort_requested;
    scratch.thread = tls_lazy_thread;
    if (scratch.thread) {
      scratch.nnue_adapter = scratch.thread->nnue_adapter.get();
      scratch.ordering = scratch.thread->ordering.get();
      scratch.ordering->age();
      scratch.corr = scratch.thread->corr.get();
      if (!scratch.corr) {
        corr_owner = std::make_unique<EvalCorrectionHistory>();
        scratch.corr = corr_owner.get();
      }
    } else {
      local_ordering = std::make_unique<MoveOrderingTables>();
      scratch.ordering = local_ordering.get();
      nnue_adapter_owner = std::make_unique<NnueAdapter>(board);
      scratch.nnue_adapter = nnue_adapter_owner.get();
      corr_owner = std::make_unique<EvalCorrectionHistory>();
      scratch.corr = corr_owner.get();
    }
  }
};

struct RootMoves {
  MoveList moves;
  MoveList excluded{};
  uint16_t count = 0;
  std::size_t fixed = 0;
  int available = 0;
  uint32_t fallback = 0;
};

// Resolve terminal positions before launching any helper. Only permanent
// exclusions apply to the fallback, even if a later MultiPV line aborts.
std::optional<SearchResult> prepare_root(
    Board& board, SideToMove stm, const SearchParameters& params,
    const MoveHistory* history, int start_ply, int repetition_start,
    int helper, RootMoves& root) {
  if (history) {
    const int repeat_begin = std::max(0, std::min(repetition_start, start_ply));
    int repeats = 0;
    for (int idx = repeat_begin; idx < start_ply; ++idx) {
      if (history->key_history[static_cast<std::size_t>(idx)] ==
          board.position_key) {
        ++repeats;
      }
    }
    if (repeats >= 2) {
      SearchResult draw{};
      draw.score = 0;
      draw.best_move = Move{};
      draw.outcome = SearchResult::Outcome::DrawByRepetition;
      draw.nodes = 0;
      draw.elapsed_ms = 0;
      return draw;
    }
  }

  if (!helper && params.root_excluded_count == 0 && params.pv_count == 1) {
    auto tb = syzygy::probe_root_dtz(board);
    if ((!tb.available || !tb.best_move) && syzygy::available()) {
      tb = syzygy::probe_root_wdl(board);
    }
    if (tb.available && tb.best_move) {
      SearchResult tb_result{};
      tb_result.best_move = *tb.best_move;
      tb_result.outcome = SearchResult::Outcome::InProgress;
      tb_result.pv_length = 1;
      tb_result.principal_variation.push_back(*tb.best_move);
      tb_result.score = orient_score(stm, tb.score);
      tb_result.from_syzygy = true;
      return tb_result;
    }
  }

  root.count = generate_legal_moves(board, stm, root.moves);
  if (!root.count) {
    const bool side_in_check = is_check(board, stm);
    SearchResult terminal{};
    terminal.best_move = Move{};
    terminal.nodes = 0;
    terminal.elapsed_ms = 0;
    if (side_in_check) {
      const int mate_score = normalize_mate_score(
          (stm == SideToMove::White) ? -MATE_VALUE : MATE_VALUE, start_ply);
      terminal.score = mate_score;
      terminal.outcome = SearchResult::Outcome::Mate;
    } else {
      terminal.score = 0;
      terminal.outcome = SearchResult::Outcome::DrawByStalemate;
    }
    return terminal;
  }
  if (params.root_excluded_moves && params.root_excluded_count > 0) {
    root.fixed = std::min<std::size_t>(params.root_excluded_count, root.excluded.size());
    std::copy_n(params.root_excluded_moves, root.fixed, root.excluded.begin());
  }
  const auto end = root.excluded.begin() + root.fixed;
  for (auto move : std::span(root.moves).first(root.count)) {
    if (std::find(root.excluded.begin(), end, move) != end) continue;
    if (!root.available) root.fallback = move;
    ++root.available;
  }
  if (!root.available) return SearchResult{};
  return std::nullopt;
}

// One instance per worker and root search. Only PV nodes construct a line.
// Non-PV calls return a bound in the side-to-move frame and allocate no PV.
class Nova {
  static constexpr int limit = policy::max_height;
  Board& board;
  SearchScratch& s;
  const EvaluatorFn& evaluate;
  std::uint64_t& nodes;
  const int base;
  int root_depth = 0;
  int width = search_params().aspiration_window_initial;
  double best_move_share = 0.0;
  std::array<std::vector<Move>, limit + 1> line;
  std::span<const uint32_t> excluded;
  std::optional<Move> previous_root;
  bool stopped = false;
  SearchResult::Outcome outcome = SearchResult::Outcome::InProgress;

  bool repeated(int ply, int start) {
    auto* h = s.history;
    if (!h || ply >= MAX_PLY) return false;
    h->key_history[to_index(ply)] = board.position_key;
    // Both sides must move out and back. Null moves reset start, so an
    // actual threefold needs at least eight reversible plies.
    if (ply - start < 8) return false;
    for (int i = ply - 4, count = 0; i >= start; i -= 2) {
      if (h->key_history[to_index(i)] == board.position_key && ++count == 2)
        return true;
    }
    return false;
  }

  // Bounds at entry, before move scores start raising alpha.
  struct Node {
    int depth, alpha, beta;
    int height, ply;
    SideToMove stm;
  };

  static bool probe_table(TranspositionTable* tt, std::uint64_t key,
                          TranspositionEntry& entry, SearchStats* stats) {
    const auto t0 = stats ? std::chrono::steady_clock::now()
                          : std::chrono::steady_clock::time_point{};
    const bool hit = tt && tt->probe(key, entry);
    if (stats && tt) {
      const auto elapsed = std::chrono::steady_clock::now() - t0;
      const auto ns = std::chrono::duration_cast<std::chrono::nanoseconds>(elapsed);
      stats->tt_probe_time_ns.fetch_add(static_cast<std::uint64_t>(ns.count()),
                                        std::memory_order_relaxed);
      stats->tt_probes.fetch_add(1, std::memory_order_relaxed);
      if (hit) stats->tt_hits.fetch_add(1, std::memory_order_relaxed);
    }
    return hit;
  }

  // Called only at unrestricted scout nodes outside check. A missing result
  // means that the caller must continue searching legal moves.
  std::optional<int> prune_static(const Node& node, int eval, int raw_eval,
                                  bool improving, const Move* parent,
                                  const Move* hint, const TranspositionEntry& entry,
                                  SearchStats* stats) {
    const auto& [depth, alpha, beta, height, ply, stm] = node;
    // Use a compatible search bound only for pruning. Correction learning
    // and the comparison with the grandparent require the original estimate.
    int estimate = eval;
    if (entry.depth > 0) {
      const auto flag = orient_tt_flag(stm, entry.flag);
      const int score = orient_score(stm, TranspositionTable::decode_score(entry.score, ply));
      if (!is_mate_score(score) &&
          (flag == TranspositionFlag::Exact ||
           (flag == TranspositionFlag::LowerBound && score > estimate) ||
           (flag == TranspositionFlag::UpperBound && score < estimate)))
        estimate = score;
    }
    if (policy::reverse_futility(depth, estimate, beta, improving)) {
      if (stats) stats->rfp_cutoffs.fetch_add(1, std::memory_order_relaxed);
      return search_detail::has_move_outside_check(board, stm)
                 ? policy::reverse_futility_score(estimate, beta)
                 : 0;
    }
    if (parent && estimate >= beta && eval >= beta &&
        board.fifty_move_counter < policy::null_clock_limit &&
        allow_null_move_outside_check(board, depth, policy::null_min_depth)) {
      if (!search_detail::has_move_outside_check(board, stm)) return 0;
      if (stats) stats->null_move_attempts.fetch_add(1, std::memory_order_relaxed);
      SKAKS_PHASE(null_scope, null_move);
      const auto undo = make_null_move(board);
      s.nnue_adapter->push_null();
      const int reduced = policy::null_search_depth(depth, eval - beta);
      const int value = -search<false>(reduced, -beta, 1 - beta, height + 1,
                                       ply + 1, nullptr, {});
      s.nnue_adapter->pop_null();
      undo_null_move(board, undo);
      if (stopped) return 0;
      if (value >= beta) {
        if (stats) stats->null_move_cutoffs.fetch_add(1, std::memory_order_relaxed);
        return is_mate_score(value) ? beta : value;
      }
    }

    // A very low static score still needs a tactical check. Search captures
    // in the scout window and fall back to normal search on any improvement.
    if (!hint && policy::razor(depth, estimate, alpha)) {
      SKAKS_PHASE(razor_scope, razor);
      const auto razor = search_quiescence(board, alpha, beta, stm, evaluate, s,
                                            nodes, s.tt, ply, false, raw_eval, &entry);
      if (!razor) {
        stopped = true;
        return 0;
      }
      if (*razor <= alpha && !is_mate_score(*razor)) return *razor;
    }
    return std::nullopt;
  }

  std::optional<int> probcut(const Node& node, MovePicker& moves,
                             const TranspositionEntry& entry,
                             AncestorEvaluations chain, bool improving,
                             std::uint64_t key) {
    namespace pc = policy::probcut;
    const auto& [depth, alpha, beta, height, ply, stm] = node;
    if (depth < pc::min_depth || board.fifty_move_counter >= pc::clock_limit ||
        beta >= MATE_THRESHOLD - pc::mate_buffer)
      return std::nullopt;

    const int margin = pc::margin(improving);
    const int target = beta + margin;
    if (entry.depth >= depth - pc::tt_slack &&
        orient_tt_flag(stm, entry.flag) != TranspositionFlag::LowerBound &&
        orient_score(stm, TranspositionTable::decode_score(entry.score, ply)) < target)
      return std::nullopt;

    // Require a capture to clear the raised threshold in quiescence and
    // again in a reduced scout that includes quiet replies.
    int probes = 0;
    for (uint16_t i = 0; i < pc::scan_limit && probes < pc::max_probes && moves.has_move(i); ++i) {
      const auto code = moves[i];
      const Move move = decode_move(code);
      if (move.captured_pc == OccupancyType::empty) {
        if (code == moves.tt_code()) continue;
        break;
      }
      if (moves.capture_see(i) < std::max(0, target - *chain.parent)) continue;
      ++probes;
      const auto undo = make_move(board, move);
      s.nnue_adapter->push_move(move);
      SKAKS_PHASE(probcut_scope, probcut);
      auto test = [&](int d) {
        return -search<false>(d, -target, 1 - target, height + 1, ply + 1,
                              &move, chain);
      };
      int value = test(0);
      if (!stopped && value >= target) value = test(depth - pc::reduction);
      s.nnue_adapter->pop_move();
      undo_move(board, undo);
      if (stopped) return 0;
      if (value >= target) {
        if (s.tt && !is_mate_score(value)) {
          s.tt->store(key, depth - pc::tt_slack, orient_score(stm, value),
                      orient_tt_flag(stm, TranspositionFlag::LowerBound), move, ply);
        }
        return is_mate_score(value) ? beta : value - margin;
      }
    }
    return std::nullopt;
  }

  struct MoveContext {
    int depth, alpha, eval, tried, history;
    bool improving;
  };

  bool prune_move(MovePicker& moves, uint16_t index, const Move& move,
                  MoveContext context, SearchStats* stats) {
    const auto& [depth, alpha, eval, tried, history, improving] = context;
    if (depth > policy::move_pruning_depth) return false;
    if (is_quiet_move(move)) {
      if (history > policy::quiet_history_exemption(depth)) return false;
      const bool late = tried >= policy::quiet_limit(depth, improving);
      if (!late && !policy::quiet_futility(depth, tried, history, improving, eval, alpha))
        return false;
      if (search_detail::gives_check(board, move)) return false;
      if (stats && late) stats->lmp_prunes.fetch_add(1, std::memory_order_relaxed);
      return true;
    }
    return move.captured_pc != OccupancyType::empty &&
           depth <= policy::capture_pruning_depth &&
           move.promo_pc == OccupancyType::empty &&
           moves.capture_see(index) < policy::capture_floor(depth) &&
           !search_detail::gives_check(board, move);
  }

  struct Child {
    int depth, alpha, beta, height, repetition_start;
  };

  // The caller owns make/undo. Verify reduced improvements before opening
  // the full PV window, and never re-search after a stop request.
  template<bool PV>
  int search_child(Child child, const Move& move, AncestorEvaluations chain,
                   bool first, int cut, SearchStats* stats) {
    const auto& [next, alpha, beta, height, restart] = child;
    if (PV && first)
      return -search<true>(next, -beta, -alpha, height, restart, &move, chain);

    int value;
    auto scout = [&](int n) {
      return -search<false>(n, -alpha - 1, -alpha, height, restart, &move, chain);
    };
    {
#ifdef SKAKS_TRACE
      skaks_lab::Scope scout_scope(cut ? skaks_lab::reduced : skaks_lab::scout);
#endif
      value = scout(next - cut);
    }
    if (stats && cut) stats->other_lmr.probes.fetch_add(1, std::memory_order_relaxed);
    if (!stopped && cut && value > alpha) {
      const auto prior = nodes;
      SKAKS_PHASE(retry_scope, verification);
      value = scout(next);
      if (stats) {
        stats->other_lmr.researches.fetch_add(1, std::memory_order_relaxed);
        stats->lmr_verify_nodes.fetch_add(nodes - prior, std::memory_order_relaxed);
      }
    }
    if (!stopped && PV && value > alpha && value < beta) {
      if (stats) stats->pvs_researches.fetch_add(1, std::memory_order_relaxed);
      SKAKS_PHASE(full_scope, retry);
      value = -search<true>(next, -beta, -alpha, height, restart, &move, chain);
    }
    return value;
  }

  template<bool PV>
  int search(int depth, int alpha, int beta, int height, int start,
             const Move* parent, AncestorEvaluations ancestors,
             uint32_t omitted = 0) {
    const auto stm = board.side_to_move;
    const int ply = base + height;
    const bool root = height == 0;
    const bool restricted = omitted || (root && !excluded.empty());
    auto* tt = restricted ? nullptr : s.tt;
    if constexpr (PV) line[to_index(height)].clear();
    if (should_abort_due_to_time(s, nodes, (nodes & 63U) == 0)) {
      stopped = true;
      return 0;
    }
    s.max_ply = std::max(s.max_ply, ply);
    if (!root) {
      if (const auto bound = search_detail::mate_distance_cutoff(alpha, beta, ply))
        return *bound;
      if (search_detail::drawn_position(board, stm)) return 0;
      // prepare_root already checked the game history before iteration one.
      if (repeated(ply, start)) return -REPETITION_PENALTY;
      const auto tb = syzygy::probe_wdl(board);
      if (tb.available) return tb.score;
    }
    // Quiescence owns the horizon node, including its TT lookup and node count.
    if (depth <= 0 || height >= limit) {
      SKAKS_NOTE(++skaks_lab::cost().handoffs);
      const auto score = search_quiescence(board, alpha, beta, stm, evaluate,
                                           s, nodes, tt, ply, PV);
      if (!score) stopped = true;
      return score ? normalize_mate_score(*score, ply) : 0;
    }
    SKAKS_NOTE(++skaks_lab::cost().nodes);
    ++nodes;
    const auto key = search_detail::tt_key(board);
    TranspositionEntry entry{};
    auto* stats = search_stats_enabled() ? &search_stats() : nullptr;
    const bool hit = probe_table(tt, key, entry, stats);
    if (!PV && hit && entry.depth >= depth) {
      const int value = orient_score(stm, TranspositionTable::decode_score(entry.score, ply));
      if (apply_tt_score(TTScorePolicy::CutoffOnly, orient_tt_flag(stm, entry.flag),
                         value, alpha, beta)) {
        if (stats) stats->tt_cutoffs.fetch_add(1, std::memory_order_relaxed);
        return value;
      }
    }
    const Move* hint = hit && entry.best_move.moving_pc != OccupancyType::empty
                         ? &entry.best_move : nullptr;
    // Keep the principal move across iterations even when the TT is disabled
    // or another worker has displaced the root entry.
    if (root && !restricted && !hint && previous_root) hint = &*previous_root;
    const bool check = s.nnue_adapter->in_check(board, stm);
    auto& ordering = *s.ordering;
    const auto counter = parent ? ordering.counter_move(*parent) : 0U;
    if (!root && !omitted && !hint && !check &&
        depth >= policy::internal_reduction_depth(PV))
      --depth;
    const bool selective = !PV && !omitted && !root && !check &&
                           !is_mate_score(alpha) && !is_mate_score(beta);
    // At a scout node a deep enough capture bound can stand in for ProbCut.
    // Use the larger margin since we haven't evaluated "improving" yet.
    if (selective && hint && hint->captured_pc != OccupancyType::empty &&
        depth >= policy::probcut::min_depth &&
        board.fifty_move_counter < policy::probcut::clock_limit &&
        entry.depth >= depth - policy::probcut::tt_slack &&
        orient_tt_flag(stm, entry.flag) == TranspositionFlag::LowerBound) {
      const int bound = orient_score(
          stm, TranspositionTable::decode_score(entry.score, ply));
      if (!is_mate_score(bound) && bound >= beta + policy::probcut::margin(false))
        return beta;
    }
    std::optional<int> eval;
    int raw_eval = 0;
    std::uint64_t pawns = 0, pieces = 0;
    if (!check && !root) {
      pawns = pawn_key(board);
      pieces = nonpawn_key(board);
      raw_eval = evaluate(board, s.nnue_adapter);
      eval = orient_score(stm, raw_eval +
                               correction_delta(s, stm, parent, pawns, pieces));
    }
    const bool improving = eval && ancestors.grandparent && *eval > *ancestors.grandparent;
    const Node node{depth, alpha, beta, height, ply, stm};
    if (selective) {
      if (auto score = prune_static(node, *eval, raw_eval, improving, parent,
                                    hint, entry, stats))
        return *score;
    }

    MovePicker moves(board, stm, hint, s.killers, ordering.history_matrix(), ply,
                     counter, ordering.continuation_table(), parent, check);
    if (omitted) {
      moves.exclude([omitted](uint32_t m) { return m == omitted; });
    } else if (restricted) {
      moves.exclude([&](uint32_t m) {
        return std::find(excluded.begin(), excluded.end(), m) != excluded.end();
      });
    }
    if (!moves.has_move(0)) {
      if (omitted) return alpha;
      if (restricted) return 0;
      if (root) outcome = check ? SearchResult::Outcome::Mate
                                : SearchResult::Outcome::DrawByStalemate;
      return check ? normalize_mate_score(-MATE_VALUE, ply) : 0;
    }
    const AncestorEvaluations chain{eval, ancestors.parent};
    if (selective) {
      if (auto score = probcut(node, moves, entry, chain, improving, key))
        return *score;
    }

    // A reduced search of the alternatives can prove the TT move deserves
    // extra depth. The exclusion node cannot reuse or store the full position.
    int tt_extension = 0;
    // Bound the extra plies along a line. Each extension consumes one unit,
    // while a reduced probe earns room to investigate a forced reply.
    const int extra = height + depth - root_depth;
    if (!root && policy::allow_singular(height, depth, extra) && moves.tt_code() &&
        entry.depth >= depth - policy::singular_tt_slack &&
        orient_tt_flag(stm, entry.flag) != TranspositionFlag::UpperBound) {
      const int score = orient_score(stm, TranspositionTable::decode_score(entry.score, ply));
      if (!is_mate_score(score)) {
        const int threshold = score - policy::singular_margin_per_ply * depth;
        SKAKS_PHASE(singular_scope, singular);
        const int alternative = search<false>((depth - 1) / 2, threshold - 1, threshold,
                                               height, start, parent, ancestors, moves.tt_code());
        if (stopped) return 0;
        if (alternative < threshold) {
          tt_extension = 1;
        } else if (selective && threshold >= beta) {
          // The alternative alone clears this scout window.
          return threshold;
        } else if (selective && score >= beta) {
          // Another move came close: spend one less ply on the TT move.
          tt_extension = -1;
        }
      }
    }
    const int initial = alpha;
    int best = -INF;
    Move winner{};
    MoveList failed;
    std::size_t failures = 0;
    int tried = 0;
    for (uint16_t i = 0; moves.has_move(i); ++i) {
      const auto code = moves[i];
      const Move move = decode_move(code);
      const bool quiet = is_quiet_move(move);
      const bool protected_move = code == moves.tt_code() || code == counter ||
          (ply < MAX_PLY && (s.killers->primary[to_index(ply)] == code ||
                            s.killers->secondary[to_index(ply)] == code));
      const int history = quiet ? ordering.history_score(move) +
          (parent ? ordering.continuation_score(*parent, move) : 0) : 0;
      if (selective && tried && !protected_move &&
          prune_move(moves, i, move, {depth, alpha, *eval, tried, history, improving}, stats))
        continue;

      ++tried;
      if (stats && code == moves.tt_code())
        stats->tt_moves_searched.fetch_add(1, std::memory_order_relaxed);
      const auto before = nodes;
      const auto undo = make_move(board, move);
      if (s.tt) s.tt->prefetch(search_detail::tt_key(board));
      s.nnue_adapter->push_move(move);
      const bool gives_check = depth >= 2 &&
          s.nnue_adapter->in_check(board, board.side_to_move);
      const bool extend_check =
          gives_check && policy::allow_check_extension(height, depth, extra) &&
          (PV || protected_move || tried == 1 || !quiet);
      const int extension =
          extend_check ? 1 : (code == moves.tt_code() ? tt_extension : 0);
      const int next = depth - 1 + extension;
      const int restart = move_is_irreversible(move) ? ply + 1 : start;
      const bool late = policy::late_move(next, tried) && quiet && !protected_move &&
                        !check && !gives_check && (!root || s.root_lmr);
      int cut = late ? policy::reduction(next, tried, history, PV, improving) : 0;
      if (late && !PV && history <= 0 && hint &&
          hint->captured_pc != OccupancyType::empty)
        cut = std::min(next - 1, cut + 1);

      const int value = search_child<PV>({next, alpha, beta, height + 1, restart},
                                         move, chain, tried == 1, cut, stats);
      s.nnue_adapter->pop_move();
      undo_move(board, undo);
      if (stopped) return 0;
      if (value > best) {
        best = value;
        winner = move;
        if (root) s.root_best_nodes = nodes - before;
        if constexpr (PV) {
          auto& pv = line[to_index(height)];
          pv.assign(1, move);
          if (tried == 1 || (value > alpha && value < beta)) {
            const auto& child = line[to_index(height + 1)];
            pv.insert(pv.end(), child.begin(), child.end());
          }
        }
      }
      alpha = std::max(alpha, value);
      if (alpha >= beta) {
        if (stats) {
          stats->move_cutoffs.fetch_add(1, std::memory_order_relaxed);
          if (tried == 1) stats->first_cutoffs.fetch_add(1, std::memory_order_relaxed);
          if (code == moves.tt_code())
            stats->tt_move_cutoffs.fetch_add(1, std::memory_order_relaxed);
        }
        if (quiet && !restricted) {
          store_killer_move(s, ply, move);
          ordering.record_cutoff(parent, move, depth, std::span(failed).first(failures));
        }
        break;
      }
      if (quiet) failed[failures++] = code;
    }
    if (!omitted && eval && is_quiet_move(winner) && !is_mate_score(best) &&
        search_detail::informative_correction(best, *eval, initial, beta)) {
      update_correction_history(s, stm, parent, pawns, pieces, depth,
                                orient_score(stm, best - *eval));
    }
    if (tt) {
      const auto bound = best >= beta ? TranspositionFlag::LowerBound :
                         best <= initial ? TranspositionFlag::UpperBound :
                                           TranspositionFlag::Exact;
      tt->store(key, depth, orient_score(stm, best), orient_tt_flag(stm, bound), winner, ply);
    }
    return best;
  }

public:
  Nova(Board& position, SearchScratch& scratch, const EvaluatorFn& evaluator,
       std::uint64_t& count, int start_ply)
      : board(position), s(scratch), evaluate(evaluator), nodes(count), base(start_ply) {}

private:
  SearchResult run(int depth, int alpha, int beta, int start,
                   std::span<const uint32_t> skip) {
    root_depth = depth;
    excluded = skip;
    stopped = false;
    outcome = SearchResult::Outcome::InProgress;
    SearchResult result;
    result.score = search<true>(depth, alpha, beta, 0, start, nullptr, {});
    result.aborted = stopped;
    result.outcome = outcome;
    if (!stopped && !line[0].empty()) {
      result.principal_variation = line[0];
      result.best_move = line[0].front();
      if (skip.empty()) previous_root = result.best_move;
      result.pv_length = static_cast<int>(line[0].size());
    }
    return result;
  }

public:
  double winner_share() const { return best_move_share; }

  // Search all requested lines at this depth. Each additional line excludes
  // earlier winners, but the next iteration starts with the fixed list only.
  SearchResult search_depth(int depth, SideToMove stm, int repetition_start,
                            RootMoves& root, int pv_count, int stable_depths,
                            const SearchResult& previous) {
    const auto& params = search_params();
    const bool has_previous = depth > 1 &&
        previous.best_move.moving_pc != OccupancyType::empty;
    if (depth >= 5 && pv_count <= 1 && !is_mate_score(previous.score))
      width = search_detail::AspirationWindow::limit_width(width, stable_depths);

    auto count = root.fixed;
    SearchResult best{};
    const int lines = std::clamp(pv_count, 1, root.available);
    for (int pv = 0; pv < lines; ++pv) {
      SearchResult result;
      search_detail::AspirationWindow window(params, width, previous.score,
                                            has_previous, s.stable_retry);
      do {
        s.retrying = s.stable_retry && window.retrying();
        s.root_best_nodes = 0;
        const auto probe_start = nodes;
        // The root driver and its callbacks use White-relative scores.
        const auto [lower, upper] = orient_window(stm, window.alpha(), window.beta());
        SKAKS_PHASE(root_scope, root_phase(window.retrying()));
        result = run(depth, lower, upper, repetition_start,
                     std::span(root.excluded).first(count));
        result.score = orient_score(stm, result.score);
        if (pv == 0) {
          const auto probe_nodes = nodes - probe_start;
          if (search_stats_enabled() && !result.aborted) {
            auto& stats = search_stats();
            stats.root_probe_nodes.fetch_add(probe_nodes, std::memory_order_relaxed);
            stats.root_winner_nodes.fetch_add(s.root_best_nodes, std::memory_order_relaxed);
          }
          best_move_share = probe_nodes == 0 ? 0.0 :
              static_cast<double>(s.root_best_nodes) /
              static_cast<double>(probe_nodes);
        }
        result.searched_depth = depth;
        result.selective_depth = s.max_ply - base;
        if (result.aborted) return result;
      } while (window.retry(result.score));

      width = window.next_width(depth);
      const auto& move = result.best_move;
      if (move.moving_pc == OccupancyType::empty)
        return pv == 0 ? result : best;
      if (!pv || orient_score(stm, result.score) > orient_score(stm, best.score))
        best = result;
      if (pv + 1 == lines || count == root.excluded.size()) break;
      root.excluded[count++] = encode_move(move.from, move.to, move.moving_pc,
                                           move.captured_pc, move.promo_pc, move.flags);
      width = params.aspiration_window_initial;
    }
    return best;
  }
};

} // namespace

SearchResult search_position(Board& board, SideToMove stm,
                             const SearchParameters& params,
                             const EvaluatorFn& evaluator, MoveHistory* history,
                             TranspositionTable* tt, int repetition_start) {
  const bool track_info = static_cast<bool>(params.info_callback);
  const auto search_start = track_info ? std::chrono::steady_clock::now()
                                       : std::chrono::steady_clock::time_point{};
  int base_ply = 0;
  int start_ply = 0;

  // setup history if provided, initialize position key at current ply
  if (history) {
    if (history->ply_count == 0) {
      history->key_history[0] = board.position_key;
      history->ply_count = 1;
    } else if (history->ply_count > 0) {
      const auto idx = static_cast<std::size_t>(history->ply_count - 1);
      history->key_history[idx] = board.position_key;
    }

    base_ply = history->ply_count;
    start_ply = std::max(history->ply_count - 1, 0);
    repetition_start = std::max(0, std::min(repetition_start, start_ply + 1));
  }

  auto storage = std::make_unique<SearchStorage>(board, params, history, tt);
  auto& scratch = storage->scratch;
  auto& abort_requested = storage->abort_requested;
  const int helper = scratch.thread ? scratch.thread->id : 0;
  if (!helper && search_stats_enabled()) {
    reset_search_stats();
  }

  if (params.time_manager) {
    const ComplexityMetrics metrics = compute_complexity(board, stm);
    params.time_manager->set_complexity_hint(normalize_complexity(metrics));
  }

  RootMoves root_moves;
  if (auto result = prepare_root(board, stm, params, history, start_ply,
                                 repetition_start, helper, root_moves))
    return *result;
  const bool multi_pv = params.pv_count > 1;
  if (!multi_pv && root_moves.fixed == 0) {
    scratch.root_lmr =
        experiment_enabled("SKAKS_ROOT_LMR", true);
  }
  std::uint64_t nodes = 0;
  Nova nova(board, scratch, evaluator, nodes, start_ply);
  SearchResult last_completed_result{};
  SearchResult result{};

  int last_completed_depth = 0;
  bool stopped_by_abort = false;
  bool stopped_by_soft_limit = false;

  int stable_depths = 0;
  std::uint64_t previous_elapsed = 0;

  // Track the deepest visited ply across retries, PVs and iterations.
  scratch.max_ply = start_ply;
  // Keep a short PV for the GUI and a ponder reply, then save the clock
  // when the rules leave us no choice. Never shorten analysis or pondering.
  const bool forced_reply =
      params.fast_root_search && root_moves.count == 1 && !multi_pv &&
      root_moves.fixed == 0 && params.limits.use_time &&
      !params.limits.per_move && !params.limits.use_nodes && !params.ponder_start;
  const int depth_limit = forced_reply
      ? std::min(params.depth, policy::forced_reply_depth) : params.depth;
  const bool use_helpers =
      scratch.thread && !helper && !params.limits.use_nodes && !forced_reply;
  LazySmpContext* pool = use_helpers ? scratch.thread->context : nullptr;
  if (pool && pool->helpers) {
    auto worker_params = params;
    worker_params.info_callback = nullptr;
    worker_params.time_manager = nullptr;
    worker_params.abort_flag = &pool->stop_helpers;
    pool->launch([root = board, past = history ? *history : MoveHistory{},
                  has_history = history != nullptr, worker_params, stm, tt,
                  repetition_start, &evaluator](LazySmpThread& worker) {
      if (worker_params.abort_flag->load(std::memory_order_relaxed)) {
        return;
      }
      auto local = root;
      auto moves = past;
      worker.nnue_adapter->reset(local);
      search_position(local, stm, worker_params, evaluator,
                      has_history ? &moves : nullptr, tt, repetition_start);
    });
  }
  std::uint64_t published = 0;
  for (int current_depth = 1; current_depth <= depth_limit; ++current_depth) {
    // Stagger intermediate depths to diversify TT hints. Every worker
    // remains eligible to search the requested final depth.
    if (policy::skip_helper_depth(helper, current_depth, params.depth)) {
      continue;
    }
    if (scratch.time_manager && scratch.time_manager->hard_limit_reached()) {
      stopped_by_abort = true;
      break;
    }

    result = nova.search_depth(current_depth, stm, repetition_start, root_moves,
                               params.pv_count, stable_depths, last_completed_result);
    if (result.aborted) {
      abort_requested.store(true, std::memory_order_relaxed);
      stopped_by_abort = true;
      break;
    }

    int score_change = 0;
    if (current_depth > 1) {
      const auto& prev = last_completed_result.best_move;
      const auto& next = result.best_move;
      const bool same = prev.from == next.from && prev.to == next.to &&
                        prev.promo_pc == next.promo_pc;
      stable_depths = same ? stable_depths + 1 : 0;
      score_change = orient_score(stm, result.score - last_completed_result.score);
    }
    last_completed_result = result;
    if (helper) {
      scratch.thread->context->helper_nodes.fetch_add(nodes - published,
                                                     std::memory_order_relaxed);
      published = nodes;
    }
    if (track_info && params.info_callback) {
      result.nodes = nodes;
      if (pool && pool->helpers) {
        result.nodes += pool->helper_nodes.load(std::memory_order_relaxed);
      }
      result.elapsed_ms = static_cast<std::uint64_t>(
          std::chrono::duration_cast<std::chrono::milliseconds>(
              std::chrono::steady_clock::now() - search_start)
              .count());
      params.info_callback(result);
    }

    last_completed_depth = current_depth;
    // Nothing can improve on immediate checkmate. Preserve explicit depth
    // requests and MultiPV analysis, which can still refine the other lines.
    if (!multi_pv && (scratch.use_nodes || params.limits.use_time) &&
        orient_score(stm, result.score) == MATE_VALUE - start_ply - 1) {
      break;
    }
    if (scratch.time_manager) {
      const auto elapsed = scratch.time_manager->elapsed_ms();
      if (!scratch.time_manager->should_start_next(
              elapsed, elapsed - previous_elapsed, stable_depths, score_change,
              nova.winner_share())) {
        stopped_by_soft_limit = true;
        break;
      }
      previous_elapsed = elapsed;
    }
  }
  if (history) {
    history->ply_count = base_ply;
  }

  SearchResult final_result =
      last_completed_result.best_move.moving_pc != OccupancyType::empty
          ? last_completed_result
          : result;
  if (final_result.best_move.moving_pc == OccupancyType::empty) {
    final_result.best_move = decode_move(root_moves.fallback);
    final_result.principal_variation.assign(1, final_result.best_move);
    final_result.pv_length = 1;
  }
  final_result.score = normalize_mate_score(final_result.score, start_ply);
  final_result.nodes = nodes;
  if (helper) {
    scratch.thread->context->helper_nodes.fetch_add(nodes - published,
                                                   std::memory_order_relaxed);
  } else if (pool && pool->helpers) {
    pool->finish();
    final_result.nodes += pool->helper_nodes.load(std::memory_order_relaxed);
  }
  final_result.selective_depth = scratch.max_ply - start_ply;
  const bool abort_flagged = abort_requested.load(std::memory_order_relaxed);
  const bool has_move = final_result.best_move.moving_pc != OccupancyType::empty;
  final_result.aborted = abort_flagged && !has_move;

  if (!helper && search_stats_enabled()) {
    report_search_stats(std::cerr);
    std::cerr << "[search-stop] last_depth=" << last_completed_depth
              << " target_depth=" << params.depth
              << " aborted=" << (stopped_by_abort ? 1 : 0)
              << " soft_limit=" << (stopped_by_soft_limit ? 1 : 0)
              << " time_mgr="
              << ((scratch.time_manager && scratch.time_manager->enabled()) ? 1
                                                                            : 0)
              << '\n';
  }

  return final_result;
}

struct SearchWorkers::Impl {
  LazySmpContext context;
  std::vector<LazySmpThread> threads;
#if CHESS_USE_POSIX_THREADS
  std::vector<pthread_t> handles;
#else
  std::vector<std::thread> handles;
#endif

  void start(int helpers) {
    // All addresses passed to worker threads remain stable until join.
    threads.resize(static_cast<std::size_t>(helpers) + 1);
    handles.reserve(static_cast<std::size_t>(helpers));
    for (int i = 0; i <= helpers; ++i) {
      auto& thread = threads[static_cast<std::size_t>(i)];
      thread.context = &context;
      thread.id = i;
      thread.nnue_adapter = std::make_unique<NnueAdapter>();
      thread.corr = std::make_unique<EvalCorrectionHistory>();
      if (i == 0) {
        continue;
      }
#if CHESS_USE_POSIX_THREADS
      pthread_attr_t attr;
      if (pthread_attr_init(&attr) != 0) {
        continue;
      }
      pthread_t handle{};
      int err = pthread_attr_setstacksize(&attr, kLazyWorkerStackSize);
      if (err == 0) {
        err = pthread_create(&handle, &attr, &lazy_worker_entry, &thread);
      }
      pthread_attr_destroy(&attr);
      if (err != 0) {
        std::cerr << "[skaks] cannot start helper " << i << " (errno=" << err
                  << ")\n";
        continue;
      }
      handles.push_back(handle);
#else
      handles.emplace_back(lazy_worker_loop, std::ref(thread));
#endif
    }
    context.helpers = handles.size();
  }

  ~Impl() {
    context.stop();
    for (auto& handle : handles) {
#if CHESS_USE_POSIX_THREADS
      pthread_join(handle, nullptr);
#else
      handle.join();
#endif
    }
  }
};

SearchWorkers::SearchWorkers() = default;
SearchWorkers::~SearchWorkers() = default;
SearchWorkers::SearchWorkers(SearchWorkers&&) noexcept = default;
SearchWorkers& SearchWorkers::operator=(SearchWorkers&&) noexcept = default;

void SearchWorkers::reset() { impl_.reset(); }

void SearchWorkers::clear_correction_history() {
  if (impl_) {
    for (auto& thread : impl_->threads) {
      *thread.corr = EvalCorrectionHistory{};
      thread.ordering->reset();
    }
  }
}

SearchResult SearchWorkers::run(Board& board, SideToMove stm,
                                const SearchParameters& params,
                                const EvaluatorFn& evaluator,
                                MoveHistory* history, TranspositionTable* tt,
                                int repetition_start, int helpers) {
#ifdef SKAKS_TRACE
  if (helpers > 0) {
    throw std::invalid_argument("Search tracing requires one thread");
  }
#endif
  // A zero-helper pool owns reusable coordinator state but starts no threads.
  if (helpers < 0) {
    return search_position(board, stm, params, evaluator, history, tt,
                           repetition_start);
  }
  if (!impl_ || impl_->threads.size() != static_cast<std::size_t>(helpers) + 1) {
    auto pool = std::make_unique<Impl>();
    pool->start(helpers);
    impl_ = std::move(pool);
  }
  auto& coordinator = impl_->threads.front();
  coordinator.nnue_adapter->reset(board);
  auto& ctx = impl_->context;
  struct Scope {
    LazySmpContext& ctx;
    LazySmpThread* previous;
    ~Scope() {
      // A callback may throw before the normal end-of-search join.
      if (ctx.job) {
        ctx.finish();
      }
      tls_lazy_thread = previous;
    }
  } scope{ctx, tls_lazy_thread};
  tls_lazy_thread = &coordinator;
  return search_position(board, stm, params, evaluator, history, tt,
                         repetition_start);
}

SearchResult search_position_parallel(Board& board, SideToMove stm,
                                      const SearchParameters& params,
                                      const EvaluatorFn& evaluator,
                                      MoveHistory* history,
                                      TranspositionTable* tt,
                                      int repetition_start, int helper_threads) {
  SearchWorkers workers;
  return workers.run(board, stm, params, evaluator, history, tt,
                     repetition_start, helper_threads);
}

// used when no Engine is provided, uses default eval
namespace {
int default_evaluator(const Board& board, NnueAdapter* adapter) {
#if SKAKS_ENABLE_HCE
  (void)adapter;
  return evaluate_board(board);
#else
  if (adapter) {
    return evaluate_nnue_stockfish_incremental(*adapter);
  }
  return evaluate_nnue_stockfish(board);
#endif
}
} // namespace

SearchResult search_position(Board& board, SideToMove stm,
                             const SearchParameters& params) {
  const EvaluatorFn evaluator = default_evaluator;
  return search_position(board, stm, params, evaluator, nullptr, nullptr);
}

} // namespace chess
