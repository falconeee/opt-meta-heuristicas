"""Figures and LaTeX table bodies for the T2 paper.

Builds, from the code and the CSV/JSON results:
* artigo/figuras/exemplo_decodificacao.png  - random keys -> activity list -> serial SGS (toy instance)
* artigo/figuras/fbi_exemplo.png            - forward-backward improvement on the same toy schedule
* artigo/figuras/gantt_j301_1.png           - best schedule found for j301_1 and its resource profiles
* artigo/figuras/conv_ttt_j601_2.png       - convergence (log x axis) and TTT plot on j601_2
* artigo/tabelas/*.tex                       - table rows (calibration, final results, summaries)

Usage: ``uv run python scripts/make_figures.py``
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import FancyArrowPatch

from rcpsp_de.experiment import BEST_KNOWN, RESULTS_DIR, best_calibration, load_instance
from rcpsp_de.instance import Instance
from rcpsp_de.ttt import fit_shifted_exponential, shifted_exponential_cdf, ttt_points
from rcpsp_de.schedule import _justify_left, _justify_right, decode, fbi, makespan, validate_schedule

ROOT = Path(__file__).resolve().parents[1]
FIG = ROOT / "artigo" / "figuras"
TAB = ROOT / "artigo" / "tabelas"
NAVY, ORANGE = "#13233F", "#EB6834"
COLORS = plt.get_cmap("tab10").colors

plt.rcParams.update({"figure.dpi": 120, "savefig.dpi": 220, "savefig.bbox": "tight", "font.size": 9})


# --------------------------------------------------------------------------- toy instance
def toy_instance() -> Instance:
    """6 activities, 1 renewable resource with capacity 4 (dummies 0 and 7)."""
    return Instance(
        name="exemplo",
        durations=np.array([0, 3, 2, 4, 2, 3, 2, 0]),
        demands=np.array([0, 2, 3, 2, 2, 1, 3, 0])[:, None],
        capacities=np.array([4]),
        successors=[[1, 2, 3], [4], [4, 5], [6], [7], [7], [7], []],
    )


TOY_KEYS = np.array([0.92, 0.74, 0.61, 0.08, 0.43, 0.25])
TOY_POS = {0: (0, 1), 1: (1, 2), 2: (1, 1), 3: (1, 0), 4: (2, 2), 5: (2, 1), 6: (2, 0), 7: (3, 1)}


def draw_network(ax, inst: Instance) -> None:
    for i, succ in enumerate(inst.successors):
        for j in succ:
            (x0, y0), (x1, y1) = TOY_POS[i], TOY_POS[j]
            ax.add_patch(FancyArrowPatch((x0, y0), (x1, y1), arrowstyle="-|>", mutation_scale=10,
                                         shrinkA=13, shrinkB=13, color="0.45", lw=1))
    for j, (x, y) in TOY_POS.items():
        dummy = j in (0, inst.n_jobs - 1)
        ax.scatter(x, y, s=650, color="white" if dummy else COLORS[j - 1], edgecolor=NAVY, zorder=3,
                   alpha=1 if dummy else 0.85, linestyle="--" if dummy else "-")
        ax.text(x, y, "I" if j == 0 else "F" if dummy else str(j), ha="center", va="center", zorder=4,
                fontweight="bold", color=NAVY if dummy else "white")
        if not dummy:
            ax.text(x, y - 0.33, f"d={inst.durations[j]}, r={inst.demands[j, 0]}", ha="center", va="top", fontsize=7.5)
    ax.set_xlim(-0.4, 3.4)
    ax.set_ylim(-0.6, 2.4)
    ax.axis("off")


def draw_gantt(ax, inst: Instance, start: np.ndarray, xmax: int, title: str) -> None:
    real = range(1, inst.n_jobs - 1)
    for j in real:
        ax.barh(j, inst.durations[j], left=start[j], color=COLORS[j - 1], edgecolor=NAVY, lw=0.6)
        ax.text(start[j] + inst.durations[j] / 2, j, str(j), ha="center", va="center", color="white", fontsize=8,
                fontweight="bold")
    ms = makespan(inst, start)
    ax.axvline(ms, color=ORANGE, ls="--", lw=1.2)
    ax.text(ms, 1.01, f"makespan = {ms}", color=ORANGE, fontsize=8, va="bottom", ha="center",
            transform=ax.get_xaxis_transform())
    ax.set_yticks(list(real))
    ax.set_yticklabels([f"{j}" for j in real])
    ax.invert_yaxis()
    ax.set_xlim(0, xmax)
    ax.set_xticks(range(0, xmax + 1))
    ax.set_ylabel("atividade")
    ax.set_title(title, fontsize=9, pad=14)
    ax.grid(axis="x", alpha=0.3)


def draw_profile(ax, inst: Instance, start: np.ndarray, xmax: int, k: int = 0, stacked: bool = True) -> None:
    """Resource usage per period; with ``stacked`` each activity's share is colored."""
    horizon = makespan(inst, start)
    t = np.arange(horizon)
    if stacked:
        bottom = np.zeros(horizon)
        for j in range(1, inst.n_jobs - 1):
            use = np.where((t >= start[j]) & (t < start[j] + inst.durations[j]), inst.demands[j, k], 0)
            ax.bar(t + 0.5, use, width=1, bottom=bottom, color=COLORS[(j - 1) % 10], edgecolor="white", lw=0.4)
            bottom += use
    else:
        usage = np.zeros(horizon)
        for j in range(inst.n_jobs):
            usage[start[j] : start[j] + inst.durations[j]] += inst.demands[j, k]
        ax.bar(t + 0.5, usage, width=1, color=COLORS[k], alpha=0.8)
    ax.axhline(inst.capacities[k], color=ORANGE, ls="--", lw=1.2)
    ax.set_xlim(0, xmax)
    ax.set_ylim(0, inst.capacities[k] * 1.15)


