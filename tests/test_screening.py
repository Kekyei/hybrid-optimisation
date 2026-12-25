"""Quadratic/conic/bilinear screening classes: registry, penalties, labels."""
import math

import numpy as np

from hybrid_optimisation.algorithms.screening import (
    SCREENING_CLASSES, class_penalty_eur_m)
from hybrid_optimisation.data import ALGORITHMS, ALGORITHM_NOTES
from hybrid_optimisation.simulation import build_context, simulate


def test_screening_classes_registered_with_labels():
    from hybrid_optimisation.algorithms import REGISTRY
    for cls in SCREENING_CLASSES:
        assert cls in REGISTRY
        assert cls in ALGORITHMS and cls in ALGORITHM_NOTES
        assert "screening" in ALGORITHMS[cls].lower()


def test_class_penalties_bite():
    ctx = build_context("sizing", "brzezinka", "base", None)
    caps = dict(pv=303, wind=245, bess_mw=106, bess_mwh=212,
                gas=0, electrolyser=0)
    _, series = simulate(caps, ctx)
    # quadratic degradation grows with throughput
    assert class_penalty_eur_m("qp", caps, ctx, series) > 0
    assert class_penalty_eur_m("miqp", caps, ctx, series) > 0
    # spiky export violates variance/cone caps
    assert class_penalty_eur_m("qcp", caps, ctx, series) > 0
    assert class_penalty_eur_m("socp", caps, ctx, series) > 0
    # bilinear cannibalisation product is positive when building + exporting
    assert class_penalty_eur_m("bilinear", caps, ctx, series) > 0
    # flat export at target has no cone violation
    flat = dict(series)
    flat["export"] = np.full_like(series["export"],
                                  0.45 * ctx["cl"]["grid_cap"])
    assert class_penalty_eur_m("socp", caps, ctx, flat) == 0
    assert class_penalty_eur_m("qcp", caps, ctx, flat) == 0


def test_screening_dispatch_finite_and_labelled():
    from hybrid_optimisation import solve
    for cls in ("qp", "socp", "bilinear"):
        result = solve("dispatch", "brzezinka", "base", algorithm=cls)
        assert math.isfinite(result["finance_eur_m"]["project_npv"])
        assert "screening" in result["solver"]
