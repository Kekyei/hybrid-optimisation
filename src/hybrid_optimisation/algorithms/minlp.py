"""MINLP-style nonlinear model: differential evolution over curved physics.

Gas efficiency falls at part load, electrolyser kg/MWh peaks near 60% load,
gas/electrolyser capacities snap to integer modules (5 MW / 10 MW).
Most realistic formulation here; no optimality proof.
"""
import numpy as np
from scipy.optimize import differential_evolution
from ..simulation import build_context
from ._search import caps_from_x, search_bounds, fixed_design, evaluate, score


def solve_minlp(model, cluster_key, scenario_key="base", inputs=None):
    if model == "dispatch" and cluster_key == "zeeland":
        from .milp import solve_milp
        return solve_milp(model, cluster_key, scenario_key, inputs, algorithm="minlp")
    ctx = build_context(model, cluster_key, scenario_key, inputs)
    cl = ctx["cl"]; fixed = fixed_design(cl)
    if model != "sizing":
        return evaluate(model, cluster_key, fixed, ctx, nonlinear=True)
    bounds = search_bounds(cl)
    lo = np.array([b[0] for b in bounds], float); hi = np.array([b[1] for b in bounds], float)
    rng = np.random.default_rng(7)
    init = lo + rng.random((72, 6)) * (hi - lo)
    init[0] = [fixed["pv"], fixed["wind"], fixed["bess_mw"],
               fixed["bess_mwh"] / fixed["bess_mw"] if fixed["bess_mw"] else 2,
               fixed["gas"], fixed["electrolyser"]]
    init[1] = hi; init[2] = lo
    res = differential_evolution(
        lambda x: -score(model, cluster_key, x, ctx, lo, hi, nonlinear=True),
        bounds, seed=7, init=np.clip(init, lo, hi), maxiter=40, popsize=12,
        polish=True, tol=1e-7)
    caps = caps_from_x(np.clip(res.x, lo, hi), cl, integer_modules=True)
    return evaluate(model, cluster_key, caps, ctx, nonlinear=True)
