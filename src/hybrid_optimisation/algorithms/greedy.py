"""Greedy EMS heuristic: fixed priority-rule dispatch of the report design."""
from ..simulation import build_context, result_from_sim
from ._search import fixed_design


def solve_greedy(model, cluster_key, scenario_key="base", inputs=None):
    ctx = build_context(model, cluster_key, scenario_key, inputs)
    return result_from_sim(model, cluster_key, fixed_design(ctx["cl"]), ctx, nonlinear=False)
