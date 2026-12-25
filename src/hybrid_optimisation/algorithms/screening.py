"""Screening solvers for the quadratic/conic/bilinear model classes.

QP / MIQP / QCP / MIQCP / SOCP / MISOCP / Bilinear are solved at screening
grade on the open stack: differential evolution over capacities with the
class-defining term evaluated on the rule-based dispatch simulation
(HiGHS handles the LP/MILP family; no conic/QP solver is bundled).

Class-defining terms (all converted to EUR m of NPV):
- QP/MIQP: convex quadratic battery-degradation penalty
  ``deg * sum(charge^2 + discharge^2) / scale`` per year.
- QCP/MIQCP: convex quadratic constraint ``sum((export-target)^2) <= cap^2``
  enforced as a quadratic penalty on violation.
- SOCP/MISOCP: second-order cone ``||export-target||_2 <= cap`` enforced as
  a penalty on the cone violation (same feasible set as QCP here; the
  formulation differs, which is the teaching point).
- Bilinear: non-convex cannibalisation product
  ``beta * (pv+wind) * exported_energy`` — capture price falls as you build.
- MI* variants additionally snap battery/gas/electrolyser to integer modules.
"""
import math

import numpy as np
from scipy.optimize import differential_evolution

from ..data import WEIGHT
from ..simulation import build_context, result_from_sim, simulate
from ._search import caps_from_x, fixed_design, objective, search_bounds

SCREENING_CLASSES = ("qp", "miqp", "qcp", "miqcp", "socp", "misocp", "bilinear")
INTEGER_CLASSES = ("miqp", "miqcp", "misocp")

# Screening coefficients (documented assumptions, not fitted data).
DEGRADATION_EUR = 4.0        # EUR per (MW^2 / MW-scale) of hourly throughput
EXPORT_TARGET_FRAC = 0.45    # target export = 45% of grid cap
EXPORT_CAP_FRAC = 0.20       # RMS deviation cap = 38% of grid cap
CONE_PENALTY_EUR_M = 0.5     # EUR m NPV per MW of RMS cone violation
QCP_PENALTY_EUR_M = 0.08     # EUR m NPV per MW^2 of squared violation
BILINEAR_BETA = 0.004        # EUR/MWh capture-price erosion per MW built


def _annuity(ctx):
    r, life = ctx["p"]["wacc"] / 100, int(ctx["p"]["life"])
    return (1 - (1 + r) ** -life) / r


def class_penalty_eur_m(algorithm, caps, ctx, series):
    """NPV penalty (EUR m) of the class-defining term for one design."""
    grid = ctx["cl"]["grid_cap"]
    annuity = _annuity(ctx)
    if algorithm in ("qp", "miqp"):
        scale = max(caps["bess_mw"], 1.0)
        quad = float(np.sum(series["charge"] ** 2 + series["discharge"] ** 2))
        annual_eur = DEGRADATION_EUR * WEIGHT * quad / scale
        return annual_eur / 1e6 * annuity
    if algorithm in ("qcp", "miqcp", "socp", "misocp"):
        target = EXPORT_TARGET_FRAC * grid
        dev = series["export"] - target
        rms = float(np.sqrt(np.mean(dev ** 2)))
        violation = max(0.0, rms - EXPORT_CAP_FRAC * grid)
        # QCP penalises squared violation; SOCP penalises cone distance.
        if algorithm in ("qcp", "miqcp"):
            return QCP_PENALTY_EUR_M * violation ** 2
        return CONE_PENALTY_EUR_M * violation
    if algorithm == "bilinear":
        built_mw = caps["pv"] + caps["wind"]
        export_mwh = float(np.sum(series["export"]) * WEIGHT)
        annual_eur = BILINEAR_BETA * built_mw * export_mwh
        return annual_eur / 1e6 * annuity
    return 0.0


def _caps_from_x(x, cl, algorithm):
    caps = caps_from_x(x, cl, integer_modules=algorithm in INTEGER_CLASSES)
    if algorithm in INTEGER_CLASSES:
        caps["bess_mw"] = round(caps["bess_mw"] / 10.0) * 10.0
        caps["bess_mwh"] = min(caps["bess_mw"] * max(1.0, min(6.0, x[3])),
                               cl["max_bess_mwh"])
    return caps


def _score(model, cluster_key, x, ctx, lo, hi, algorithm):
    caps = _caps_from_x(np.clip(x, lo, hi), ctx["cl"], algorithm)
    result = result_from_sim(model, cluster_key, caps, ctx, nonlinear=False)
    _, series = simulate(caps, ctx, nonlinear=False)
    return objective(result, ctx) - class_penalty_eur_m(algorithm, caps, ctx, series)


def solve_screening(model, cluster_key, scenario_key="base", inputs=None,
                    algorithm="qp"):
    if algorithm not in SCREENING_CLASSES:
        raise ValueError(f"unknown screening class {algorithm!r}")
    ctx = build_context(model, cluster_key, scenario_key, inputs)
    cl = ctx["cl"]
    fixed = fixed_design(cl)
    if model != "sizing":
        result = result_from_sim(model, cluster_key, fixed, ctx, nonlinear=False)
        result["solver"] = (f"{algorithm} screening formulation, fixed design; "
                            "open-stack screening solver")
        return result
    bounds = search_bounds(cl)
    lo = np.array([b[0] for b in bounds], float)
    hi = np.array([b[1] for b in bounds], float)
    rng = np.random.default_rng(11)
    popsize = 5
    init = lo + rng.random((popsize * 6, 6)) * (hi - lo)
    init[0] = np.clip([fixed["pv"], fixed["wind"], fixed["bess_mw"],
                       fixed["bess_mwh"] / fixed["bess_mw"] if fixed["bess_mw"] else 2,
                       fixed["gas"], fixed["electrolyser"]], lo, hi)
    res = differential_evolution(
        lambda x: -_score(model, cluster_key, x, ctx, lo, hi, algorithm),
        bounds, seed=11, init=np.clip(init, lo, hi), maxiter=14,
        popsize=popsize, polish=True, tol=1e-7)
    caps = _caps_from_x(np.clip(res.x, lo, hi), cl, algorithm)
    result = result_from_sim(model, cluster_key, caps, ctx, nonlinear=False)
    _, series = simulate(caps, ctx, nonlinear=False)
    result["solver"] = (f"{algorithm} screening formulation (DE + class penalty "
                        f"EUR {class_penalty_eur_m(algorithm, caps, ctx, series):.1f}m NPV); "
                        "open-stack screening solver")
    return result
