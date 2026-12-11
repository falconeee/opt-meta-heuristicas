"""Runs for the time-to-target (TTT) plot.

Executes N independent runs on one instance; each run stops as soon as it finds a makespan
<= target (default: the known optimum) or when the time cap is reached (censored run).

Usage: uv run python scripts/run_ttt.py --instance j601_2 [--runs 100] [--time-cap 300]
"""

from __future__ import annotations

import argparse
from pathlib import Path

from rcpsp_de.de import DEConfig
from rcpsp_de.experiment import BEST_KNOWN, RESULTS_DIR, best_calibration, done_keys, make_seed, run_tasks


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--instance", required=True)
    ap.add_argument("--target", type=int)
    ap.add_argument("--runs", type=int, default=100)
    ap.add_argument("--time-cap", type=float, default=300.0)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()

    target = args.target or BEST_KNOWN[args.instance]["best_known"]
    cfg = DEConfig(
        **best_calibration(),
        max_gen=10**9,
        max_gen_no_improve=10**9,
        time_limit=args.time_cap,
        target=target,
    )
    print("configuration:", cfg.to_dict())
    out = RESULTS_DIR / f"ttt_{args.instance}.csv"
    done = done_keys(out, lambda r: (int(r["run"]),))
    tasks = [
        {"instance": args.instance, "run": run, "target": target, "seed": make_seed("ttt", args.instance, run),
         "config": cfg.to_dict()}
        for run in range(1, args.runs + 1)
        if (run,) not in done
    ]
    print(f"{len(tasks)} TTT runs to execute (target {target})")
    run_tasks(tasks, Path(out), workers=args.workers)


if __name__ == "__main__":
    main()
