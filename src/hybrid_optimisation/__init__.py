"""Hybrid energy techno-economic optimisation.

Segmented by objective (sizing, dispatch, investment, battery stacking,
PPA/portfolio, EMS performance) and by algorithm (MILP, MILP piecewise-linear,
LP relaxation, genetic metaheuristic, MINLP-style nonlinear, greedy EMS).
Screening model with synthetic profiles; not OptimHYSe.
"""
from .engine import solve, compare_algorithms
from .data import CLUSTERS, MODELS, SCENARIOS, ALGORITHMS, DEFAULTS
from .parameters import PARAMETERS, relevant_parameters, addable_parameters

__all__ = ["solve", "compare_algorithms", "CLUSTERS", "MODELS", "SCENARIOS",
           "ALGORITHMS", "DEFAULTS", "PARAMETERS", "relevant_parameters",
           "addable_parameters"]
