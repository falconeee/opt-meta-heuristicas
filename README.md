# Optimization and Meta-heuristics — PPGI/UFES

Work done in the **Meta-heuristics (2026/2)** course of the **Graduate Program in Computer Science
(PPGI)** at the **Federal University of Espírito Santo (UFES)**, as part of the Master's in Computer
Science.

Each folder is one course activity and is self-contained: statement, references, code, instances,
results, paper and slides. The papers, slides and notebooks are in Portuguese.

| Folder | Activity | Problem | Techniques | Main result |
|---|---|---|---|---|
| [`Seminario/`](Seminario/) | Activity S (seminar) | 2D Rastrigin function | Differential Evolution (DE/rand/1/bin) with pymoo | Global minimum found, error ≈ 10⁻¹⁵ in 100 generations |
| [`T1/`](T1/) | Assignment 1 | *Splitwise* (minimum number of transactions) | Greedy and randomized constructive heuristics, first/best-improvement local search | Local search cuts 6.5% of the transactions on average, up to 27% |
| [`T2/`](T2/) | Assignment 2 | Resource-Constrained Project Scheduling Problem (RCPSP) | Differential Evolution over random keys + forward-backward improvement, from scratch | Optimum in 255 of 260 runs on j30/j60; 1.2% mean gap on j120 |

## Deliverables

| Activity | Statement | Code | Paper | Slides |
|---|---|---|---|---|
| Seminar | [PDF](Seminario/enunciado/AtividadeS.pdf) | [notebook](Seminario/implementacao/de_rastrigin.ipynb) | [PDF](Seminario/artigo/Artigo%20ED%20-%20Gabriel%20Falcone.pdf) · [LaTeX](Seminario/artigo/main.tex) | [PPTX](Seminario/apresentacao/Uma_introducao_a_Evolucao_Diferencial.pptx) |
| T1 | [PDF](T1/enunciado/Atividade_T1_MH_2026_2.pdf) | [notebook](T1/T1_Splitwise_Gabriel_Falcone.ipynb) | not required | [PPTX](T1/apresentacao/T1_Splitwise_Apresentacao.pptx) |
| T2 | [PDF](T2/enunciado/Atividade-T2-2026-2.pdf) · [RCPSP](T2/enunciado/RCPSP.pdf) | [package](T2/src/rcpsp_de/) · [scripts](T2/scripts/) · [notebook](T2/analise.ipynb) | [PDF](T2/artigo/Artigo%20ED%20RCPSP%20-%20Gabriel%20Falcone.pdf) · [LaTeX](T2/artigo/main.tex) | [PPTX](T2/apresentacao/Apresentacao%20T2%20-%20Gabriel%20Falcone.pptx) |

---

## Repository structure

The same folder names are used in every activity: `enunciado/` (statement), `referencias/`
(reference papers), `instancias/` (problem instances), `resultados/` (results), `artigo/` (paper) and
`apresentacao/` (slides).

```
.
├── Seminario/                         # Activity S: seminar on Differential Evolution
│   ├── enunciado/
│   ├── referencias/                   # Storn & Price (1997), DE survey (2025)
│   ├── implementacao/                 # uv project: notebook, figures, GIF and resultados.json
│   ├── artigo/                        # paper (LaTeX, SBC template), figures and PDF
│   └── apresentacao/                  # slides (.pptx)
│       └── imagens/                   # equations, diagrams and figures used in the slides
│
├── T1/                                # Assignment 1: Splitwise
│   ├── enunciado/
│   ├── T1_Splitwise_Gabriel_Falcone.ipynb
│   ├── instancias/                    # 32 instances (20 to 1500 people)
│   ├── resultados/                    # consolidated table (CSV) and plot
│   └── apresentacao/                  # slides (.pptx)
│
└── T2/                                # Assignment 2: DE for the RCPSP (details in T2/README.md)
    ├── enunciado/                     # statement and RCPSP description
    ├── referencias/                   # Storn & Price (1997), DE survey (2025)
    ├── instancias/                    # PSPLIB subset (j30, j60, j120) and best known values
    ├── src/rcpsp_de/                  # parser, schedule decoder, DE, experiment and TTT helpers
    ├── scripts/, tests/               # calibration, experiments, TTT, figures; pytest suite
    ├── resultados/                    # CSVs, run histories, tables and figures
    ├── analise.ipynb                  # tables and plots
    ├── artigo/                        # paper (LaTeX, SBC template), figures, tables and PDF
    └── apresentacao/                  # slides (.pptx)
```

---

## Seminar — An introduction to Differential Evolution

Seminar (slides + a 4-to-6-page paper in the SBC template) on **Differential Evolution (DE)**,
a population-based meta-heuristic for continuous optimization proposed by Storn and Price (1995/1997).

