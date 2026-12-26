"""Public entry points: solve one model, or compare every algorithm."""
import time
from .algorithms import REGISTRY
from .data import ALGORITHMS, ALGORITHM_NOTES


def solve(model="dispatch", cluster_key="brzezinka", scenario_key="base",
          inputs=None, algorithm="milp"):
    """Solve one hypothesis/cluster/scenario with LP, MILP or MINLP (HiGHS)."""
    if algorithm not in REGISTRY:
        raise ValueError(f"unknown algorithm {algorithm!r}; choose from {list(REGISTRY)}")
    start = time.time()
    result = REGISTRY[algorithm](model, cluster_key, scenario_key, inputs)
    result.pop("_unserved_mwh", None)
    result["algorithm"] = algorithm
    result["algorithm_label"] = ALGORITHMS[algorithm]
    result["algorithm_note"] = ALGORITHM_NOTES[algorithm]
    result["runtime_s"] = round(time.time() - start, 2)
    return result


def compare_algorithms(model="dispatch", cluster_key="brzezinka",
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
