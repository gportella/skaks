"""Optimize search speed and node reduction parameters using Optuna."""

import os
import random
import re
import subprocess
import tempfile
from pathlib import Path
from typing import List

import optuna
from rich.console import Console

from skaks_opt.params import DEFAULT_PARAMS, default_param_space

PERF_TIMEOUT_SECONDS = int(os.environ.get("SKAKS_PERF_TIMEOUT", "120"))
OPTIMIZE_METRIC = os.environ.get("SKAKS_OPT_METRIC", "nodes").lower()
OPTIMIZE_NOISE = float(os.environ.get("SKAKS_OPT_NOISE", "0"))


def _load_fens_from_pgn(
    pgn_path: Path,
    target: int,
    min_ply: int,
    max_ply: int,
    seed: int,
) -> List[str]:
    try:
        import chess.pgn  # type: ignore
    except Exception as exc:  # pragma: no cover
        raise RuntimeError("python-chess is required for --pgn") from exc

    rng = random.Random(seed)
    result: List[str] = []
    with pgn_path.open("r", encoding="utf-8") as fh:
        while len(result) < target:
            game = chess.pgn.read_game(fh)
            if game is None:
                break
            board = game.board()
            moves = list(game.mainline_moves())
            if not moves:
                continue
            target_ply = rng.randint(min_ply, max_ply) if max_ply > 0 else min_ply
            target_ply = max(1, target_ply)
            applied = 0
            for move in moves:
                board.push(move)
                applied += 1
                if applied >= target_ply:
                    break
            result.append(board.fen())
    if not result:
        raise RuntimeError("Failed to sample start positions from PGN")
    while len(result) < target:
        result.append(rng.choice(result))
    return result


def run_perf_with_params(
    params, depth, pgn, fens, *, section_key="search_nnue", engine="skaks"
):
    from skaks_opt.yaml_utils import dump_yaml

    if pgn and not fens:
        raise ValueError("No positions sampled from PGN")
    nodes = elapsed = repeats = 0
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "params.yaml"
        with path.open("w", encoding="utf-8") as f:
            dump_yaml({section_key: params}, f)
        mode = [] if section_key == "search_nnue" else ["--no-nnue"]
        cmd = [
            engine,
            "--perf",
            *mode,
            "--threads",
            "1",
            "-d",
            str(depth),
            "--params",
            str(path),
        ]
        for fen in fens or [None]:
            result = subprocess.run(
                cmd + (["-f", fen] if fen else []),
                capture_output=True,
                text=True,
                timeout=PERF_TIMEOUT_SECONDS,
                check=True,
            )
            samples = re.findall(
                r"iter=\d+/\d+ nodes=(\d+) elapsed_ms=(\d+)", result.stdout
            )
            if not samples:
                raise RuntimeError(
                    f"No perf iterations from {engine}: {result.stdout[-300:]}"
                )
            for n, ms in samples:
                nodes += int(n)
                elapsed += int(ms)
                repeats += 1
    return {
        "avg_nodes": nodes / repeats,
        "avg_ms": elapsed / repeats,
        "avg_nps": nodes * 1000 / elapsed if elapsed else 0,
    }


def search_param_space(section_key="search_nnue"):
    # The YAML search loader accepts scalars. Bracketed array keys are ignored.
    return [
        spec
        for spec in default_param_space()
        if spec.name.startswith(section_key + ".") and "[" not in spec.name
    ]


def _build_objective(*, pgn_path, depth, stored_fens, section_key, engine):
    def objective(trial: optuna.trial.Trial) -> float:
        params = {}
        for spec in search_param_space(section_key):
            if spec.is_float:
                val = trial.suggest_float(
                    spec.name, spec.low, spec.high, step=spec.step
                )
            else:
                val = trial.suggest_int(
                    spec.name, int(spec.low), int(spec.high), step=int(spec.step or 1)
                )
            params[spec.name.split(".", 1)[1]] = val
        stats = run_perf_with_params(
            params, depth, pgn_path, stored_fens, section_key=section_key, engine=engine
        )
        metric = stats["avg_nodes" if OPTIMIZE_METRIC == "nodes" else "avg_ms"]
        return metric + random.uniform(-OPTIMIZE_NOISE, OPTIMIZE_NOISE)

    return objective


