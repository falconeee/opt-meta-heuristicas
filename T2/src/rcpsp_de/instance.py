"""RCPSP instance model and PSPLIB ``.sm`` parser.

Activities are indexed from 0 to ``n_jobs - 1``; activity 0 is the dummy source and
``n_jobs - 1`` the dummy sink (PSPLIB numbers them 1 and n+2).
"""

from __future__ import annotations

import csv
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np


@dataclass
class Instance:
    name: str
    durations: np.ndarray  # (n_jobs,) int
    demands: np.ndarray  # (n_jobs, n_resources) int
    capacities: np.ndarray  # (n_resources,) int
    successors: list[list[int]]
    predecessors: list[list[int]] = field(init=False)
    topo_order: list[int] = field(init=False)
    horizon: int = field(init=False)

    def __post_init__(self) -> None:
        n = self.n_jobs
        self.predecessors = [[] for _ in range(n)]
        for i, succ in enumerate(self.successors):
            for j in succ:
                self.predecessors[j].append(i)
        self.topo_order = self._topological_order()
        self.horizon = int(self.durations.sum())

    @property
    def n_jobs(self) -> int:
        return len(self.durations)

    @property
    def n_resources(self) -> int:
        return len(self.capacities)

    def _topological_order(self) -> list[int]:
        indeg = [len(p) for p in self.predecessors]
        queue = deque(i for i in range(self.n_jobs) if indeg[i] == 0)
        order = []
        while queue:
            i = queue.popleft()
            order.append(i)
            for j in self.successors[i]:
                indeg[j] -= 1
                if indeg[j] == 0:
                    queue.append(j)
        if len(order) != self.n_jobs:
            raise ValueError(f"{self.name}: precedence graph has a cycle")
        return order

    def earliest_starts(self) -> np.ndarray:
        """Earliest start times ignoring resources (CPM forward pass)."""
        es = np.zeros(self.n_jobs, dtype=int)
        for i in self.topo_order:
            for j in self.successors[i]:
                es[j] = max(es[j], es[i] + self.durations[i])
        return es

    def latest_finishes(self) -> np.ndarray:
        """Latest finish times w.r.t. the critical-path length (CPM backward pass)."""
        cp = int(self.earliest_starts()[-1])
        lf = np.full(self.n_jobs, cp, dtype=int)
        for i in reversed(self.topo_order):
            for j in self.successors[i]:
                lf[i] = min(lf[i], lf[j] - self.durations[j])
        return lf

    def critical_path_length(self) -> int:
        return int(self.earliest_starts()[-1])


def load_psplib(path: str | Path) -> Instance:
    """Parse a single-mode PSPLIB file (j30/j60/j90/j120 ``.sm``)."""
    path = Path(path)
    lines = path.read_text().splitlines()

    n_jobs = None
    n_res = None
    for line in lines:
        if line.startswith("jobs (incl. supersource/sink )"):
            n_jobs = int(line.split(":")[1])
        elif line.strip().startswith("- renewable"):
            n_res = int(line.split(":")[1].split()[0])
    if n_jobs is None or n_res is None:
        raise ValueError(f"{path}: missing header information")

    def section_start(title: str) -> int:
        for k, line in enumerate(lines):
            if line.startswith(title):
                return k
        raise ValueError(f"{path}: section {title!r} not found")

    successors: list[list[int]] = [[] for _ in range(n_jobs)]
    k = section_start("PRECEDENCE RELATIONS:") + 2
    for _ in range(n_jobs):
        parts = list(map(int, lines[k].split()))
        job, n_succ = parts[0] - 1, parts[2]
        successors[job] = [s - 1 for s in parts[3 : 3 + n_succ]]
        k += 1

    durations = np.zeros(n_jobs, dtype=int)
    demands = np.zeros((n_jobs, n_res), dtype=int)
    k = section_start("REQUESTS/DURATIONS:") + 3
    for _ in range(n_jobs):
        parts = list(map(int, lines[k].split()))
        job = parts[0] - 1
        durations[job] = parts[2]
        demands[job] = parts[3 : 3 + n_res]
        k += 1

    k = section_start("RESOURCEAVAILABILITIES:") + 2
    capacities = np.array(list(map(int, lines[k].split()))[:n_res], dtype=int)

    return Instance(path.stem, durations, demands, capacities, successors)


def load_best_known(path: str | Path) -> dict[str, dict]:
    """Read ``best_known.csv`` into ``{instance: {best_known, lower_bound, is_optimal, set}}``."""
    with open(path) as fh:
        return {
            row["instance"]: {
                "set": row["set"],
                "best_known": int(row["best_known"]),
                "lower_bound": int(row["lower_bound"]),
                "is_optimal": bool(int(row["is_optimal"])),
            }
            for row in csv.DictReader(fh)
        }