def ssgs_steps(inst: Instance, keys: np.ndarray) -> tuple[list[list[str]], np.ndarray, list[int]]:
    """Rows (step, eligible set, chosen, start) of the serial SGS for the toy figure."""
    start, _, order = decode(inst, keys)
    done, rows = {0}, []
    for step, j in enumerate([a for a in order if 0 < a < inst.n_jobs - 1], 1):
        eligible = [a for a in range(1, inst.n_jobs - 1) if a not in done and all(p in done for p in inst.predecessors[a])]
        rows.append([str(step), "{" + ", ".join(map(str, eligible)) + "}", str(j), str(start[j])])
        done.add(j)
    return rows, start, order


def fig_decoding(inst: Instance) -> None:
    rows, start, _ = ssgs_steps(inst, TOY_KEYS)
    assert not validate_schedule(inst, start)
    xmax = makespan(inst, start) + 2
    fig = plt.figure(figsize=(10, 4.4))
    gs = fig.add_gridspec(2, 2, width_ratios=[1, 1.35], height_ratios=[1, 1], hspace=0.5, wspace=0.18)

    ax = fig.add_subplot(gs[0, 0])
    draw_network(ax, inst)
    ax.set_title("(a) rede do projeto (capacidade R = 4)", fontsize=9)

    ax = fig.add_subplot(gs[1, 0])
    ax.axis("off")
    keys_row = [["atividade j", *map(str, range(1, 7))], ["chave $x_j$", *[f"{v:.2f}" for v in TOY_KEYS]]]
    keys_row = [["$j$", *map(str, range(1, 7))], ["$x_j$", *[f"{v:.2f}" for v in TOY_KEYS]]]
    t1 = ax.table(cellText=keys_row, loc="upper center", cellLoc="center", bbox=[0, 0.72, 1, 0.26])
    t2 = ax.table(cellText=rows, colLabels=["passo", "elegíveis", "escolhida", "início"], loc="lower center",
                  cellLoc="center", bbox=[0, 0, 1, 0.62])
    for t in (t1, t2):
        t.auto_set_font_size(False)
        t.set_fontsize(8)
    for (r, c), cell in t2.get_celld().items():
        if r == 0:
            cell.set_facecolor(NAVY)
            cell.set_text_props(color="white", fontweight="bold")
    for c in range(7):
        t1[0, c].set_facecolor("#E8EDF5")
    ax.set_title("(b) chaves aleatórias e passos do SGS serial", fontsize=9)

    ax = fig.add_subplot(gs[0, 1])
    draw_gantt(ax, inst, start, xmax, "(c) cronograma (diagrama de Gantt)")
    ax = fig.add_subplot(gs[1, 1])
    draw_profile(ax, inst, start, xmax)
    ax.set_xticks(range(0, xmax + 1))
    ax.set_xlabel("tempo")
    ax.set_ylabel("uso do recurso")
    ax.set_title("(d) perfil de uso do recurso (tracejado: capacidade)", fontsize=9)
    fig.savefig(FIG / "exemplo_decodificacao.png")
    plt.close(fig)


