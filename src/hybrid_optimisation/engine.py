"""Public entry points: solve one model, or compare every algorithm."""
import time
from .algorithms import REGISTRY
from .data import ALGORITHMS, ALGORITHM_NOTES


def solve(model="sizing", cluster_key="brzezinka", scenario_key="base",
          inputs=None, algorithm="milp", solver="open"):
    """solver="open" (default): HiGHS exact LP/MILP + screening classes.
    solver="gurobi": exact gurobipy formulation (optional licence backend,
    algorithms/gurobi_models.py); browser/web demo always uses "open"."""
    if algorithm not in REGISTRY:
        raise ValueError(f"unknown algorithm {algorithm!r}; choose from {list(REGISTRY)}")
    if solver not in ("open", "gurobi"):
        raise ValueError(f"unknown solver {solver!r}; choose 'open' or 'gurobi'")
    start = time.time()
    if solver == "gurobi":
        from .algorithms.gurobi_models import solve_gurobi
        result = solve_gurobi(model, cluster_key, scenario_key, inputs,
                              algorithm=algorithm)
    else:
        result = REGISTRY[algorithm](model, cluster_key, scenario_key, inputs)
    result.pop("_unserved_mwh", None)
    result["algorithm"] = algorithm
    result["algorithm_label"] = ALGORITHMS[algorithm] + (" — exact via Gurobi" if solver == "gurobi" else "")
    result["algorithm_note"] = ALGORITHM_NOTES[algorithm]
    result["runtime_s"] = round(time.time() - start, 2)
    if model == "ems_performance" and "kpi_deviation" not in result:
        rev = result["finance_eur_m"]["revenue"]
        result["kpi_deviation"] = dict(
            note="Actual = -8% renewable yield, battery RTE 88%->82%, 4% extra downtime (assumed derates)",
            renewable_yield_deviation_pct=-8.0, battery_rte_actual_pct=82.0,
            availability_deviation_pct=-4.0, revenue_at_risk_eur_m=round(0.08 * rev, 1),
            diagnosis_order=["weather/resource", "availability", "curtailment/grid",
                             "battery losses", "residual/model error"])
    return result


def compare_algorithms(model="sizing", cluster_key="brzezinka",
                       scenario_key="base", inputs=None):
    rows = []
    for algorithm in REGISTRY:
        r = solve(model, cluster_key, scenario_key, inputs, algorithm)
        f, a = r["finance_eur_m"], r["annual"]
        rows.append(dict(algorithm=algorithm, label=ALGORITHMS[algorithm],
                         runtime_s=r["runtime_s"], design_mw=r["design_mw"],
                         project_npv_eur_m=f["project_npv"],
                         project_irr_pct=f["project_irr_pct"],
                         equity_irr_pct=f["equity_irr_pct"],
                         lcoe_eur_mwh=f["lcoe_eur_mwh"],
                         firmness_pct=a["firmness_pct"],
                         curtailment_pct=a["curtailment_pct"]))
    return rows
