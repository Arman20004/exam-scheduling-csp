"""Smoke test: the figures and tables build from a tiny synthetic benchmark."""

import pytest

from examsched import bench, plots
from examsched.bench import Config, run_density


def test_plots_from_tiny_run(tmp_path, monkeypatch, quick_solvers):
    cfg = Config(tmp_path, sizes=(20, 30), inst_seeds=2, run_seeds=2, timeout_s=2.0, log=False)
    for density in bench.DENSITIES:
        run_density(cfg, density)
    monkeypatch.setattr(bench, "SWEEP_DENSITIES", (0.2, 0.4))
    monkeypatch.setattr(bench, "SWEEP_SIZES", (20,))
    monkeypatch.setattr(plots, "SWEEP_SIZES", (20,))
    bench.run_sweep(Config(tmp_path, inst_seeds=2, timeout_s=2.0))
    bench.run_ablation(Config(tmp_path, sizes=(20, 30), inst_seeds=2, timeout_s=2.0))
    report = tmp_path / "report"
    report.mkdir()
    plots.main(["--results", str(tmp_path), "--report", str(report)])
    for name in ("runtime_vs_n", "quality_gap", "solved_rate", "ablation", "hardest_density"):
        assert (tmp_path / f"{name}.png").stat().st_size > 0
    assert (tmp_path / "ablation_table.csv").exists()
    for name in ("runtime_vs_n", "conflict_graph_example"):
        assert (report / "figures" / f"{name}.png").stat().st_size > 0
    for name in ("conflict_graph_example", "schedule_example"):
        assert (tmp_path / f"{name}.png").stat().st_size > 0
    tables = (tmp_path / "tables.md").read_text(encoding="utf-8")
    assert "Median runtime" in tables and "Ablation" in tables and "| n |" in tables


def test_cpp_comparison_figure(tmp_path, quick_solvers):
    try:
        bench.cpp_exe("backtracking")
        bench.cpp_exe("tabu")
    except FileNotFoundError:
        pytest.skip("C++ solvers are not built")
    cfg = Config(tmp_path, sizes=(20, 30), inst_seeds=1, run_seeds=2, timeout_s=2.0, log=False)
    for density in bench.DENSITIES:
        run_density(cfg, density)
        run_density(cfg, density, bench.CPP_SOLVERS)
    plots.setup_style()
    df = plots.load_runs(tmp_path)
    plots.plot_cpp_vs_python(df, tmp_path)
    table = plots.pd.read_csv(tmp_path / "cpp_vs_python.csv")
    assert (tmp_path / "cpp_vs_python.png").stat().st_size > 0
    assert set(table["algorithm"]) == {"backtracking", "tabu"}
    tabu_rows = table[table["algorithm"] == "tabu"]
    assert (tabu_rows["same_slots_rate"] == 1.0).all()  # same seeds, same search
