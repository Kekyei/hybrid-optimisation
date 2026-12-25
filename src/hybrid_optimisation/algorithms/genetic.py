"""Metaheuristic: genetic-algorithm sizing search, heuristic dispatch."""
import numpy as np
from ..simulation import build_context
from ._search import caps_from_x, search_bounds, fixed_design, evaluate, score


def solve_genetic(model, cluster_key, scenario_key="base", inputs=None):
    ctx = build_context(model, cluster_key, scenario_key, inputs)
    cl = ctx["cl"]; fixed = fixed_design(cl)
    if model != "sizing":
        return evaluate(model, cluster_key, fixed, ctx, nonlinear=False)
    bounds = search_bounds(cl)
    lo = np.array([b[0] for b in bounds], float); hi = np.array([b[1] for b in bounds], float)
    rng = np.random.default_rng(7)
    pop = lo + rng.random((28, 6)) * (hi - lo)
    pop[0] = [fixed["pv"], fixed["wind"], fixed["bess_mw"],
              fixed["bess_mwh"] / fixed["bess_mw"] if fixed["bess_mw"] else 2,
              fixed["gas"], fixed["electrolyser"]]
    pop = np.clip(pop, lo, hi)
    for _ in range(20):
        scores = np.array([score(model, cluster_key, x, ctx, lo, hi) for x in pop])
        order = np.argsort(-scores); pop, scores = pop[order], scores[order]
        children = [pop[0], pop[1]]
        while len(children) < len(pop):
            pick = lambda: pop[max(rng.integers(0, 14, 3), key=lambda i: scores[i])]
            a, b = pick(), pick()
            child = np.where(rng.random(6) < 0.5, a, b)
            child = child + rng.normal(0, 0.08, 6) * (hi - lo) * (rng.random(6) < 0.35)
            children.append(np.clip(child, lo, hi))
        pop = np.array(children)
    best_x = pop[max(range(len(pop)), key=lambda i: score(model, cluster_key, pop[i], ctx, lo, hi))]
    caps = caps_from_x(np.clip(best_x, lo, hi), cl, integer_modules=False)
    return evaluate(model, cluster_key, caps, ctx, nonlinear=False)
