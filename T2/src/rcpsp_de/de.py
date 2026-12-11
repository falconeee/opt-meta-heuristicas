"""Differential Evolution (DE/rand/1/bin) over random keys for the RCPSP.

Each individual is a vector of priorities in [0, 1] (one per real activity). It is decoded by the
serial SGS and, optionally, improved by forward-backward improvement (FBI); with Lamarckian
learning the improved schedule is written back into the individual's keys.
"""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field

import numpy as np

from .instance import Instance
from .schedule import decode, fbi, list_to_keys


@dataclass
class DEConfig:
    pop_size: int = 50  # NP
    F: float = 0.5  # differential weight (scale factor)
    CR: float = 0.9  # crossover rate
    strategy: str = "rand/1"  # "rand/1", "best/1" or "current-to-best/1"
    max_gen: int = 1000  # stop: maximum number of generations (iterations)
    max_gen_no_improve: int = 200  # stop: generations without improving the best makespan
    time_limit: float | None = None  # stop: wall-clock seconds (calibration)
    target: int | None = None  # stop: makespan <= target (TTT runs)
    use_fbi: bool = True  # apply forward-backward improvement to every decoded vector
    lamarckian: bool = True  # write the FBI schedule back into the keys
    seed_lft: bool = False  # seed one individual with the latest-finish-time priority rule
    restart_after: int | None = 20  # diversification: stagnant generations before a partial restart
    restart_keep: float = 0.1  # fraction of the best individuals kept on a restart

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class DEResult:
    instance: str
    best_makespan: int
    best_start: np.ndarray
    best_keys: np.ndarray
    generations: int
    evaluations: int
    time_to_best: float
    total_time: float
    stop_reason: str
    restarts: int = 0
    history: list[tuple[int, int, float]] = field(default_factory=list)  # (generation, best, seconds)


