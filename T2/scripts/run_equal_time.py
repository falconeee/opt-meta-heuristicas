"""Equal-time ablation: pure DE (no FBI) on the j120 instances with a 180 s limit per run.

Answers whether the gain of DE+FBI comes from the justification itself or only from the extra time
it spends (DE+FBI runs took about 186 s on average on j120).

Usage: uv run python scripts/run_equal_time.py [--time-limit 180] [--runs 5]
"""

from __future__ import annotations

import argparse

from rcpsp_de.de import DEConfig
from rcpsp_de.experiment import RESULTS_DIR, best_calibration, done_keys, make_seed, run_tasks


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--time-limit", type=float, default=180.0)
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    cfg = DEConfig(**best_calibration(), max_gen=10**9, max_gen_no_improve=10**9, time_limit=args.time_limit,
                   use_fbi=False, lamarckian=False)
    out = RESULTS_DIR / "sem_fbi_tempo_igual_j120.csv"
    done = done_keys(out, lambda r: (r["instance"], int(r["run"])))
    tasks = [
        {"instance": inst, "run": run, "seed": make_seed("equal-time", inst, run), "config": cfg.to_dict()}
        for inst in ("j1201_1", "j1201_2", "j1201_3")
        for run in range(1, args.runs + 1)
        if (inst, run) not in done
    ]
    run_tasks(tasks, out, workers=args.workers)


if __name__ == "__main__":
    main()
