"""Shared sizing-search helpers for metaheuristic / MINLP algorithms."""
import numpy as np
from ..simulation import build_context, result_from_sim

def caps_from_x(x, cl, integer_modules=False):
    pv, wind, bess_mw, duration, gas, elec = x
    if integer_modules:
        gas = round(gas / 5.0) * 5.0        # 5 MW gas units
        elec = round(elec / 10.0) * 10.0    # 10 MW electrolyser modules
    return dict(pv=pv, wind=wind, bess_mw=bess_mw,
                bess_mwh=min(bess_mw * duration, cl["max_bess_mwh"]),
                gas=gas, electrolyser=elec)


def search_bounds(cl):
    return [(cl.get("min_pv", 0), cl["max_pv"]), (cl.get("min_wind", 0), cl["max_wind"]),
            (0, cl["max_bess_mw"]), (1, 6), (0, cl["max_gas"]),
            (cl.get("min_electrolyser", 0), cl["max_electrolyser"])]


def objective(result, ctx):
    annuity = (1 - (1 + ctx["p"]["wacc"] / 100) ** -int(ctx["p"]["life"])) / (ctx["p"]["wacc"] / 100)
    penalty = result["_unserved_mwh"] * ctx["p"]["unserved_penalty"] / 1e6 * annuity
    return result["finance_eur_m"]["project_npv"] - penalty



def fixed_design(cl):
    return dict(pv=cl["pv"], wind=cl["wind"], bess_mw=cl["bess_mw"],
                bess_mwh=cl["bess_mwh"], gas=cl["gas"], electrolyser=cl["electrolyser"])


def evaluate(model, cluster_key, caps, ctx, nonlinear=False):
    return result_from_sim(model, cluster_key, caps, ctx, nonlinear)


def score(model, cluster_key, x, ctx, lo, hi, nonlinear=False):
    caps = caps_from_x(np.clip(x, lo, hi), ctx["cl"], integer_modules=nonlinear)
    return objective(evaluate(model, cluster_key, caps, ctx, nonlinear), ctx)
