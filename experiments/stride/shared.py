"""One process-wide raw NNUE cache behind the existing worker-private cache."""

from .build import trials

trials.variant(
    "shared",
    "sf_nnue/stockfish18/skaks_adapter.cpp",
    [
        ("#include <algorithm>", "#include <algorithm>\n#include <atomic>"),
        (
            "    const auto score = eval->evaluate(position);\n    entry = {key, clock, score};",
            """    // The loaded network is immutable. Publish the entire key, rule-50
    // counter and raw score together, never a corrected search score.
    using Slot = std::atomic<CachedEval>;
    static_assert(sizeof(CachedEval) == 16 && Slot::is_always_lock_free);
    static constexpr std::size_t shared_count = 1u << 18;
    static Slot shared[shared_count]{};
    auto& slot = shared[key & (shared_count - 1)];
    auto hit = slot.load(std::memory_order_relaxed);
    if (hit.key == key && hit.clock == clock) {
      entry = hit;
      return hit.score;
    }
    const auto score = eval->evaluate(position);
    entry = {key, clock, score};
    slot.store(entry, std::memory_order_relaxed);""",
        ),
    ],
)
