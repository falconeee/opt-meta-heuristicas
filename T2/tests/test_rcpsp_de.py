from pathlib import Path

import numpy as np
import pytest

from rcpsp_de.de import DEConfig, DifferentialEvolution
from rcpsp_de.instance import Instance, load_psplib
from rcpsp_de.schedule import decode, fbi, keys_to_list, list_to_keys, makespan, validate_schedule
from rcpsp_de.ttt import fit_shifted_exponential, ttt_points

INSTANCES = Path(__file__).resolve().parents[1] / "instancias"


@pytest.fixture(scope="module")
def j301_1() -> Instance:
    return load_psplib(INSTANCES / "j30" / "j301_1.sm")


@pytest.fixture
def toy() -> Instance:
    """Three-activity example (A -> C, A and B compete for the single resource).

    Jobs: 0 source, 1 A (d=3, r=2), 2 B (d=2, r=2), 3 C (d=2, r=1), 4 sink; capacity 3.
    """
    return Instance(
        name="toy",
        durations=np.array([0, 3, 2, 2, 0]),
        demands=np.array([[0], [2], [2], [1], [0]]),
        capacities=np.array([3]),
        successors=[[1, 2], [3], [4], [4], []],
    )


def test_parser_j301_1(j301_1):
    assert j301_1.n_jobs == 32
    assert j301_1.n_resources == 4
    assert j301_1.capacities.tolist() == [12, 13, 4, 12]
    assert j301_1.successors[0] == [1, 2, 3]
    assert j301_1.durations[1] == 8 and j301_1.demands[1].tolist() == [4, 0, 0, 0]
    assert j301_1.topo_order[0] == 0 and j301_1.topo_order[-1] == 31
    assert j301_1.critical_path_length() == 38


def test_toy_decode(toy):
    # A before B -> A[0,3), B and C in parallel [3,5) -> makespan 5
    start, ms, order = decode(toy, np.array([0.9, 0.5, 0.1]))
    assert ms == 5 and start.tolist() == [0, 0, 3, 3, 5]
    assert not validate_schedule(toy, start)
    # B before A -> B[0,2), A[2,5), C[5,7) -> makespan 7, then FBI cannot beat 5
    start, ms, _ = decode(toy, np.array([0.1, 0.9, 0.5]))
    assert ms == 7
    _, ms_fbi, _ = fbi(toy, start)
    assert 5 <= ms_fbi <= 7


def test_validator_detects_violations(toy):
    assert any("precedence" in e for e in validate_schedule(toy, np.array([0, 0, 3, 2, 5])))
    assert any("resource" in e for e in validate_schedule(toy, np.array([0, 0, 0, 3, 5])))


def test_activity_list_is_precedence_feasible(j301_1):
    rng = np.random.default_rng(0)
    order = keys_to_list(j301_1, rng.random(30))
    pos = {j: k for k, j in enumerate(order)}
    assert sorted(order) == list(range(32))
    for i, succ in enumerate(j301_1.successors):
        assert all(pos[i] < pos[j] for j in succ)


@pytest.mark.parametrize("name", ["j30/j301_1", "j60/j601_7", "j120/j1201_1"])
def test_fbi_valid_and_never_worse(name):
    inst = load_psplib(INSTANCES / f"{name}.sm")
    rng = np.random.default_rng(1)
    for _ in range(20):
        start, ms, _ = decode(inst, rng.random(inst.n_jobs - 2))
        assert not validate_schedule(inst, start)
        start2, ms2, order = fbi(inst, start)
        assert not validate_schedule(inst, start2)
        assert ms2 <= ms == makespan(inst, start)
        if order is not None:  # Lamarckian keys reproduce the improved schedule
            assert decode(inst, list_to_keys(inst, order))[1] == ms2


def test_de_finds_optimum_j301_1(j301_1):
    cfg = DEConfig(pop_size=20, max_gen=30, max_gen_no_improve=30)
    res = DifferentialEvolution(cfg).run(j301_1, seed=0)
    assert res.best_makespan == 43
    assert not validate_schedule(j301_1, res.best_start)
    assert res.history[0][0] == 0 and all(b >= 43 for _, b, _ in res.history)
    assert [b for _, b, _ in res.history] == sorted((b for _, b, _ in res.history), reverse=True)


def test_de_stops_on_target_and_is_reproducible(j301_1):
    cfg = DEConfig(pop_size=10, max_gen=50, target=60)
    a = DifferentialEvolution(cfg).run(j301_1, seed=3)
    b = DifferentialEvolution(cfg).run(j301_1, seed=3)
    assert a.stop_reason == "target" and a.best_makespan <= 60
    assert a.best_makespan == b.best_makespan and a.generations == b.generations


def test_ttt_helpers():
    rng = np.random.default_rng(0)
    times = 2.0 + rng.exponential(5.0, 400)
    t, p = ttt_points(times)
    assert np.all(np.diff(t) >= 0) and p[0] > 0 and p[-1] < 1
    mu, lam = fit_shifted_exponential(times)
    assert abs(mu - 2.0) < 1.0 and abs(lam - 5.0) < 1.0


def test_history_includes_restart_improvements():
    # frequent restarts: every history entry must already include what the restart found
    # (with the history recorded before the restart, j601_2 seed 12 ended at 72 while the best was 71)
    inst = load_psplib(INSTANCES / "j60" / "j601_2.sm")
    cfg = DEConfig(pop_size=10, max_gen=10, max_gen_no_improve=10, restart_after=1)
    for seed in (2, 12, 14):
        res = DifferentialEvolution(cfg).run(inst, seed=seed)
        bests = [b for _, b, _ in res.history]
        assert res.history[-1][1] == res.best_makespan
        assert bests == sorted(bests, reverse=True)
        assert [g for g, _, _ in res.history] == list(range(res.generations + 1))