def fig_fbi(inst: Instance) -> None:
    start, ms, _ = decode(inst, TOY_KEYS)
    right = _justify_right(inst, start)
    left, _ = _justify_left(inst, right)
    best, best_ms, _ = fbi(inst, start)
    assert makespan(inst, left) == best_ms and not validate_schedule(inst, left)
    xmax = ms + 1
    fig, axes = plt.subplots(2, 3, figsize=(10, 3.4), sharex=True, gridspec_kw={"height_ratios": [1.6, 1]})
    titles = [f"(a) SGS serial: makespan {ms}", f"(b) justificação à direita: {makespan(inst, right)}",
              f"(c) justificação à esquerda: {makespan(inst, left)}"]
    for c, (s, title) in enumerate(zip([start, right, left], titles)):
        draw_gantt(axes[0, c], inst, s, xmax, title)
        draw_profile(axes[1, c], inst, s, xmax)
        axes[1, c].set_xlabel("tempo")
        if c:
            axes[0, c].set_ylabel("")
    axes[1, 0].set_ylabel("uso do recurso")
    for ax in axes[1]:
        ax.set_xticks(range(0, xmax + 1, 2))
    fig.tight_layout()
    fig.savefig(FIG / "fbi_exemplo.png")
    plt.close(fig)


def fig_gantt_instance(name: str = "j301_1") -> None:
    inst = load_instance(name)
    runs = [json.loads(p.read_text()) for p in sorted((RESULTS_DIR / "historico" / "experimentos").glob(f"{name}_run*.json"))]
    best = min(runs, key=lambda r: r["row"]["best_makespan"])
    start = np.array(best["best_start"])
    assert not validate_schedule(inst, start)
    ms = makespan(inst, start)
    xmax = ms + 1
    fig = plt.figure(figsize=(10, 5.6))
    gs = fig.add_gridspec(inst.n_resources, 2, width_ratios=[1.5, 1], hspace=0.55, wspace=0.18)
    ax = fig.add_subplot(gs[:, 0])
    for j in range(1, inst.n_jobs - 1):
        ax.barh(j, inst.durations[j], left=start[j], color=COLORS[(j - 1) % 10], edgecolor=NAVY, lw=0.5)
        ax.text(start[j] + inst.durations[j] / 2, j, str(j + 1), ha="center", va="center", color="white", fontsize=6.5)
    ax.axvline(ms, color=ORANGE, ls="--", lw=1.2)
    ax.set_title(f"{name}: melhor cronograma encontrado (makespan {ms} = ótimo)", fontsize=9)
    ax.set_xlabel("tempo")
    ax.set_ylabel("atividade (numeração da PSPLIB)")
    ax.set_yticks([])
    ax.invert_yaxis()
    ax.set_xlim(0, xmax)
    ax.grid(axis="x", alpha=0.3)
    for k in range(inst.n_resources):
        axr = fig.add_subplot(gs[k, 1])
        draw_profile(axr, inst, start, xmax, k=k, stacked=False)
        axr.set_title(f"recurso R{k + 1} (capacidade {inst.capacities[k]})", fontsize=8)
        axr.tick_params(labelsize=7)
        if k == inst.n_resources - 1:
            axr.set_xlabel("tempo")
    fig.savefig(FIG / f"gantt_{name}.png")
    plt.close(fig)


