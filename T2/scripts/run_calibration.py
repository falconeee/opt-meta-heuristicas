"""Manual parameter calibration: 3 parameters x 3 levels, 180 s per run, on T = {j301_1, j603_6, j1201_1}.

Calibrated parameters: NP (population size), F (scale factor) and CR (crossover rate).
Each run stops only by the time limit. Results are appended to ``resultados/calibracao.csv``
(already finished combinations are skipped, so the script can be resumed).

Usage: ``uv run python scripts/run_calibration.py [--time-limit 180] [--workers 4]``
"""

from __future__ import annotations

import argparse
import itertools
from pathlib import Path

from rcpsp_de.de import DEConfig
from rcpsp_de.experiment import CALIBRATION_INSTANCES, RESULTS_DIR, done_keys, make_seed, run_tasks

LEVELS = {
    "pop_size": [20, 50, 100],
    "F": [0.3, 0.5, 0.9],
    "CR": [0.1, 0.5, 0.9],
}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--time-limit", type=float, default=180.0)
    ap.add_argument("--workers", type=int, default=4, help="use at most the number of performance cores")
    ap.add_argument("--output", default=str(RESULTS_DIR / "calibracao.csv"))
    args = ap.parse_args()

    out = Path(args.output)
    key = lambda r: (r["instance"], int(r["pop_size"]), float(r["F"]), float(r["CR"]))  # noqa: E731
    done = done_keys(out, key)

    tasks = []
    for inst in CALIBRATION_INSTANCES:
        for np_, F, CR in itertools.product(*LEVELS.values()):
            if (inst, np_, F, CR) in done:
                continue
            cfg = DEConfig(
                pop_size=np_, F=F, CR=CR, max_gen=10**9, max_gen_no_improve=10**9, time_limit=args.time_limit
            )
            tasks.append(
                {
                    "instance": inst,
                    "pop_size": np_,
                    "F": F,
                    "CR": CR,
                    "seed": make_seed("calib", inst, np_, F, CR),
                    "config": cfg.to_dict(),
                }
            )
    print(f"{len(tasks)} calibration runs to execute")
    run_tasks(tasks, out, workers=args.workers)


if __name__ == "__main__":
    main()
