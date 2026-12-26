"""Isolated variants for a NEON benchmark. Use a matching Ninja Release."""

from experiments.depth import build_trials as b
import sys

b.work = b.root / "build/cpuprofile"
source = "sf_nnue/stockfish18/src/nnue/nnue_accumulator.cpp"
prefetch = """#if defined(USE_NEON) && defined(__aarch64__)
        // Each changed threat reads one contiguous column across every tile.
        // Start fetching the columns before the first tile depends on them.
        auto prefetch = [&](const auto& changes) {
            for (auto index : changes)
                for (IndexType j = 0; j < Dimensions; j += 128)
                    __builtin_prefetch(threatWeights + Dimensions * index + j, 0, 1);
        };
        prefetch(removed);
        prefetch(added);
#endif
"""
marker = "        const auto* threatWeights = &featureTransformer.threatWeights[0];\n"
loop = "    for (IndexType i = 0; i < size; ++i)\n        vecOut[i]"
variants = {
    "fetch": [(marker, marker + prefetch)],
    "unroll": [
        (
            loop,
            "#if defined(USE_NEON) && defined(__clang__)\n#pragma clang loop unroll_count(4)\n#endif\n"
            + loop,
        )
    ],
    "reference": [],
}

for count in [8, 16]:
    variants[f"unroll{count}"] = [
        (old, new.replace("unroll_count(4)", f"unroll_count({count})"))
        for old, new in variants["unroll"]
    ]
# Allow reproducing the screen from the tree after the selected change.
installed = """#if defined(USE_NEON) && defined(__APPLE__) && defined(__aarch64__) && defined(__clang__)
    // Expose independent accumulator rows to the Apple silicon load and add units.
    #pragma clang loop unroll_count(16)
#endif
"""
remove = [(installed, "")] if installed in (b.root / source).read_text() else []
b.work.mkdir(exist_ok=True)
for name in sys.argv[1:]:
    b.variant(name, source, remove + variants[name])
    print("built", name, flush=True)