class DifferentialEvolution:
    def __init__(self, config: DEConfig | None = None) -> None:
        self.cfg = config or DEConfig()

    # ------------------------------------------------------------------ evaluation
    def _evaluate(self, inst: Instance, keys: np.ndarray) -> tuple[int, np.ndarray, np.ndarray]:
        """Decode keys; return (makespan, start times, possibly updated keys)."""
        start, ms, _ = decode(inst, keys)
        if self.cfg.use_fbi:
            start2, ms2, order = fbi(inst, start)
            if order is not None:
                start, ms = start2, ms2
                if self.cfg.lamarckian:
                    keys = list_to_keys(inst, order)
        return ms, start, keys

    def _initial_population(self, inst: Instance, rng: np.random.Generator) -> np.ndarray:
        dim = inst.n_jobs - 2
        pop = rng.random((self.cfg.pop_size, dim))
        if self.cfg.seed_lft:
            lf = inst.latest_finishes()[1:-1].astype(float)
            # smaller latest finish time -> higher priority; tiny noise breaks ties
            pop[0] = 1.0 - (lf - lf.min()) / max(lf.max() - lf.min(), 1.0)
            pop[0] = np.clip(pop[0] + rng.uniform(-1e-6, 1e-6, dim), 0.0, 1.0)
        return pop

    # ------------------------------------------------------------------ operators
    def _mutant(self, pop: np.ndarray, i: int, best: int, rng: np.random.Generator) -> np.ndarray:
        n = len(pop)
        F = self.cfg.F
        r1, r2, r3 = rng.choice([k for k in range(n) if k != i], size=3, replace=False)
        if self.cfg.strategy == "rand/1":
            return pop[r1] + F * (pop[r2] - pop[r3])
        if self.cfg.strategy == "best/1":
            return pop[best] + F * (pop[r1] - pop[r2])
        if self.cfg.strategy == "current-to-best/1":
            return pop[i] + F * (pop[best] - pop[i]) + F * (pop[r1] - pop[r2])
        raise ValueError(f"unknown strategy {self.cfg.strategy!r}")

    @staticmethod
    def _bounce_back(v: np.ndarray, x: np.ndarray, rng: np.random.Generator) -> np.ndarray:
        """Bring out-of-range components back into [0, 1] between the bound and the target value."""
        low, high = v < 0.0, v > 1.0
        if low.any():
            v[low] = x[low] * rng.random(low.sum())
        if high.any():
            v[high] = x[high] + (1.0 - x[high]) * rng.random(high.sum())
        return v

    def _crossover(self, x: np.ndarray, v: np.ndarray, rng: np.random.Generator) -> np.ndarray:
        """Binomial crossover with one forced component from the mutant."""
        mask = rng.random(len(x)) < self.cfg.CR
        mask[rng.integers(len(x))] = True
        return np.where(mask, v, x)

    # ------------------------------------------------------------------ main loop
    def run(self, inst: Instance, seed: int | None = None) -> DEResult:
        cfg = self.cfg
        if cfg.pop_size < 4:
            raise ValueError("DE needs at least 4 individuals")
        rng = np.random.default_rng(seed)
        t0 = time.perf_counter()

        def elapsed() -> float:
            return time.perf_counter() - t0

        pop = self._initial_population(inst, rng)
        fit = np.empty(cfg.pop_size, dtype=int)
        starts: list[np.ndarray] = [None] * cfg.pop_size  # type: ignore[list-item]
        for i in range(cfg.pop_size):
            fit[i], starts[i], pop[i] = self._evaluate(inst, pop[i])
        evaluations = cfg.pop_size

        best = int(np.argmin(fit))
        best_ms, best_start, best_keys = int(fit[best]), starts[best], pop[best].copy()
        time_to_best = elapsed()
        history = [(0, best_ms, time_to_best)]
        gen, last_improve, stop_reason = 0, 0, "max_gen"
        last_restart, restarts = 0, 0

        def target_hit() -> bool:
            return cfg.target is not None and best_ms <= cfg.target

        if target_hit():
            stop_reason = "target"
        else:
            while gen < cfg.max_gen:
                gen += 1
                new_pop = pop.copy()
                for i in range(cfg.pop_size):
                    v = self._bounce_back(self._mutant(pop, i, best, rng), pop[i], rng)
                    u = self._crossover(pop[i], v, rng)
                    ms, st, u = self._evaluate(inst, u)
                    evaluations += 1
                    if ms <= fit[i]:  # greedy one-to-one selection (ties accepted)
                        new_pop[i], fit[i], starts[i] = u, ms, st
                        if ms < best_ms:
                            best_ms, best_start, best_keys = ms, st, u.copy()
                            time_to_best = elapsed()
                            last_improve = gen
                    if target_hit() or (cfg.time_limit is not None and elapsed() >= cfg.time_limit):
                        break
                pop = new_pop
                best = int(np.argmin(fit))
                if (
                    cfg.restart_after
                    and gen - max(last_improve, last_restart) >= cfg.restart_after
                    and not target_hit()
                ):
                    # partial restart: keep the elite, re-sample everyone else at random
                    last_restart = gen
                    restarts += 1
                    keep = max(1, int(round(cfg.restart_keep * cfg.pop_size)))
                    for i in np.argsort(fit, kind="stable")[keep:]:
                        pop[i] = rng.random(pop.shape[1])
                        fit[i], starts[i], pop[i] = self._evaluate(inst, pop[i])
                        evaluations += 1
                        if fit[i] < best_ms:
                            best_ms, best_start, best_keys = int(fit[i]), starts[i], pop[i].copy()
                            time_to_best = elapsed()
                            last_improve = gen
                    best = int(np.argmin(fit))
                # recorded after the restart so the entry holds the best of the whole generation
                history.append((gen, best_ms, elapsed()))
                if target_hit():
                    stop_reason = "target"
                    break
                if cfg.time_limit is not None and elapsed() >= cfg.time_limit:
                    stop_reason = "time_limit"
                    break
                if gen - last_improve >= cfg.max_gen_no_improve:
                    stop_reason = "no_improve"
                    break

        return DEResult(
            instance=inst.name,
            best_makespan=best_ms,
            best_start=np.asarray(best_start),
            best_keys=best_keys,
            generations=gen,
            evaluations=evaluations,
            time_to_best=time_to_best,
            total_time=elapsed(),
            stop_reason=stop_reason,
            restarts=restarts,
            history=history,
        )
