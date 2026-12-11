# T2 — Differential Evolution for the RCPSP

Assignment 2 of the Meta-heuristics course (PPGI/UFES, 2026/2): the metaheuristic presented in the
seminar, **Differential Evolution (DE)**, adapted to the **Resource-Constrained Project Scheduling
Problem (RCPSP)** and evaluated on PSPLIB instances (j30, j60, j120). Every algorithm (parser, schedule
generation, local improvement, DE, TTT analysis) is implemented from scratch in Python with NumPy only.

## Algorithm

| Component | Choice |
|---|---|
| Representation | random keys: one priority in [0, 1] per real activity |
| Decoder | Serial Schedule Generation Scheme (SSGS); every decoded schedule is feasible, fitness = makespan |
| Local improvement | forward-backward improvement (double justification) with Lamarckian write-back of the keys |
| DE strategy | DE/rand/1/bin, bounce-back bound handling, greedy one-to-one selection accepting ties |
| Diversification | partial restart (keep 10% elite) after 20 generations without improvement |
| Stopping criteria | max generations **or** generations without improvement (+ time limit in calibration, target in TTT runs) |
| Calibrated parameters | NP ∈ {20, 50, 100}, F ∈ {0.3, 0.5, 0.9}, CR ∈ {0.1, 0.5, 0.9} |

## Structure

```
T2/
├── enunciado/                 # assignment statement and RCPSP description
├── referencias/               # DE references (Storn & Price 1997, DE survey 2025)
├── instancias/                # PSPLIB subset used (j30: 26, j60: 26, j120: 3) + best_known.csv
├── src/rcpsp_de/
│   ├── instance.py            # PSPLIB .sm parser and Instance model (CPM helpers)
│   ├── schedule.py            # random keys -> activity list, serial SGS, FBI, feasibility validator
│   ├── de.py                  # DEConfig + DifferentialEvolution
│   ├── experiment.py          # single run, parallel pool, resumable CSV output
│   └── ttt.py                 # time-to-target distribution and shifted-exponential fit
├── scripts/                   # download, calibration, experiments, TTT, equal-time ablation, paper figures
├── tests/                     # pytest suite
├── resultados/                # CSVs, per-run histories, tables and figures
├── analise.ipynb              # tables and plots built from resultados/
├── artigo/                    # paper (LaTeX, SBC template), figures, generated tables and PDF
└── apresentacao/              # slides (.pptx, editable)
```

## How to run

Requires [uv](https://docs.astral.sh/uv/). All commands run from `T2/`.

```bash
uv sync
uv run pytest                                    # unit tests
uv run python scripts/download_instances.py      # PSPLIB files -> instancias/ (raw files in data/, git-ignored)
uv run python scripts/run_calibration.py         # 27 combinations x 3 instances x 180 s (4 parallel workers)
uv run python scripts/run_experiments.py         # best combination, 5 runs per instance
uv run python scripts/run_ttt.py --instance j601_2 --runs 200
uv run python scripts/run_experiments.py --no-fbi --output resultados/experimentos_sem_fbi.csv   # ablation
uv run python scripts/run_equal_time.py          # pure DE on j120 with the same time budget (180 s)
uv run jupyter lab analise.ipynb                 # tables and figures
uv run python scripts/make_figures.py            # paper figures and LaTeX table bodies (artigo/)
cd artigo && tectonic main.tex                   # build the paper
```

All scripts are resumable: rows already in the output CSV are skipped. Seeds are derived from the run
identifiers, so results are reproducible. Calibration uses 4 workers because the test machine has 4
performance cores. With more workers, some time-limited runs would land on slower cores.

## Results

**Calibration** (27 combinations × {j301_1, j603_6, j1201_1}, 180 s each): every combination reaches the
optimum on j301_1 (43) and j603_6 (57), so j1201_1 decides. The selected configuration, **NP = 20, F = 0.5,
CR = 0.1**, is the only one that reached the best known value of j1201_1 (105). Each combination was run once.

**Final experiments** (5 runs per instance, max 2000 generations or 500 without improvement, Apple M4, 4 parallel workers):

| Set | Instances | Runs at optimum | mean gapMin | mean gapAvg | mean time to best (s) |
|---|---|---|---|---|---|
| j30 | 26 | 130 / 130 | 0.00% | 0.00% | 0.06 |
| j60 | 26 | 125 / 130 | 0.05% | 0.05% | 0.26 |
| j120 | 3 | 0 / 15 | 1.20% | 1.73% | 61.3 |

The only j60 miss is j601_7 (73 vs. optimum 72 in all runs). Convergence and TTT plots use **j601_2**,
where the optimum (68) is reached in every run, but only after several generations. In 200 TTT runs, the
median time to target was 1.0 s, and the times fit a shifted exponential (μ ≈ 0.12 s, λ ≈ 1.15 s).
Full tables are in `resultados/tabelas/`, and figures are in `resultados/figuras/`.

**Effect of the justification (ablation).** With the same parameters and stopping criteria, pure DE
(no FBI, no Lamarckian write-back) reaches the optimum in 126/130 j30 runs and 111/130 j60 runs, and
its mean j120 gaps rise to 7.33% (Min5) and 9.33% (Avg5). Given 180 s per run on j120 (close to the 186 s mean run time of DE+FBI), pure DE
evaluates about 102 thousand vectors per run (6.5 times the 15.6 thousand of DE+FBI) and still ends at
6.72% / 8.27%. The gain comes from the justification, not from the extra time.

## Paper and slides

`artigo/main.tex` is the paper (Portuguese, SBC template, 8 pages plus references). Its tables are
generated from the CSVs by `scripts/make_figures.py` and included with `\tabinput`, so the numbers
are never typed by hand. The slides are in `apresentacao/` as an editable PowerPoint file (23 slides
plus 3 appendix slides with the full result and calibration tables, about 35 minutes, speaker notes on
every slide).

## Notes

* Reference values: j30 proven optima (`j30opt.sm`); j60/j120 best known upper bounds (`*hrs.sm`),
  flagged as optimal when equal to the best known lower bound (`*lb.sm`). In the selected subset,
  only **j1201_1** is still open (UB 105, LB 104).
* The statement lists "j60: 23 first instances (j601_1 to j603_6)", but that range contains 26 instances
  (and includes the calibration instance j603_6). All 26 are used.
