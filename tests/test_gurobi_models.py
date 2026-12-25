"""Optional Gurobi exact backend: sizes, clear errors, tiny real solves."""
import math

import pytest

from hybrid_optimisation.algorithms.gurobi_models import (
    GUROBI_CLASSES, GurobiBackendError, GurobiLicenceError, model_size,
    solve_gurobi)


def test_model_size_counts():
    # 6 capacities + 11 hourly vars; 2 duration + 12 hourly rows
    assert model_size("milp", 288) == dict(
        variables=3174, linear_constraints=3458, quadratic_constraints=0)
    assert model_size("misocp", 288)["variables"] == 3178  # +3 modules +cone
    assert model_size("socp", 12)["quadratic_constraints"] == 1
    # tiny quadratic model fits the 200-variable size-limited licence
    for cls in GUROBI_CLASSES:
        assert model_size(cls, 12)["variables"] <= 200


def test_minlp_and_unknown_class_clear_errors():
    # raised before importing gurobipy, so these work without it installed
    with pytest.raises(GurobiBackendError, match="MINLP is not implemented"):
        solve_gurobi(algorithm="minlp", hours=12)
    with pytest.raises(GurobiBackendError, match="no Gurobi formulation"):
        solve_gurobi(algorithm="metaheuristic_ga", hours=12)


def test_tiny_exact_solves_within_size_limited_licence():
    pytest.importorskip("gurobipy")
    for algo in ("lp_relaxation", "milp", "qp", "miqp", "qcp", "miqcp",
                 "socp", "misocp", "bilinear"):
        r = solve_gurobi("sizing", "brzezinka", "base", algorithm=algo,
                         hours=12)
        assert math.isfinite(r["finance_eur_m"]["project_npv"])
        assert r["gurobi"]["status"] == 2          # GRB.OPTIMAL
        assert "exact (Gurobi)" in r["solver"]
    # class terms bite: exact QCP export cap shrinks Ascenty vs LP
    lp = solve_gurobi("sizing", "ascenty", "base",
                      algorithm="lp_relaxation", hours=12)
    qcp = solve_gurobi("sizing", "ascenty", "base", algorithm="qcp", hours=12)
    assert qcp["design_mw"]["wind"] < lp["design_mw"]["wind"]


def test_full_model_needs_full_licence_or_solves():
    pytest.importorskip("gurobipy")
    try:
        r = solve_gurobi("sizing", "brzezinka", "base", algorithm="qp")
    except GurobiLicenceError as exc:
        assert "academic licence" in str(exc).lower()
        assert "3174 variables" in str(exc)
    else:   # full/academic licence present: must actually solve exactly
        assert r["gurobi"]["variables"] == 3174
        assert math.isfinite(r["finance_eur_m"]["project_npv"])