- **Content:** history and state of the art, applications, the classic **DE/rand/1/bin** algorithm
  (differential mutation, binomial crossover and greedy selection), pseudocode, variants
  (`best/1`, `rand/1`, `best/2`, `current-to-best/1`), the role of the parameters $NP$, $F$ and $CR$, and the
  balance between diversification and intensification.
- **Application example:** minimizing the **2D Rastrigin function** (121 local minima in the
  domain $[-5.12;\ 5.12]^2$) with the [pymoo](https://pymoo.org) library, configured to
  faithfully reproduce the original DE ($NP=20$, $F=0.5$, $CR=0.9$, without the extra polynomial mutation).
- **Result:** DE finds the global minimum $f(0,0)=0$ (error $\approx 10^{-15}$ in 100 generations,
  $f<10^{-6}$ from generation 61 on). The notebook also produces a step-by-step numerical example of
  one generation, the population's evolution over the function landscape, convergence curves and an
  animation (GIF) used in the slides.

### How to run

The environment is managed with [uv](https://docs.astral.sh/uv/) (Python ≥ 3.12):

```bash
cd Seminario/implementacao
uv sync
uv run jupyter lab de_rastrigin.ipynb
```

The notebook rewrites `figuras/` and `resultados.json`. The paper can be compiled from
`Seminario/artigo/main.tex` (for example, on Overleaf or with `pdflatex` + `bibtex`).

---

## T1 — The *Splitwise* problem: constructive heuristics and local search

Given a group of people with net balances (summing to zero), the *Splitwise* problem consists of
settling every debt with the **smallest possible number of transactions**.

- **Modeling:** the optimal value is $f^* = n' - k_{\max}$, where $k_{\max}$ is the largest number of
  zero-sum groups the people can be partitioned into. The solution is represented as a
  **permutation** decoded as a chain of transfers — every permutation is feasible and every partition
  is representable.
- **Constructive algorithms:**
  - **ACG** (greedy) — picks the candidate that leaves the group's residual closest to zero;
  - **ACR** (randomized) — same greedy function with a restricted candidate list (RCL, $k=3$).
- **Local search:** **swap** neighborhood with **incremental** evaluation in
  $O(\log n')$ per neighbor, using the **first-improvement (BL_FI)** and
  **best-improvement (BL_BI)** strategies, starting from ACG and ACR.
- **Experiments:** 32 instances (from 20 to 1500 people). Local search reduces the number of
  transactions by 6.5% on average starting from ACG, reaching ~27% on instances with large groups of
  small values. Full results in
  [`T1/resultados/tabela_resultados.csv`](T1/resultados/tabela_resultados.csv) and in the plot
  [`grafico_construtivo_vs_bl.png`](T1/resultados/grafico_construtivo_vs_bl.png).

### How to run

Dependencies: `numpy`, `pandas`, `matplotlib`. Run the notebook from the `T1/` folder
(it reads `instancias/` and writes to `resultados/`):

```bash
cd T1
pip install numpy pandas matplotlib jupyter
jupyter lab T1_Splitwise_Gabriel_Falcone.ipynb
```

The notebook also works on Google Colab (there is a cell to upload `instancias.zip`).

---

## T2 — Differential Evolution for the RCPSP

The metaheuristic from the seminar, adapted to the **Resource-Constrained Project Scheduling Problem**:
schedule the activities of a project, respecting precedence and limited resources, so that the project
finishes as early as possible (minimum makespan).

- **Representation:** one real-valued priority (random key) per activity. A serial schedule generation
  scheme turns the keys into a schedule, so every individual is feasible.
- **Algorithm:** DE/rand/1/bin, with **forward-backward improvement** applied to every schedule, its
  result written back to the keys, and a partial restart when the search stagnates. Everything is
  implemented from scratch with NumPy only.
- **Calibration:** 27 combinations of $NP$, $F$ and $CR$ on 3 instances, 180 s each. Selected:
  $NP=20$, $F=0.5$, $CR=0.1$.
- **Experiments:** 55 PSPLIB instances, 5 runs each, stopping at 2000 generations or 500 without
  improvement.

| Set | Instances | Runs at the optimum | Mean gap (best of 5) | Mean gap (average of 5) |
|---|---|---|---|---|
| j30 | 26 | 130 / 130 | 0.00% | 0.00% |
| j60 | 26 | 125 / 130 | 0.05% | 0.05% |
| j120 | 3 | 0 / 15 | 1.20% | 1.73% |

- **Effect of the local improvement:** without it, the j120 gaps rise to 7.33% and 9.33%, and giving pure
  DE a similar run time still leaves 6.72% and 8.27%.

### How to run

```bash
cd T2
uv sync
uv run pytest                     # unit tests
uv run jupyter lab analise.ipynb  # tables and figures from the stored results
```

The commands that repeat the calibration and the experiments, plus the full results, are in
[`T2/README.md`](T2/README.md).

---

## Author

**Gabriel Falcone** — Master's in Computer Science, PPGI/UFES.