def fig_convergence_ttt(name: str = "j601_2") -> None:
    """Compact figure for the paper: convergence of all runs (log x axis) and the TTT plot."""
    opt = BEST_KNOWN[name]["best_known"]
    runs = [json.loads(p.read_text()) for p in sorted((RESULTS_DIR / "historico" / "experimentos").glob(f"{name}_run*.json"))]
    best = min(runs, key=lambda r: (r["row"]["best_makespan"], r["row"]["time_to_best"]))
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 3.1))
    for r in runs:
        h = np.array(r["history"])
        kw = dict(color="tab:blue", lw=2, label=f"melhor execução (exec. {r['row']['run']})") if r is best else dict(color="0.65", lw=1)
        a1.step(h[:, 0] + 1, h[:, 1], where="post", **kw)
    a1.plot([], [], color="0.65", lw=1, label="demais execuções")
    a1.axhline(opt, color=ORANGE, ls="--", label=f"ótimo = {opt}")
    a1.set_xscale("log")
    a1.set_xlim(1, max(len(r["history"]) for r in runs))
    a1.set_xlabel("iteração (geração), escala logarítmica")
    a1.set_ylabel("melhor makespan")
    a1.set_title(f"(a) convergência em {name}", fontsize=9)
    a1.legend(fontsize=7.5)
    a1.grid(alpha=0.3)

    ttt = pd.read_csv(RESULTS_DIR / f"ttt_{name}.csv")
    reached = ttt["best_makespan"] <= ttt["target"]
    times = ttt.loc[reached, "time_to_best"].to_numpy()
    t, p = ttt_points(times)
    p = p * reached.mean()
    mu, lam = fit_shifted_exponential(times)
    grid = np.linspace(0, t.max() * 1.05, 400)
    a2.plot(t, p, "o", ms=2.5, color="tab:blue", label=f"empírica ({len(ttt)} execuções)")
    a2.plot(grid, reached.mean() * shifted_exponential_cdf(grid, mu, lam), color=ORANGE,
            label=f"exponencial deslocada ($\\mu$={mu:.2f} s, $\\lambda$={lam:.2f} s)")
    a2.set_xlabel("tempo até o alvo (s)")
    a2.set_ylabel("probabilidade acumulada")
    a2.set_title(f"(b) TTT-plot, alvo = {opt}", fontsize=9)
    a2.legend(fontsize=7.5, loc="lower right")
    a2.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIG / f"conv_ttt_{name}.png")
    plt.close(fig)


# --------------------------------------------------------------------------- tables
def fmt(v: float, nd: int = 2) -> str:
    return f"{v:.{nd}f}".replace(".", ",")


def natural_key(name: str) -> tuple:
    prefix, idx = name.split("_")
    return (len(prefix), prefix, int(idx))


