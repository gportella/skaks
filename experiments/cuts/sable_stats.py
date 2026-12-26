"""Instrument a disposable copy of the local Sable 3.0.0 checkout."""

from pathlib import Path
import shutil
import os
import sys
import subprocess as sp

build = Path(__file__).resolve().parents[2] / "build"
dist = build / "sable-comparison"
detailed = "--tree" in sys.argv
work = build / ("tree" if detailed else "cuts") / "sable-stats"
work.mkdir(parents=True, exist_ok=True)
for path in ["src", "data", ".cargo"]:
    shutil.copytree(dist / "stable" / path, work / path, dirs_exist_ok=True)
for path in ["Cargo.toml", "Cargo.lock", "build.rs"]:
    shutil.copy2(dist / "stable" / path, work / path)
names = "q_nodes eval_calls tt_probes tt_hits tt_cutoffs move_cutoffs first_cutoffs lmr_probes lmr_researches".split()
if detailed:
    names.extend(
        "pvs_probes pvs_researches retry_nodes main_probes main_hits main_cuts".split()
    )
    names.extend(
        "main wide iir_count iir_plies lmr_plies extended ext_plies horizon at_depth".split()
    )
    names.extend(f"ply{i}" for i in range(17))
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
    ("if !is_pv_node && excluded_move.is_none() {" if detailed else "{")
    + inc("move_cutoffs")
    + "if searched_moves==1{"
    + inc("first_cutoffs")
    + "}}",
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
if detailed:

    def add(key, expr):
        return f"crate::audit::{key.upper()}.fetch_add(({expr}) as u64,std::sync::atomic::Ordering::Relaxed);"

    after(
        tree + "negamax/mod",
        "context.enter_node(ply);",
        inc("main") + add("wide", "beta > alpha.saturating_add(1)"),
    )
    after(
        tree + "negamax/mod",
        "if depth == 0 {",
        inc("horizon")
        + add("at_depth", "ply as u32 >= root_depth")
        + "match ply.min(16) {"
        + "".join(f"{i}=>{{{inc(f'ply{i}')}}}," for i in range(17))
        + "_=>unreachable!()}",
    )
    after(
        tree + "negamax/mod",
        "let depth = depth.saturating_sub(iir);",
        add("iir_count", "iir>0") + add("iir_plies", "iir"),
    )
    after(
        tree + "pruning",
        "let reduced_depth = depth.saturating_sub(reduction);",
        add("lmr_plies", "depth-reduced_depth"),
    )
    after(
        tree + "negamax/move_loop",
        "let next_key = position_key(&next);",
        add("extended", "extension>0") + add("ext_plies", "extension"),
    )
    # All runs have one search thread. Count a nested retry subtree only once.
    with (src / "lib.rs").open("a") as f:
        print(
            """
    pub mod retries {
     use std::sync::atomic::{AtomicU64,Ordering};
     pub static ACTIVE:AtomicU64=AtomicU64::new(0);
     pub struct Guard;
     impl Guard {
       pub fn new()->Self {ACTIVE.fetch_add(1,Ordering::Relaxed); Self}
     }
     impl Drop for Guard {
       fn drop(&mut self){ACTIVE.fetch_sub(1,Ordering::Relaxed);}
     }
    }""",
            file=f,
        )
    after(
        "search/state/context/parts",
        "pub(in crate::search) fn enter_node(&mut self, ply: u16) {",
        "if crate::retries::ACTIVE.load(std::sync::atomic::Ordering::Relaxed)>0 {"
        + inc("retry_nodes")
        + "}",
    )
    after(
        tree + "pruning",
        inc("lmr_researches"),
        "let _verify=crate::retries::Guard::new();",
    )
    after("search/root/depth", "if use_pvs {", inc("pvs_probes"))
    after(
        "search/root/depth",
        "return Some(scout_child);\n        }\n    }",
        "let _verify=use_pvs.then(||{"
        + inc("pvs_researches")
        + "crate::retries::Guard::new()});",
    )
    for k, n in [
        ("tt_probes", "main_probes"),
        ("tt_hits", "main_hits"),
        ("tt_cutoffs", "main_cuts"),
    ]:
        after(tree + "negamax/mod", inc(k), inc(n))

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
