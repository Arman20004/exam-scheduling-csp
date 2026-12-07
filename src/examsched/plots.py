"""Figures and summary tables generated from the benchmark CSV files.

Reads results/runs_<density>.csv, runs_cpp_<density>.csv, ablation.csv, density_sweep.csv
and dimacs.csv,
and writes PNG figures plus ablation_table.csv and dimacs_summary.csv next to them.
Colors follow a fixed order per solver (the same solver always has the same hue);
markers and line styles repeat the identity so color is never the only cue.
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

import matplotlib
import matplotlib.colors
import matplotlib.patches
import matplotlib.ticker

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from examsched.backtracking import solve
from examsched.bench import DENSITIES, RESULTS_DIR, SIZES, SWEEP_SIZES, TIMEOUT_S  # noqa: E402
from examsched.generator import generate_instance
from examsched.instance import Instance

SURFACE = "#ffffff"
TEXT = "#191919"
TEXT_MUTED = "#666666"
GRID = "#e6e6e6"
# Fixed hue order: backtracking, milp, tabu, anneal, dsatur, ldf.
STYLE = {
    "backtracking": ("#257de0", "o", "-"),
    "milp": ("#f47230", "s", "--"),
    "tabu": ("#00b894", "^", "-"),
    "anneal": ("#f2a600", "D", "--"),
    "dsatur": ("#ee7fac", "v", ":"),
    "ldf": ("#008a17", "P", ":"),
}
LABEL = {
    "backtracking": "backtracking (exact)",
    "milp": "MILP (CBC)",
    "tabu": "tabu search",
    "anneal": "annealing",
    "dsatur": "DSATUR",
    "ldf": "largest-degree-first",
}
RUNTIME_FLOOR_S = 1e-4
MIN_FIT_POINTS = 3
DPI = 160
EXACT = ("backtracking", "milp")


def setup_style() -> None:
    plt.rcParams.update({
        "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
        "axes.edgecolor": GRID, "axes.labelcolor": TEXT, "text.color": TEXT,
        "xtick.color": TEXT_MUTED, "ytick.color": TEXT_MUTED, "axes.titlecolor": TEXT,
        "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8,
        "axes.spines.top": False, "axes.spines.right": False,
        "font.size": 10, "axes.titlesize": 11, "legend.frameon": False,
        "lines.linewidth": 2.0, "lines.markersize": 7,
    })  # fmt: skip


# ----------------------------------------------------------------- loading


def load_runs(results: Path) -> pd.DataFrame:
    """All main-benchmark rows with numeric columns and a best-known slot count per instance."""
    frames = [
        pd.read_csv(results / f"runs_{d}.csv")
        for d in DENSITIES
        if (results / f"runs_{d}.csv").exists()
    ]
    if not frames:
        raise SystemExit(f"no runs_*.csv files in {results}")
    df = pd.concat(frames, ignore_index=True)
    df["censored"] = (df["status"] == "TIMEOUT") | (df["skipped"] == 1)
    valid = df[df["valid"] == 1]
    best = valid.groupby("instance")["slots_used"].min().rename("best_known")
    proven = (
        valid[(valid["status"] == "OPTIMAL") & valid["solver"].isin(EXACT)]
        .groupby("instance")["slots_used"].min().rename("proven_optimum")
    )  # fmt: skip
    df = df.join(best, on="instance").join(proven, on="instance")
    df["gap_pct"] = 100.0 * (df["slots_used"] - df["best_known"]) / df["best_known"]
    return df


def log_n_axis(ax: plt.Axes) -> None:
    """Log-scale x axis for the instance size, with plain tick labels at the benchmark sizes."""
    ax.set_xscale("log")
    ax.set_xticks(list(SIZES))
    ax.xaxis.set_major_formatter(matplotlib.ticker.ScalarFormatter())
    ax.xaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())


def timeout_line(ax: plt.Axes) -> None:
    ax.axhline(TIMEOUT_S, color=TEXT_MUTED, lw=0.9, ls="--")
    ax.annotate("timeout", xy=(0.99, TIMEOUT_S * 1.15), xycoords=("axes fraction", "data"),
                ha="right", fontsize=8, color=TEXT_MUTED)  # fmt: skip


def finish(fig: plt.Figure, path: Path) -> None:
    fig.savefig(path, dpi=DPI, bbox_inches="tight")
    plt.close(fig)
    print(f"wrote {path}")


# ------------------------------------------------------------ runtime vs n


def fit_growth(n: np.ndarray, t: np.ndarray) -> tuple[str, np.ndarray, callable] | None:
    """Fit log t against log n (power law) and against n (exponential); keep the better R^2."""
    if len(n) < MIN_FIT_POINTS:
        return None
    y = np.log(t)
    best = None
    for kind, x in (("power", np.log(n)), ("exp", n.astype(float))):
        slope, intercept = np.polyfit(x, y, 1)
        pred = slope * x + intercept
        ss_res = float(np.sum((y - pred) ** 2))
        ss_tot = float(np.sum((y - y.mean()) ** 2)) or 1e-12
        r2 = 1.0 - ss_res / ss_tot
        if best is None or r2 > best[0]:
            best = (r2, kind, slope, intercept)
    r2, kind, slope, intercept = best
    if kind == "power":
        label = f"t ~ n^{slope:.2f} (R2 {r2:.2f})"
        return label, n, lambda m: np.exp(intercept) * np.asarray(m, float) ** slope
    label = f"t ~ exp({slope:.3f} n) (R2 {r2:.2f})"
    return label, n, lambda m: np.exp(intercept + slope * np.asarray(m, float))


def plot_runtime(df: pd.DataFrame, results: Path) -> None:
    solvers = ["backtracking", "milp", "tabu", "anneal", "dsatur"]
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.8), sharey=True)
    for ax, density in zip(axes, DENSITIES, strict=True):
        sub = df[df["density_label"] == density]
        for solver in solvers:
            color, marker, ls = STYLE[solver]
            rows = sub[sub["solver"] == solver]
            ns, med, lo, hi, cens = [], [], [], [], []
            for n, cell in rows.groupby("n"):
                done = cell[~cell["censored"]]
                ns.append(n)
                if len(done):
                    t = done["runtime_s"].clip(lower=RUNTIME_FLOOR_S)
                    med.append(t.median()), lo.append(t.quantile(0.25)), hi.append(t.quantile(0.75))
                    cens.append(len(done) < len(cell))
                else:
                    med.append(TIMEOUT_S), lo.append(TIMEOUT_S), hi.append(TIMEOUT_S)
                    cens.append(True)
            if not ns:
                continue
            ns, med, lo, hi, cens = map(np.array, (ns, med, lo, hi, cens))
            ax.fill_between(ns, lo, hi, color=color, alpha=0.15, linewidth=0)
            ax.plot(ns, med, color=color, ls=ls, marker=marker, label=LABEL[solver],
                    markeredgecolor=SURFACE, markeredgewidth=1.5)  # fmt: skip
            if cens.any():  # hollow marker: some or all runs of the cell hit the timeout
                ax.plot(ns[cens], med[cens], ls="none", marker=marker, markerfacecolor=SURFACE,
                        markeredgecolor=color, markeredgewidth=1.6)  # fmt: skip
            full = ~cens
            if solver != "dsatur":
                fit = fit_growth(ns[full], med[full])
                if fit:
                    text, xs, fn = fit
                    grid = np.linspace(xs.min(), ns.max(), 60)
                    ax.plot(grid, fn(grid), color=color, lw=1.0, ls=(0, (1, 2)), alpha=0.9)
                    ax.plot([], [], color=color, lw=1.0, ls=(0, (1, 2)), label=f"  fit: {text}")
        timeout_line(ax)
        log_n_axis(ax)
        ax.set_yscale("log")
        ax.set_xlabel("exams n")
        ax.set_title(f"{density} (conflict density {DENSITIES[density]})")
        ax.set_ylim(RUNTIME_FLOOR_S, TIMEOUT_S * 3)
    axes[0].set_ylabel("runtime, s (median, band = quartiles)")
    handles, labels = axes[-1].get_legend_handles_labels()
    fig.legend(
        handles, labels, loc="lower center", ncol=3, fontsize=8.5, bbox_to_anchor=(0.5, -0.2)
    )
    fig.suptitle("Runtime vs instance size (hollow marker: some or all runs timed out; "
                 "fits use finished cells only)", y=1.0, fontsize=11)  # fmt: skip
    finish(fig, results / "runtime_vs_n.png")


# ------------------------------------------------------- gap and solved rate


def plot_gap(df: pd.DataFrame, results: Path) -> None:
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.4), sharey=True)
    for ax, density in zip(axes, DENSITIES, strict=True):
        sub = df[(df["density_label"] == density) & df["gap_pct"].notna()]
        for solver in ("dsatur", "ldf", "tabu", "anneal", "backtracking", "milp"):
            color, marker, ls = STYLE[solver]
            g = sub[sub["solver"] == solver].groupby("n")["gap_pct"].mean()
            if len(g):
                ax.plot(g.index, g.values, color=color, ls=ls, marker=marker, label=LABEL[solver],
                        markeredgecolor=SURFACE, markeredgewidth=1.5)  # fmt: skip
        log_n_axis(ax)
        ax.set_xlabel("exams n")
        ax.set_title(f"{density} (conflict density {DENSITIES[density]})")
    axes[0].set_ylabel("slots above best known, % (mean)")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(
        handles, labels, loc="lower center", ncol=6, fontsize=8.5, bbox_to_anchor=(0.5, -0.1)
    )
    fig.suptitle("Solution quality gap to the best schedule found by any solver on the instance",
                 y=1.0, fontsize=11)  # fmt: skip
    finish(fig, results / "quality_gap.png")


def plot_solved(df: pd.DataFrame, results: Path) -> None:
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.4), sharey=True)
    for ax, density in zip(axes, DENSITIES, strict=True):
        sub = df[df["density_label"] == density]
        for solver in ("backtracking", "milp", "tabu", "anneal", "dsatur", "ldf"):
            color, marker, ls = STYLE[solver]
            rows = sub[sub["solver"] == solver]
            if solver in EXACT:
                hit = rows["status"] == "OPTIMAL"
            else:
                hit = (rows["slots_used"] == rows["best_known"]) & (rows["valid"] == 1)
            rate = hit.groupby(rows["n"]).mean()
            if len(rate):
                ax.plot(rate.index, rate.values, color=color, ls=ls, marker=marker,
                        label=LABEL[solver], markeredgecolor=SURFACE,
                        markeredgewidth=1.5)  # fmt: skip
        log_n_axis(ax)
        ax.set_ylim(-0.03, 1.03)
        ax.set_xlabel("exams n")
        ax.set_title(f"{density} (conflict density {DENSITIES[density]})")
    axes[0].set_ylabel("fraction of runs")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(
        handles, labels, loc="lower center", ncol=6, fontsize=8.5, bbox_to_anchor=(0.5, -0.1)
    )
    fig.suptitle(f"Solved rate. Exact solvers: optimum proved within {TIMEOUT_S:.0f} s. "
                 "Others: matched the best known slot count.", y=1.0, fontsize=11)  # fmt: skip
    finish(fig, results / "solved_rate.png")


# ----------------------------------------------------------------- ablation


def ablation_table(results: Path) -> pd.DataFrame | None:
    """Per configuration: finished runs, median nodes and time, and ratios to the full solver."""
    path = results / "ablation.csv"
    if not path.exists():
        return None
    df = pd.read_csv(path)
    full = df[df["config"] == "full"].set_index("instance")
    df = df.join(full[["nodes", "runtime_s"]].add_prefix("full_"), on="instance")
    df["node_ratio"] = df["nodes"] / df["full_nodes"].clip(lower=1)
    df["time_ratio"] = df["runtime_s"] / df["full_runtime_s"].clip(lower=RUNTIME_FLOOR_S)
    table = df.groupby("config").agg(
        runs=("instance", "count"),
        finished=("status", lambda s: int((s == "OPTIMAL").sum())),
        median_nodes=("nodes", "median"),
        median_runtime_s=("runtime_s", "median"),
        median_node_ratio=("node_ratio", "median"),
        median_time_ratio=("time_ratio", "median"),
    )  # fmt: skip
    table = table.reindex(
        [c for c in ["full"] + sorted(set(table.index) - {"full"}) if c in table.index]
    )
    table.round(4).to_csv(results / "ablation_table.csv")
    print(f"wrote {results / 'ablation_table.csv'}")
    return table


def plot_ablation(results: Path) -> None:
    table = ablation_table(results)
    if table is None:
        return
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2), sharey=True)
    color = STYLE["backtracking"][0]
    y = np.arange(len(table))[::-1]
    for ax, col, title in (
        (axes[0], "median_node_ratio", "search nodes, median ratio to full solver"),
        (axes[1], "median_time_ratio", "runtime, median ratio to full solver"),
    ):
        vals = table[col].to_numpy(float)
        ax.barh(y, vals, color=color, height=0.55)
        ax.set_xscale("log")
        ax.axvline(1.0, color=TEXT_MUTED, lw=0.9)
        ax.set_title(title)
        for yi, v in zip(y, vals, strict=True):
            ax.text(v * 1.08, yi, f"{v:.3g}x", va="center", fontsize=8.5, color=TEXT)
        ax.grid(axis="y", visible=False)
    names = [
        f"{c}  ({int(f)}/{int(r)} finished)"
        for c, f, r in zip(table.index, table["finished"], table["runs"], strict=True)
    ]
    axes[0].set_yticks(y, names)
    fig.suptitle("Ablation of the backtracking solver: one speedup switched off at a time", y=1.02)
    finish(fig, results / "ablation.png")


# ------------------------------------------------------------ hardest density


def plot_hardest_density(results: Path) -> None:
    path = results / "density_sweep.csv"
    if not path.exists():
        return
    df = pd.read_csv(path)
    fig, axes = plt.subplots(1, len(SWEEP_SIZES), figsize=(11, 4.4), sharey=True)
    color = STYLE["backtracking"][0]
    for ax, n in zip(np.atleast_1d(axes), SWEEP_SIZES, strict=True):
        sub = df[df["n"] == n]
        grp = sub.groupby("density_target")["nodes"]
        med, lo, hi = grp.median(), grp.quantile(0.25), grp.quantile(0.75)
        ax.fill_between(
            med.index, lo.clip(lower=1), hi.clip(lower=1), color=color, alpha=0.15, lw=0
        )
        ax.plot(med.index, med.clip(lower=1), color=color, marker="o", markeredgecolor=SURFACE,
                markeredgewidth=1.5)  # fmt: skip
        peak = med.idxmax()
        ax.axvline(peak, color=TEXT_MUTED, lw=0.9, ls="--")
        ax.text(peak, med.max() * 1.3, f" peak at density {peak:.2f}", color=TEXT, fontsize=9)
        timed_out = sub[sub["status"] == "TIMEOUT"].groupby("density_target").size()
        if len(timed_out):
            hollow = med.loc[timed_out.index].clip(lower=1)
            ax.plot(hollow.index, hollow.values, ls="none", marker="o", markerfacecolor=SURFACE,
                    markeredgecolor=color, markeredgewidth=1.6)  # fmt: skip
        ax.set_yscale("log")
        ax.set_xlabel("target conflict density")
        ax.set_title(f"n = {n}")
    np.atleast_1d(axes)[0].set_ylabel("backtracking nodes (median, band = quartiles)")
    fig.suptitle("Hardness of random instances for the exact solver vs conflict density "
                 "(hollow: some runs timed out)", y=1.02, fontsize=11)  # fmt: skip
    finish(fig, results / "hardest_density.png")


# -------------------------------------------------------------- Python vs C++

CPP_PAIRS = (("backtracking", "backtracking_cpp"), ("tabu", "tabu_cpp"))
LANG_STYLE = {"Python": ("#257de0", "o", "-"), "C++": ("#f47230", "s", "--")}


def load_cpp(results: Path) -> pd.DataFrame | None:
    frames = [
        pd.read_csv(results / f"runs_cpp_{d}.csv")
        for d in DENSITIES
        if (results / f"runs_cpp_{d}.csv").exists()
    ]
    if not frames:
        return None
    df = pd.concat(frames, ignore_index=True)
    df["censored"] = (df["status"] == "TIMEOUT") | (df["skipped"] == 1)
    return df


def cpp_comparison(py: pd.DataFrame, cpp: pd.DataFrame) -> pd.DataFrame:
    """Per algorithm, density and n: medians over runs both languages finished, and their ratio."""
    rows = []
    for algo, algo_cpp in CPP_PAIRS:
        a = py[py["solver"] == algo]
        b = cpp[cpp["solver"] == algo_cpp]
        pair = a.merge(b, on=["instance", "run_seed"], suffixes=("_py", "_cpp"))
        for (density, n), cell in pair.groupby(["density_label_py", "n_py"]):
            both = cell[~cell["censored_py"] & ~cell["censored_cpp"]]
            py_med = both["runtime_s_py"].median() if len(both) else np.nan
            cpp_med = both["runtime_s_cpp"].median() if len(both) else np.nan
            same = (cell["slots_used_py"] == cell["slots_used_cpp"]).mean()
            rows.append({
                "algorithm": algo, "density": density, "n": n, "paired_runs": len(cell),
                "python_median_s": py_med,
                "cpp_median_s": cpp_med,
                "median_speedup": py_med / max(cpp_med, RUNTIME_FLOOR_S),
                "both_finished": len(both),
                "python_timeouts": int(cell["censored_py"].sum()),
                "cpp_timeouts": int(cell["censored_cpp"].sum()),
                "same_slots_rate": round(float(same), 3),
            })  # fmt: skip
    return pd.DataFrame(rows)


def plot_cpp_vs_python(df: pd.DataFrame, results: Path) -> None:
    cpp = load_cpp(results)
    if cpp is None:
        return
    table = cpp_comparison(df, cpp)
    table.round(5).to_csv(results / "cpp_vs_python.csv", index=False)
    print(f"wrote {results / 'cpp_vs_python.csv'}")
    fig, axes = plt.subplots(2, 3, figsize=(15, 8), sharex=True)
    for r, (algo, algo_cpp) in enumerate(CPP_PAIRS):
        for c, density in enumerate(DENSITIES):
            ax = axes[r, c]
            for lang, frame, solver in (("Python", df, algo), ("C++", cpp, algo_cpp)):
                color, marker, ls = LANG_STYLE[lang]
                rows = frame[(frame["solver"] == solver) & (frame["density_label"] == density)]
                ns, med, lo, hi, hollow = [], [], [], [], []
                for n, cell in rows.groupby("n"):
                    done = cell[~cell["censored"]]
                    ns.append(n)
                    t = done["runtime_s"].clip(lower=RUNTIME_FLOOR_S) if len(done) else None
                    med.append(t.median() if t is not None else TIMEOUT_S)
                    lo.append(t.quantile(0.25) if t is not None else TIMEOUT_S)
                    hi.append(t.quantile(0.75) if t is not None else TIMEOUT_S)
                    hollow.append(t is None or len(done) < len(cell))
                if not ns:
                    continue
                ns, med, lo, hi, hollow = map(np.array, (ns, med, lo, hi, hollow))
                ax.fill_between(ns, lo, hi, color=color, alpha=0.15, linewidth=0)
                ax.plot(ns, med, color=color, ls=ls, marker=marker, label=lang,
                        markeredgecolor=SURFACE, markeredgewidth=1.5)  # fmt: skip
                if hollow.any():
                    ax.plot(ns[hollow], med[hollow], ls="none", marker=marker,
                            markerfacecolor=SURFACE, markeredgecolor=color,
                            markeredgewidth=1.6)  # fmt: skip
            sub = table[(table["algorithm"] == algo) & (table["density"] == density)]
            sub = sub[sub["both_finished"] > 0]
            if len(sub):
                last = sub.sort_values("n").iloc[-1]
                note = f"C++ {last['median_speedup']:.0f}x faster at n={int(last['n'])}"
                ax.text(0.97, 0.05, note, transform=ax.transAxes, ha="right", va="bottom",
                        fontsize=9, color=TEXT)  # fmt: skip
            timeout_line(ax)
            log_n_axis(ax)
            ax.set_yscale("log")
            ax.set_ylim(RUNTIME_FLOOR_S, TIMEOUT_S * 3)
            ax.set_title(f"{algo}, {density} (conflict density {DENSITIES[density]})")
            if r == 1:
                ax.set_xlabel("exams n")
            if c == 0:
                ax.set_ylabel("runtime, s (median, band = quartiles)")
    handles, labels = axes[0, 0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=2, bbox_to_anchor=(0.5, -0.02))
    fig.suptitle("Python vs C++ on the same instances and seeds (solver-internal time; "
                 "hollow marker: some runs timed out)", y=1.0, fontsize=11)  # fmt: skip
    finish(fig, results / "cpp_vs_python.png")


# -------------------------------------------------------------------- dimacs


def dimacs_summary(results: Path) -> None:
    path = results / "dimacs.csv"
    if not path.exists():
        return
    df = pd.read_csv(path)
    out = (
        df.groupby(["instance", "known_optimum", "solver"])
        .agg(
            best_slots=("slots_used", "min"),
            worst_slots=("slots_used", "max"),
            median_runtime_s=("runtime_s", "median"),
            statuses=("status", lambda s: ",".join(sorted(set(s)))),
        )
        .reset_index()
    )
    out.to_csv(results / "dimacs_summary.csv", index=False)
    print(f"wrote {results / 'dimacs_summary.csv'}")


# ------------------------------------------------------------ markdown tables


def md_table(header: list[str], rows: list[list[str]]) -> str:
    """GitHub-flavored Markdown table."""
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join(["---"] * len(header)) + "|"]
    lines += ["| " + " | ".join(r) + " |" for r in rows]
    return "\n".join(lines) + "\n"


def num(x: float, digits: int = 3) -> str:
    return "" if pd.isna(x) else f"{x:.{digits}g}"


def runtime_cell(cell: pd.DataFrame) -> str:
    """Median runtime of the finished runs; * if some timed out, T/O if all did."""
    if cell.empty:
        return "-"
    done = cell[~cell["censored"]]
    if done.empty:
        return "skip" if (cell["skipped"] == 1).all() else "T/O"
    mark = "*" if len(done) < len(cell) else ""
    return num(done["runtime_s"].median()) + mark


def solved_cell(cell: pd.DataFrame, solver: str) -> str:
    if cell.empty:
        return "-"
    if solver in EXACT:
        hit = cell["status"] == "OPTIMAL"
    else:
        hit = (cell["slots_used"] == cell["best_known"]) & (cell["valid"] == 1)
    return num(hit.mean())


def gap_cell(cell: pd.DataFrame) -> str:
    return num(cell["gap_pct"].mean()) if cell["gap_pct"].notna().any() else "-"


def tables_main_run(df: pd.DataFrame) -> str:
    solvers = ["dsatur", "ldf", "backtracking", "milp", "tabu", "anneal"]
    out = ["## Instances\n"]
    rows = []
    for (d, n), g in df[df["solver"] == "dsatur"].groupby(["density_label", "n"]):
        rows.append(
            [
                d,
                str(n),
                num(g["density_actual"].mean()),
                num(g["n_edges"].mean(), 6),
                str(g["instance"].nunique()),
                num(g["slots_used"].mean()),
            ]
        )
    rows.sort(key=lambda r: (list(DENSITIES).index(r[0]), int(r[1])))
    header = ["density", "n", "mean achieved density", "mean conflict edges", "instances"]
    out.append(md_table([*header, "mean DSATUR slots"], rows))
    sections = (
        ("Median runtime, s (finished runs; * some timed out, T/O all timed out, skip = skip rule)",
         runtime_cell),
        ("Solved rate (exact: optimum proved in time; others: matched the best known slots)",
         solved_cell),
        ("Mean gap to the best known slot count, %", gap_cell),
    )  # fmt: skip
    for title, fn in sections:
        for density in DENSITIES:
            sub = df[df["density_label"] == density]
            rows = []
            for n in sorted(sub["n"].unique()):
                row = [str(n)]
                for solver in solvers:
                    cell = sub[(sub["n"] == n) & (sub["solver"] == solver)]
                    row.append(fn(cell, solver) if fn is solved_cell else fn(cell))
                rows.append(row)
            out.append(f"\n### {title} - {density} (target density {DENSITIES[density]})\n")
            out.append(md_table(["n", *solvers], rows))
    return "\n".join(out)


def tables_extra(results: Path) -> str:
    out = []
    for name, title in (
        ("ablation_table.csv", "Ablation of the backtracking solver"),
        ("cpp_vs_python.csv", "Python vs C++ (medians over runs where both finished)"),
        ("dimacs_summary.csv", "Coloring instances with known optimum"),
    ):
        path = results / name
        if path.exists():
            t = pd.read_csv(path)
            rows = [
                [num(v, 4) if isinstance(v, float) else str(v) for v in r]
                for r in t.itertuples(index=False)
            ]
            out.append(f"\n## {title}\n\n" + md_table(list(t.columns), rows))
    sweep = results / "density_sweep.csv"
    if sweep.exists():
        t = pd.read_csv(sweep)
        rows = []
        for n, g in t.groupby("n"):
            med = g.groupby("density_target")["nodes"].median()
            timeouts = int((g["status"] == "TIMEOUT").sum())
            rows.append([str(n), num(med.idxmax()), num(med.max(), 6), str(timeouts), str(len(g))])
        header = ["n", "density with the largest median node count", "that median", "timeouts"]
        out.append(
            "\n## Density sweep: hardest density for backtracking\n\n"
            + md_table([*header, "runs"], rows)
        )
    return "\n".join(out)


def write_tables(df: pd.DataFrame, results: Path) -> None:
    """Write results/tables.md; the report copies its numbers from this file."""
    text = "# Tables generated from the CSV files\n\n" + tables_main_run(df)
    text += tables_extra(results)
    (results / "tables.md").write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {results / 'tables.md'}")


# ------------------------------------------------------------ example figures

CATEGORICAL = [
    "#257de0",
    "#f47230",
    "#00b894",
    "#f2a600",
    "#ee7fac",
    "#008a17",
    "#6a4ce2",
    "#ec4647",
]
EXAMPLE_EXAMS = 8
EXAMPLE_STUDENTS = 14
EXAMPLE_DENSITY = 0.4
EXAMPLE_SEED = 3


def example_schedule() -> tuple[Instance, tuple[int, ...]]:
    """A small instance and an optimal schedule, used to illustrate the model in the report."""
    inst = generate_instance(EXAMPLE_EXAMS, EXAMPLE_STUDENTS, EXAMPLE_DENSITY, EXAMPLE_SEED)
    return inst, solve(inst, timeout_s=TIMEOUT_S).assignment


def label_color(fill: str) -> str:
    """Dark text on light fills, white text on dark fills."""
    r, g, b = matplotlib.colors.to_rgb(fill)
    return TEXT if 0.299 * r + 0.587 * g + 0.114 * b > 0.6 else "white"


def plot_conflict_graph_example(results: Path) -> None:
    """Conflict graph on a circle, each vertex colored by its slot."""
    inst, schedule = example_schedule()
    n = inst.n_exams
    angles = [2 * np.pi * e / n for e in range(n)]
    pos = [(np.cos(a), np.sin(a)) for a in angles]
    fig, ax = plt.subplots(figsize=(5.2, 5.2))
    for e in range(n):
        for f in inst.adjacency[e]:
            if e < f:
                ax.plot(
                    [pos[e][0], pos[f][0]],
                    [pos[e][1], pos[f][1]],
                    color=TEXT_MUTED,
                    lw=1.2,
                    zorder=1,
                )
    for e in range(n):
        color = CATEGORICAL[schedule[e] % len(CATEGORICAL)]
        ax.scatter(*pos[e], s=900, color=color, edgecolor=SURFACE, linewidth=2, zorder=2)
        ax.text(pos[e][0], pos[e][1], str(e), ha="center", va="center", color=label_color(color),
                fontsize=12, fontweight="bold", zorder=3)  # fmt: skip
    slots = sorted(set(schedule))
    handles = [
        matplotlib.patches.Patch(color=CATEGORICAL[t % len(CATEGORICAL)], label=f"slot {t}")
        for t in slots
    ]
    ax.legend(handles=handles, loc="upper left", bbox_to_anchor=(0.9, 1.0), frameon=False)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_xlim(-1.35, 1.35)
    ax.set_ylim(-1.35, 1.35)
    finish(fig, results / "conflict_graph_example.png")


def plot_schedule_example(results: Path) -> None:
    """Each slot as a column of exam blocks whose height is the exam size."""
    inst, schedule = example_schedule()
    slots = sorted(set(schedule))
    fig, ax = plt.subplots(figsize=(6.4, 4.0))
    for col, t in enumerate(slots):
        bottom = 0
        for e in range(inst.n_exams):
            if schedule[e] != t:
                continue
            h = inst.sizes[e]
            ax.bar(col, h, bottom=bottom, width=0.62, color=CATEGORICAL[t % len(CATEGORICAL)],
                   edgecolor=SURFACE, linewidth=2)  # fmt: skip
            ink = label_color(CATEGORICAL[t % len(CATEGORICAL)])
            ax.text(col, bottom + h / 2, f"exam {e}", ha="center", va="center", color=ink,
                    fontsize=9, fontweight="bold")  # fmt: skip
            bottom += h
    ax.axhline(inst.capacity, color=TEXT, lw=1.2, ls="--")
    ax.text(
        len(slots) - 0.55,
        inst.capacity,
        " capacity",
        va="bottom",
        ha="right",
        color=TEXT,
        fontsize=9,
    )
    ax.set_xticks(range(len(slots)), [f"slot {t}" for t in slots])
    ax.set_ylabel("students in the slot")
    ax.set_ylim(0, max(inst.capacity, 1) * 1.15)
    ax.grid(axis="x", visible=False)
    finish(fig, results / "schedule_example.png")


# ------------------------------------------------------------ report figures

REPORT_DIR = Path("report")
REPORT_FIGURES = (
    "conflict_graph_example",
    "schedule_example",
    "runtime_vs_n",
    "quality_gap",
    "solved_rate",
    "hardest_density",
    "ablation",
    "cpp_vs_python",
)  # the figures the report includes from report/figures/


def copy_report_figures(results: Path, report: Path = REPORT_DIR) -> list[str]:
    """Copy the figures used by the report from results/ into report/figures/.

    The report is a single file that reads only report/figures/, so this keeps the copies
    in step with the latest plots. Figures that do not exist yet are skipped.
    """
    dest = report / "figures"
    if not report.exists():
        return []
    dest.mkdir(parents=True, exist_ok=True)
    copied = []
    for name in REPORT_FIGURES:
        src = results / f"{name}.png"
        if src.exists():
            shutil.copyfile(src, dest / src.name)
            copied.append(src.name)
    print(f"copied {len(copied)} figures to {dest}")
    return copied


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="examsched.plots")
    parser.add_argument("--results", type=Path, default=RESULTS_DIR)
    parser.add_argument("--report", type=Path, default=REPORT_DIR)
    args = parser.parse_args(argv)
    setup_style()
    df = load_runs(args.results)
    invalid = int((df["valid"] == 0).sum())
    print(f"{len(df)} runs loaded, invalid schedules: {invalid}")
    plot_runtime(df, args.results)
    plot_gap(df, args.results)
    plot_solved(df, args.results)
    plot_ablation(args.results)
    plot_hardest_density(args.results)
    plot_cpp_vs_python(df, args.results)
    write_tables(df, args.results)
    plot_conflict_graph_example(args.results)
    plot_schedule_example(args.results)
    copy_report_figures(args.results, args.report)
    dimacs_summary(args.results)


if __name__ == "__main__":
    main()