def _build_callback(quiet: bool, total_trials: int, metric_label: str):
    def callback(study: optuna.Study, trial: optuna.Trial) -> None:
        if not quiet:
            console = Console()
            end = "\r" if trial.number + 1 < total_trials else "\n"
            console.print(
                f"[bold green]♟️ Trial {trial.number + 1}/{total_trials}: best {metric_label} = {study.best_value:.0f}[/bold green]",
                end=end,
            )

    return callback


def run_optimize_search(args) -> None:
    if args.quiet:
        optuna.logging.set_verbosity(optuna.logging.CRITICAL)

    section_key = "search_nnue" if getattr(args, "search_nnue", True) else "search"

    if args.pgn:
        stored_fens = _load_fens_from_pgn(
            Path(args.pgn),
            max(1, args.games),
            args.pgn_min_ply,
            args.pgn_max_ply,
            args.pgn_seed,
        )
    else:
        stored_fens = []

    defaults = DEFAULT_PARAMS[section_key]
    center = {
        spec.name: defaults[spec.name.split(".", 1)[1]]
        for spec in search_param_space(section_key)
    }
    sampler = optuna.samplers.CmaEsSampler(x0=center, seed=args.seed)
    study = optuna.create_study(sampler=sampler, direction="minimize")
    # Include the baseline in selection even if every perturbation loses.
    study.enqueue_trial(center)

    print("Running baseline with default parameters...")
    baseline_stats = run_perf_with_params(
        defaults,
        args.depth,
        args.pgn,
        stored_fens,
        section_key=section_key,
        engine=args.engine,
    )

    objective = _build_objective(
        pgn_path=args.pgn,
        depth=args.depth,
        stored_fens=stored_fens,
        section_key=section_key,
        engine=args.engine,
    )
    metric_label = "nodes" if OPTIMIZE_METRIC == "nodes" else "ms"
    callback = _build_callback(args.quiet, args.trials, metric_label)

    study.optimize(objective, n_trials=args.trials, callbacks=[callback])

    best_params = study.best_params
    search_params = {
        k.split(".", 1)[1]: (int(v) if isinstance(v, float) and v.is_integer() else v)
        for k, v in best_params.items()
    }
    output_path = args.output
    with open(output_path, "w", encoding="utf-8") as f:
        from skaks_opt.yaml_utils import dump_yaml

        dump_yaml({section_key: search_params}, f)
    print(f"\nBest parameter set saved to: {output_path}")
    print("\n=== Optimized parameters stats ===")
    optimized_stats = run_perf_with_params(
        search_params,
        args.depth,
        args.pgn,
        stored_fens,
        section_key=section_key,
        engine=args.engine,
    )

    print("\n=== Comparison ===")
    print(
        f"Baseline avg_nodes: {baseline_stats['avg_nodes']:.0f}, avg_ms: {baseline_stats['avg_ms']:.0f}, avg_nps: {baseline_stats['avg_nps']:.0f}"
    )
    print(
        f"Optimized avg_nodes: {optimized_stats['avg_nodes']:.0f}, avg_ms: {optimized_stats['avg_ms']:.0f}, avg_nps: {optimized_stats['avg_nps']:.0f}"
    )
    diff_nodes = baseline_stats["avg_nodes"] - optimized_stats["avg_nodes"]
    diff_ms = baseline_stats["avg_ms"] - optimized_stats["avg_ms"]
    diff_nps = optimized_stats["avg_nps"] - baseline_stats["avg_nps"]
    base_nodes = baseline_stats["avg_nodes"]
    base_ms = baseline_stats["avg_ms"]
    base_nps = baseline_stats["avg_nps"]
    nodes_pct = (diff_nodes / base_nodes * 100.0) if base_nodes else 0.0
    ms_pct = (diff_ms / base_ms * 100.0) if base_ms else 0.0
    nps_pct = (diff_nps / base_nps * 100.0) if base_nps else 0.0
    print(
        f"Improvement: nodes {diff_nodes:+.0f} ({nodes_pct:+.1f}%), ms {diff_ms:+.0f} ({ms_pct:+.1f}%), nps {diff_nps:+.0f} ({nps_pct:+.1f}%)"
    )
