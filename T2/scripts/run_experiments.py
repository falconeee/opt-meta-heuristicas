"""Final experiments: best calibrated configuration, 5 independent runs per instance.

Each run stops when the maximum number of generations or the maximum number of generations
without improving the best makespan is reached (whichever comes first). One row per run is
appended to the output CSV and the per-generation history is saved to ``resultados/historico/``.

Usage:
    uv run python scripts/run_experiments.py                      # NP/F/CR taken from calibracao.csv
    uv run python scripts/run_experiments.py --pop-size 50 --F 0.5 --CR 0.9
    uv run python scripts/run_experiments.py --no-fbi --output resultados/experimentos_sem_fbi.csv
"""

from __future__ import annotations

import argparse
from pathlib import Path

from rcpsp_de.de import DEConfig
from rcpsp_de.experiment import ALL_INSTANCES, RESULTS_DIR, best_calibration, done_keys, make_seed, run_tasks


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pop-size", type=int)
    ap.add_argument("--F", type=float)
    ap.add_argument("--CR", type=float)
    ap.add_argument("--max-gen", type=int, default=2000)
    ap.add_argument("--no-improve", type=int, default=500)
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--no-fbi", action="store_true", help="pure DE (ablation)")
    ap.add_argument("--instances", nargs="*", default=ALL_INSTANCES)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--output", default=str(RESULTS_DIR / "experimentos.csv"))
    args = ap.parse_args()

    given = {"pop_size": args.pop_size, "F": args.F, "CR": args.CR}
    params = best_calibration() if None in given.values() else {}
    params.update({k: v for k, v in given.items() if v is not None})
    cfg = DEConfig(
        **params,
        max_gen=args.max_gen,
        max_gen_no_improve=args.no_improve,
        use_fbi=not args.no_fbi,
        lamarckian=not args.no_fbi,
    )
    print("configuration:", cfg.to_dict())

    out = Path(args.output)
    tag = out.stem
    done = done_keys(out, lambda r: (r["instance"], int(r["run"])))
    tasks = [
        {
            "instance": inst,
            "run": run,
            "seed": make_seed(tag, inst, run),
            "config": cfg.to_dict(),
            "history_path": str(RESULTS_DIR / "historico" / tag / f"{inst}_run{run}.json"),
        }
        for inst in args.instances
        for run in range(1, args.runs + 1)
        if (inst, run) not in done
    ]
    # longest instances first for better load balancing
    tasks.sort(key=lambda t: -len(t["instance"]))
    print(f"{len(tasks)} runs to execute")
    run_tasks(tasks, out, workers=args.workers)


if __name__ == "__main__":
    main()
