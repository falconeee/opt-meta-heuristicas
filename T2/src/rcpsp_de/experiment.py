"""Batch execution helpers: single runs, parallel pools, resumable CSV output."""

from __future__ import annotations

import csv
import json
import os
import zlib
from multiprocessing import Pool
from pathlib import Path
from typing import Callable, Iterable

from .de import DEConfig, DifferentialEvolution
from .instance import Instance, load_best_known, load_psplib
from .schedule import validate_schedule

ROOT = Path(__file__).resolve().parents[2]
INSTANCE_DIR = ROOT / "instancias"
RESULTS_DIR = ROOT / "resultados"
BEST_KNOWN = load_best_known(INSTANCE_DIR / "best_known.csv")

# Instance subsets required by the assignment
CALIBRATION_INSTANCES = ["j301_1", "j603_6", "j1201_1"]
ALL_INSTANCES = list(BEST_KNOWN)

_instance_cache: dict[str, Instance] = {}


def load_instance(name: str) -> Instance:
    if name not in _instance_cache:
        _instance_cache[name] = load_psplib(INSTANCE_DIR / BEST_KNOWN[name]["set"] / f"{name}.sm")
    return _instance_cache[name]


def make_seed(*parts) -> int:
    """Deterministic seed derived from the run identifiers."""
    return zlib.crc32("|".join(map(str, parts)).encode())


def run_one(task: dict) -> dict:
    """Run DE once. ``task`` holds ``instance``, ``seed``, ``config`` (dict) and optional ``history_path``."""
    inst = load_instance(task["instance"])
    cfg = DEConfig(**task["config"])
    res = DifferentialEvolution(cfg).run(inst, seed=task["seed"])
    errors = validate_schedule(inst, res.best_start)
    if errors:
        raise RuntimeError(f"{inst.name}: infeasible schedule returned: {errors[:3]}")
    if res.best_makespan < BEST_KNOWN[inst.name]["lower_bound"]:
        raise RuntimeError(f"{inst.name}: makespan below the known lower bound")

    ref = BEST_KNOWN[inst.name]["best_known"]
    row = {k: v for k, v in task.items() if k not in ("config", "history_path")}
    row.update(
        best_makespan=res.best_makespan,
        best_known=ref,
        gap=(res.best_makespan - ref) / ref,
        time_to_best=round(res.time_to_best, 4),
        total_time=round(res.total_time, 4),
        generations=res.generations,
        evaluations=res.evaluations,
        restarts=res.restarts,
        stop_reason=res.stop_reason,
    )
    if task.get("history_path"):
        path = Path(task["history_path"])
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "row": row,
            "config": cfg.to_dict(),
            "history": res.history,
            "best_start": res.best_start.tolist(),
        }
        path.write_text(json.dumps(payload))
    return row


def done_keys(csv_path: Path, key: Callable[[dict], tuple]) -> set[tuple]:
    if not csv_path.exists():
        return set()
    with open(csv_path) as fh:
        return {key(r) for r in csv.DictReader(fh)}


def run_tasks(tasks: Iterable[dict], csv_path: Path, workers: int | None = None) -> None:
    """Run tasks in a process pool, appending each finished row to ``csv_path`` (resumable)."""
    tasks = list(tasks)
    if not tasks:
        print("nothing to run")
        return
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    workers = workers or os.cpu_count() or 1
    new_file = not csv_path.exists()
    with Pool(workers) as pool, open(csv_path, "a", newline="") as fh:
        writer = None
        for k, row in enumerate(pool.imap_unordered(run_one, tasks), 1):
            if writer is None:
                writer = csv.DictWriter(fh, fieldnames=list(row))
                if new_file:
                    writer.writeheader()
            writer.writerow(row)
            fh.flush()
            print(
                f"[{k}/{len(tasks)}] {row['instance']} makespan={row['best_makespan']} "
                f"(ref {row['best_known']}) t_best={row['time_to_best']:.1f}s",
                flush=True,
            )


def best_calibration(csv_path: Path | None = None) -> dict:
    """Best (NP, F, CR): lowest mean gap over the calibration instances, ties by mean time-to-best."""
    import pandas as pd

    df = pd.read_csv(csv_path or RESULTS_DIR / "calibracao.csv")
    agg = (
        df.groupby(["pop_size", "F", "CR"])
        .agg(mean_gap=("gap", "mean"), mean_time_to_best=("time_to_best", "mean"), runs=("gap", "size"))
        .reset_index()
        .sort_values(["mean_gap", "mean_time_to_best"])
    )
    best = agg.iloc[0]
    return {"pop_size": int(best.pop_size), "F": float(best.F), "CR": float(best.CR)}
