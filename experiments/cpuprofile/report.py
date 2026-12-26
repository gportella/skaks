"""Exclusive counts from the macOS sample top-of-stack report."""

from collections import Counter
import re
import sys

groups = Counter()
active = False
with open(sys.argv[1]) as f:
    for line in f:
        if line.startswith("Sort by top of stack"):
            active = True
        if not active:
            continue
        if line.startswith("Binary Images"):
            break
        m = re.match(r"\s+(.*?)\s+\(in skaks\)\s+(\d+)\s*$", line)
        if not m:
            continue
        name, n = m.groups()
        if (
            name.startswith("Stockfish::Eval")
            or "NnueAdapter::Impl::cached_score" in name
        ):
            group = "eval"
        elif name.startswith(("Stockfish::Position", "chess::NnueAdapter::")):
            group = "adapter and SF position"
        elif (
            name.startswith(("chess::make_move", "chess::undo_move"))
            or "zobrist" in name.lower()
        ):
            group = "make/undo/hash"
        elif name.startswith("chess::TranspositionTable::"):
            group = "TT"
        elif re.search(
            "RankedMoves|exchange_eval|MovePicker|MoveKey|MoveOrdering|HistoryTable",
            name,
        ):
            group = "SEE/order"
        elif re.search(
            "generate_|emit_|is_check|attacker|pins|has_legal|attacks_", name
        ):
            group = "movegen/legality"
        elif re.search(
            "negamax|evaluate_move|quiescence_impl|iterative_deepening", name
        ):
            group = "search"
        else:
            group = "other"
        groups[group] += int(n)
for k, n in groups.most_common():
    print(k, n, round(100 * n / sum(groups.values()), 2))
print(sum(groups.values()))
