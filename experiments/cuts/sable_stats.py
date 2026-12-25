"""Instrument a disposable copy of the local Sable 3.0.0 checkout."""

from pathlib import Path
import shutil
import os
import subprocess as sp

build = Path(__file__).resolve().parents[2] / "build"
dist = build / "sable-comparison"
work = build / "cuts/sable-stats"
work.mkdir(exist_ok=True)
for path in ["src", "data", ".cargo"]:
    shutil.copytree(dist / "stable" / path, work / path, dirs_exist_ok=True)
for path in ["Cargo.toml", "Cargo.lock", "build.rs"]:
    shutil.copy2(dist / "stable" / path, work / path)
names = "q_nodes eval_calls tt_probes tt_hits tt_cutoffs move_cutoffs first_cutoffs lmr_probes lmr_researches".split()
src = work / "src"
with (src / "lib.rs").open("a") as f:
    print("pub mod audit {use std::sync::atomic::{AtomicU64,Ordering};", file=f)
    for n in names:
        print(f"pub static {n.upper()}:AtomicU64=AtomicU64::new(0);", file=f)
    print(
        'pub fn dump(){eprintln!("[search-stats] '
        + " ".join(k + "={}" for k in names)
        + '",'
        + ",".join(k.upper() + ".swap(0,Ordering::Relaxed)" for k in names)
        + ");}}",
        file=f,
    )


def after(path, key, code):
    p = src / (path + ".rs")
    text = p.read_text()
    assert text.count(key) == 1, (path, key)
    p.write_text(text.replace(key, key + "\n" + code + "\n"))


def inc(key):
    return f"crate::audit::{key.upper()}.fetch_add(1,std::sync::atomic::Ordering::Relaxed);"


tree = "search/tree/"
after(
    "uci/worker",
    "        result.ponder_move.map(|mv| engine.format_uci_move(mv))\n    };",
    "sable_engine::audit::dump();",
)
after(
    "search/state/context",
    "fn evaluate(&mut self, board: &Board) -> i32 {",
    inc("eval_calls"),
)
after(tree + "quiescence", "context.enter_node(ply);", inc("q_nodes"))
for unit in ["quiescence", "negamax/mod"]:
    after(tree + unit, "let tt_entry = if use_tt {", inc("tt_probes"))
    after(
        tree + unit,
        "context.transposition_table().probe(key)\n    } else {\n        None\n    };",
        "if tt_entry.is_some(){" + inc("tt_hits") + "}",
    )
after(
    tree + "negamax/mod",
    "tt_cutoff(board, depth, alpha, beta, is_pv_node, tt_entry, context, ply) {",
    inc("tt_cutoffs"),
)
after(
    tree + "quiescence",
    "qsearch_tt_cutoff(board, entry, alpha, beta, ply, context)\n    {",
    inc("tt_cutoffs"),
)
after(
    tree + "negamax/move_loop",
    "if caused_cutoff {",
    inc("move_cutoffs") + "if searched_moves==1{" + inc("first_cutoffs") + "}",
)
after(
    tree + "pruning",
    "let reduced_depth = depth.saturating_sub(reduction);",
    inc("lmr_probes"),
)
after(
    tree + "pruning",
    "if reduced_score <= alpha {\n        return Some(reduced);\n    }",
    inc("lmr_researches"),
)
env = dict(
    os.environ,
    CARGO_HOME=str(dist / "cargo"),
    RUSTUP_HOME=str(dist / "rustup"),
    PATH=str(dist / "cargo/bin") + ":" + os.environ["PATH"],
)
sp.run(
    ["cargo", "build", "--offline", "--locked", "--release"],
    env=env,
    cwd=work,
    check=True,
)
shutil.copy2(work / "target/release/sable-engine", work.parent / "metered")
