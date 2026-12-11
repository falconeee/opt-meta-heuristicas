"""Schedule construction for the RCPSP.

* ``keys_to_list``  — random-key vector -> precedence-feasible activity list.
* ``serial_sgs``    — Serial Schedule Generation Scheme over an activity list.
* ``decode``        — keys -> (start times, makespan, activity list).
* ``fbi``           — forward-backward improvement (double justification).
* ``validate_schedule`` — independent feasibility check.

Random keys cover only the real activities (dummy source/sink excluded): ``keys[j - 1]`` is the
priority of activity ``j``; a higher key means the activity is scheduled earlier.
"""

from __future__ import annotations

import heapq

import numpy as np

from .instance import Instance


class _Network:
    """Pre-processed arrays of an instance (forward or time-reversed) for fast scheduling."""

    def __init__(self, inst: Instance, reverse: bool = False) -> None:
        self.n = inst.n_jobs
        self.dur = inst.durations.tolist()
        self.demand = inst.demands
        self.capacities = inst.capacities
        # "predecessors" in the scheduling direction
        self.preds = inst.successors if reverse else inst.predecessors
        self.succs = inst.predecessors if reverse else inst.successors
        # rows of the capacity profile; serial SGS never exceeds the sum of durations
        self.length = inst.horizon + int(inst.durations.max()) + 1
        # resources actually used by each activity (skip zero-demand columns)
        self.used = [np.flatnonzero(inst.demands[j]) for j in range(self.n)]
        self.req = [inst.demands[j, self.used[j]] for j in range(self.n)]


def _cache(inst: Instance) -> tuple[_Network, _Network, dict[int, int]]:
    cached = getattr(inst, "_sgs_cache", None)
    if cached is None:
        rank = {j: r for r, j in enumerate(inst.topo_order)}
        cached = (_Network(inst), _Network(inst, reverse=True), rank)
        inst._sgs_cache = cached  # type: ignore[attr-defined]
    return cached


def full_priorities(inst: Instance, keys: np.ndarray) -> np.ndarray:
    """Extend real-activity keys with dummy priorities (source first, sink last)."""
    prio = np.empty(inst.n_jobs)
    prio[0] = np.inf
    prio[-1] = -np.inf
    prio[1:-1] = keys
    return prio


def keys_to_list(inst: Instance, keys: np.ndarray) -> list[int]:
    """Build a precedence-feasible activity list: always take the eligible activity with the highest key."""
    net, _, _ = _cache(inst)
    prio = full_priorities(inst, keys).tolist()
    remaining = [len(p) for p in net.preds]
    heap = [(-prio[0], 0)]
    order: list[int] = []
    while heap:
        _, j = heapq.heappop(heap)
        order.append(j)
        for s in net.succs[j]:
            remaining[s] -= 1
            if remaining[s] == 0:
                heapq.heappush(heap, (-prio[s], s))
    return order


def _sgs(net: _Network, order: list[int]) -> list[int]:
    """Serial SGS: schedule each activity of ``order`` at its earliest precedence- and resource-feasible start."""
    avail = np.tile(net.capacities, (net.length, 1))
    start = [0] * net.n
    finish = [0] * net.n
    dur, preds, used, req = net.dur, net.preds, net.used, net.req
    for j in order:
        t = 0
        for p in preds[j]:
            if finish[p] > t:
                t = finish[p]
        d = dur[j]
        cols = used[j]
        if d > 0 and cols.size:
            r = req[j]
            while True:
                bad = (avail[t : t + d, cols] < r).any(axis=1)
                if not bad.any():
                    break
                # jump past the last conflicting period inside the window
                t += d - int(np.argmax(bad[::-1]))
            avail[t : t + d, cols] -= r
        start[j] = t
        finish[j] = t + d
    return start


def serial_sgs(inst: Instance, order: list[int]) -> np.ndarray:
    """Start times produced by the serial SGS for a precedence-feasible activity list."""
    net, _, _ = _cache(inst)
    return np.array(_sgs(net, order), dtype=int)


def makespan(inst: Instance, start: np.ndarray) -> int:
    return int(np.max(np.asarray(start) + inst.durations))


def decode(inst: Instance, keys: np.ndarray) -> tuple[np.ndarray, int, list[int]]:
    """Random keys -> (start times, makespan, activity list)."""
    order = keys_to_list(inst, keys)
    start = serial_sgs(inst, order)
    return start, makespan(inst, start), order


def _justify_right(inst: Instance, start: np.ndarray) -> np.ndarray:
    """Backward pass: shift every activity as late as possible (keeping the makespan bound)."""
    _, rnet, rank = _cache(inst)
    finish = start + inst.durations
    order = sorted(range(inst.n_jobs), key=lambda j: (-finish[j], -rank[j]))
    rstart = np.array(_sgs(rnet, order), dtype=int)  # start times in reversed time
    horizon = int(np.max(rstart + inst.durations))
    return horizon - rstart - inst.durations


def _justify_left(inst: Instance, start: np.ndarray) -> tuple[np.ndarray, list[int]]:
    """Forward pass: re-schedule in increasing start-time order as early as possible."""
    net, _, rank = _cache(inst)
    order = sorted(range(inst.n_jobs), key=lambda j: (start[j], rank[j]))
    return np.array(_sgs(net, order), dtype=int), order


def fbi(
    inst: Instance, start: np.ndarray, max_passes: int = 10
) -> tuple[np.ndarray, int, list[int] | None]:
    """Forward-backward improvement (double justification, Valls et al. 2005).

    Repeats backward + forward justification while the makespan improves. Returns the best
    schedule, its makespan and the activity list whose serial SGS reproduces it
    (``None`` when no pass improved the input schedule).
    """
    best_start = np.asarray(start)
    best_ms = makespan(inst, best_start)
    best_order = None
    for _ in range(max_passes):
        right = _justify_right(inst, best_start)
        left, order = _justify_left(inst, right)
        ms = makespan(inst, left)
        if ms < best_ms:
            best_start, best_ms, best_order = left, ms, order
        else:
            break
    return best_start, best_ms, best_order


def list_to_keys(inst: Instance, order: list[int]) -> np.ndarray:
    """Random keys that make ``keys_to_list`` reproduce ``order`` (Lamarckian write-back)."""
    n_real = inst.n_jobs - 2
    keys = np.empty(n_real)
    pos = 0
    for j in order:
        if 0 < j < inst.n_jobs - 1:
            keys[j - 1] = 1.0 - pos / max(n_real - 1, 1)
            pos += 1
    return keys


def validate_schedule(inst: Instance, start: np.ndarray) -> list[str]:
    """Return a list of violated constraints (empty list = feasible). Independent of the SGS code."""
    start = np.asarray(start, dtype=int)
    errors = []
    if len(start) != inst.n_jobs:
        return [f"expected {inst.n_jobs} start times, got {len(start)}"]
    if (start < 0).any():
        errors.append("negative start time")
    for i in range(inst.n_jobs):
        for j in inst.successors[i]:
            if start[i] + inst.durations[i] > start[j]:
                errors.append(f"precedence {i + 1}->{j + 1} violated")
    ms = int(np.max(start + inst.durations))
    usage = np.zeros((ms + 1, inst.n_resources), dtype=int)
    for j in range(inst.n_jobs):
        usage[start[j] : start[j] + inst.durations[j]] += inst.demands[j]
    over = np.argwhere(usage > inst.capacities)
    for t, k in over[:5]:
        errors.append(f"resource {k + 1} over capacity at period {t}")
    return errors