def summarize(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for inst, g in df.groupby("instance"):
        ref = BEST_KNOWN[inst]
        best_run = g.sort_values(["best_makespan", "time_to_best"]).iloc[0]
        mn, avg = g["best_makespan"].min(), g["best_makespan"].mean()
        rows.append({
            "instance": inst, "set": ref["set"], "ref": ref["best_known"], "optimal": ref["is_optimal"],
            "min5": int(mn), "avg5": avg, "std5": g["best_makespan"].std(ddof=0),
            "tmin5": best_run["time_to_best"], "tavg5": g["time_to_best"].mean(), "ttot": g["total_time"].mean(),
            "gapmin": 100 * (mn - ref["best_known"]) / ref["best_known"],
            "gapavg": 100 * (avg - ref["best_known"]) / ref["best_known"],
            "hits": int((g["best_makespan"] == ref["best_known"]).sum()), "runs": len(g),
        })
    out = pd.DataFrame(rows)
    return out.sort_values("instance", key=lambda s: s.map(natural_key)).reset_index(drop=True)


def result_cells(r) -> list[str]:
    name = r.instance.replace("_", r"\_")
    ref = f"{r.ref}" + ("" if r.optimal else "$^*$")
    return [name, ref, str(r.min5), fmt(r.avg5, 1), fmt(r.tmin5), fmt(r.tavg5), fmt(r.gapmin), fmt(r.gapavg)]


def table_results(res: pd.DataFrame) -> None:
    left = [result_cells(r) for r in res[res.set == "j30"].itertuples()]
    left += [result_cells(r) for r in res[res.set == "j120"].itertuples()]
    right = [result_cells(r) for r in res[res.set == "j60"].itertuples()]
    lines = []
    for k in range(max(len(left), len(right))):
        a = left[k] if k < len(left) else [""] * 8
        b = right[k] if k < len(right) else [""] * 8
        if k == len(res[res.set == "j30"]):
            lines.append(r"\cmidrule(r){1-8}")
        lines.append(" & ".join(a + b) + r" \\")
    (TAB / "resultados.tex").write_text("\n".join(lines) + "\n")


def table_summary(res: pd.DataFrame, path: Path, label: str = "") -> pd.DataFrame:
    s = res.groupby("set", sort=False).agg(
        n=("instance", "size"), hits=("hits", "sum"), runs=("runs", "sum"), best=("gapmin", lambda x: int((x == 0).sum())),
        gapmin=("gapmin", "mean"), gapavg=("gapavg", "mean"), sd=("std5", "mean"), tavg=("tavg5", "mean"), ttot=("ttot", "mean"),
    )
    s = s.loc[[c for c in ("j30", "j60", "j120") if c in s.index]]
    lines = [
        f"{label}{st} & {int(r.n)} & {int(r.best)} & {int(r.hits)}/{int(r.runs)} & {fmt(r.gapmin)} & {fmt(r.gapavg)} & {fmt(r.sd)} & "
        f"{fmt(r.tavg)} & {fmt(r.ttot, 1)} \\\\"
        for st, r in s.iterrows()
    ]
    path.write_text("\n".join(lines) + "\n")
    return s


def table_calibration() -> None:
    df = pd.read_csv(RESULTS_DIR / "calibracao.csv")
    piv = df.pivot_table(index=["pop_size", "F", "CR"], columns="instance", values="best_makespan").reset_index()
    best = best_calibration()
    cells = []
    for r in piv.itertuples(index=False):
        c = [str(r.pop_size), fmt(r.F, 1), fmt(r.CR, 1), str(int(r.j301_1)), str(int(r.j603_6)), str(int(r.j1201_1))]
        if (r.pop_size, r.F, r.CR) == (best["pop_size"], best["F"], best["CR"]):
            c = [rf"\textbf{{{v}}}" for v in c]
        cells.append(c)
    blocks = 3
    size = (len(cells) + blocks - 1) // blocks
    lines = []
    for k in range(size):
        row = []
        for b in range(blocks):
            idx = k + b * size
            row += cells[idx] if idx < len(cells) else [""] * 6
        lines.append(" & ".join(row) + r" \\")
    (TAB / "calibracao.tex").write_text("\n".join(lines) + "\n")


def main() -> None:
    FIG.mkdir(parents=True, exist_ok=True)
    TAB.mkdir(parents=True, exist_ok=True)
    toy = toy_instance()
    fig_decoding(toy)
    fig_fbi(toy)
    fig_gantt_instance("j301_1")
    fig_convergence_ttt("j601_2")
    for name in ("exemplo_decodificacao.png", "fbi_exemplo.png", "gantt_j301_1.png", "conv_ttt_j601_2.png"):
        shutil.copy(FIG / name, RESULTS_DIR / "figuras" / name)

    table_calibration()
    res = summarize(pd.read_csv(RESULTS_DIR / "experimentos.csv"))
    table_results(res)
    ablation = RESULTS_DIR / "experimentos_sem_fbi.csv"
    if ablation.exists():
        pure = summarize(pd.read_csv(ablation))
        a = table_summary(pure, TAB / "_tmp.tex")
        b = table_summary(res, TAB / "_tmp.tex")
        (TAB / "_tmp.tex").unlink()
        lines = []
        for st in a.index:
            for lab, s_ in (("ED pura", a), ("ED+FBI", b)):
                r = s_.loc[st]
                lines.append(f"{st + f' ({int(r.n)})' if lab == 'ED pura' else ''} & {lab} & {int(r.best)} & "
                             f"{int(r.hits)}/{int(r.runs)} & {fmt(r.gapmin)} & {fmt(r.gapavg)} & {fmt(r.sd)} & "
                             f"{fmt(r.tavg)} & {fmt(r.ttot, 1)} \\\\")
            if st != a.index[-1]:
                lines.append(r"\midrule")
        (TAB / "ablacao.tex").write_text("\n".join(lines) + "\n")
        print(a.round(3))
    print("figures and tables written to", FIG.parent)


if __name__ == "__main__":
    main()
