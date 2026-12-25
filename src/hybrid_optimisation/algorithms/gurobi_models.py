"""Optional exact backend: every model class formulated in gurobipy.

The open stack solves LP/MILP exactly (HiGHS) and the quadratic/conic/
bilinear classes at screening grade (``screening.py``). With a Gurobi
licence the same classes solve *exactly* here — one formulation builder
mirroring ``milp.py`` (6 capacities + 11 hourly variables over 288
representative hours, annualised-EUR objective), with the class-defining
term added natively instead of as a search penalty:

- ``lp`` (algorithm ``lp_relaxation``): continuous gas commitment.
- ``milp``: binary hourly gas commitment ``u``.
- ``qp``: convex quadratic battery-degradation objective
  ``deg * sum(charge^2 + discharge^2)`` (annualised EUR).
- ``miqp``: QP objective + integer equipment modules (battery 10 MW,
  gas 5 MW, electrolyser 10 MW blocks) + binary commitment.
- ``qcp``: convex quadratic constraint
  ``sum((export - target)^2) <= (cap_rms^2) * hours``.
- ``miqcp``: QCP constraint + integer modules + binary commitment.
- ``socp``: second-order cone ``||export - target||_2 <= cap`` via an
  auxiliary norm variable: ``sum((export-target)^2) <= dev_norm^2`` and
  ``dev_norm <= cap`` (Gurobi recognises the quadratic cone form).
- ``misocp``: SOCP cone + integer modules + binary commitment.
- ``bilinear``: non-convex cannibalisation product
  ``beta * (pv + wind) * exported_MWh`` in the objective, solved to
  global optimality with ``NonConvex=2`` (spatial branch-and-bound).
- ``minlp``: NOT implemented here. Curved part-load efficiency
  (gas multiplier ``1 + 0.45*(1-load)^2``, electrolyser kg/MWh peak)
  needs Gurobi >= 12 nonlinear expressions (``nlfunc``) with variable
  ratios; until that is built and validated, MINLP stays with the
  differential-evolution solver in ``minlp.py``.

Licence reality: ``pip install gurobipy`` ships a size-limited licence
(2,000 variables / 2,000 linear constraints, 200 variables for quadratic
models, non-production). The full 288-hour model is ~3,174 variables and
~3,458 constraints, so it needs a full licence — free and unlimited for
students/faculty via the Gurobi academic licence (see README). Reduced
``hours`` runs fit the size-limited licence for testing. gurobipy is an
optional dependency (``pip install '.[gurobi]'``), never a hard one, and
cannot run in the browser, so the web demo is unchanged.
"""
import math

import numpy as np

from ..data import CAPEX_KEYS, HOURS
from ..profiles import crf
from ..simulation import build_context, result_from_series
from .screening import (BILINEAR_BETA, DEGRADATION_EUR, EXPORT_CAP_FRAC,
                        EXPORT_TARGET_FRAC)

GUROBI_CLASSES = ("lp", "milp", "qp", "miqp", "qcp", "miqcp", "socp",
                  "misocp", "bilinear")
# algorithm name -> gurobi class (lp_relaxation is the LP class)
ALGORITHM_TO_CLASS = {"lp_relaxation": "lp", **{c: c for c in GUROBI_CLASSES}}
INTEGER_CLASSES = ("milp", "miqp", "miqcp", "misocp")
MODULE_CLASSES = ("miqp", "miqcp", "misocp")
MODULE_MW = {"bess_mw": 10.0, "gas": 5.0, "electrolyser": 10.0}
DEGRADATION_REF_MW = 100.0   # fixed reference scale (screening uses bess_mw)
CAP = ["pv", "wind", "bess_mw", "bess_mwh", "gas", "electrolyser"]
HOURLY = ["pv_use", "wind_use", "gas", "charge", "discharge", "soc",
          "export", "elec", "unserved", "reserve", "u"]

ACADEMIC_LICENCE_STEPS = (
    "Get the free academic licence (unlimited size, students/faculty): "
    "1) register at gurobi.com with your university email; "
    "2) request an Academic licence (single-user) from your Gurobi account; "
    "3) install/activate it with `grbgetkey <key>` (or place the licence "
    "file and set GRB_LICENSE_FILE); 4) verify with `gurobi_cl --license` "
    "or a tiny gurobipy solve. See README 'Exact solver (Gurobi)'.")


class GurobiBackendError(RuntimeError):
    """Base error for the optional Gurobi backend."""


class GurobiNotInstalledError(GurobiBackendError):
    pass


class GurobiLicenceError(GurobiBackendError):
    pass


def _import_gurobipy():
    try:
        import gurobipy as gp
        from gurobipy import GRB
    except ImportError as exc:
        raise GurobiNotInstalledError(
            "gurobipy is not installed. Install the optional exact backend "
            "with: pip install '.[gurobi]'  (or: pip install gurobipy). "
            "The default open-stack solver needs no licence.") from exc
    return gp, GRB


def model_size(algorithm="milp", hours=HOURS, sizing=True):
    """Variable/constraint counts of the exact formulation (for licence checks)."""
    cls = ALGORITHM_TO_CLASS.get(algorithm, algorithm)
    variables = 6 + len(HOURLY) * hours
    if cls in MODULE_CLASSES and sizing:
        variables += len(MODULE_MW)
    if cls in ("socp", "misocp"):
        variables += 1                      # cone norm variable
    linear = 2 + 12 * hours                 # BESS duration + 12 hourly rows
    if cls in MODULE_CLASSES and sizing:
        linear += len(MODULE_MW)            # module equalities
    if cls in ("socp", "misocp"):
        linear += 1                         # dev_norm <= cap
    quadratic = 1 if cls in ("qcp", "miqcp", "socp", "misocp") else 0
    return dict(variables=variables, linear_constraints=linear,
                quadratic_constraints=quadratic)


def solve_gurobi(model="sizing", cluster_key="brzezinka", scenario_key="base",
                 inputs=None, algorithm="milp", hours=HOURS, time_limit=300,
                 mip_gap=0.005, output=False):
    """Solve one model class exactly with Gurobi; same result dict as MILP.

    ``hours`` < 288 slices the representative profiles (annualisation
    weight becomes 8760/hours) — mainly so tests fit the size-limited
    licence bundled with gurobipy.
    """
    if algorithm == "minlp":
        raise GurobiBackendError(
            "MINLP is not implemented in the Gurobi backend yet: curved "
            "part-load efficiency needs Gurobi >= 12 nonlinear expressions "
            "(nlfunc) with variable ratios, not yet built/validated here. "
            "Use algorithm='minlp' with the default solver "
            "(differential evolution, minlp.py).")
    cls = ALGORITHM_TO_CLASS.get(algorithm)
    if cls is None:
        raise GurobiBackendError(
            f"algorithm {algorithm!r} has no Gurobi formulation; exact "
            f"classes are {sorted(ALGORITHM_TO_CLASS)} (genetic/greedy/"
            "milp_pwl stay on the open stack).")
    gp, GRB = _import_gurobipy()

    ctx = build_context(model, cluster_key, scenario_key, inputs)
    p, cl, sc = ctx["p"], ctx["cl"], ctx["sc"]
    hours = int(min(hours, HOURS))
    weight = 8760.0 / hours
    pv_cf, wind_cf = ctx["pv_cf"][:hours], ctx["wind_cf"][:hours]
    price, demand = ctx["price"][:hours], ctx["demand"][:hours]
    ctx = {**ctx, "pv_cf": pv_cf, "wind_cf": wind_cf, "price": price,
           "demand": demand}
    eta = math.sqrt(p["bess_rte"] / 100.0)
    sizing = model == "sizing"
    ancillary, gas_unit_cost = ctx["ancillary"], ctx["gas_unit_cost"]
    h2_value = p["h2_price"] * 20.0

    m = gp.Model(f"hybrid-{cls}")
    m.Params.OutputFlag = 1 if output else 0
    m.Params.TimeLimit = time_limit
    m.Params.MIPGap = mip_gap
    if cls == "bilinear":
        m.Params.NonConvex = 2     # global spatial branch-and-bound

    defaults = [cl["pv"], cl["wind"], cl["bess_mw"], cl["bess_mwh"],
                cl["gas"], cl["electrolyser"]]
    maxima = [cl["max_pv"], cl["max_wind"], cl["max_bess_mw"],
              cl["max_bess_mwh"], cl["max_gas"], cl["max_electrolyser"]]
    cap = {}
    for i, name in enumerate(CAP):
        lb, ub = (cl.get(f"min_{name}", 0), maxima[i]) if sizing \
            else (defaults[i], defaults[i])
        cap[name] = m.addVar(lb=lb, ub=ub, name=f"cap_{name}")
    integer_u = cls in INTEGER_CLASSES
    var = {v: [m.addVar(lb=0, ub=1 if v == "u" else GRB.INFINITY,
                        vtype=GRB.BINARY if v == "u" and integer_u
                        else GRB.CONTINUOUS,
                        name=f"{v}_{t}") for t in range(hours)]
           for v in HOURLY}
    for t in range(hours):
        var["export"][t].UB = cl["grid_cap"]
        var["unserved"][t].UB = demand[t]

    # integer equipment modules (MIQP/MIQCP/MISOCP; sizing only — a fixed
    # report design need not be a module multiple, e.g. 106 MW BESS)
    if cls in MODULE_CLASSES and sizing:
        for name, size in MODULE_MW.items():
            n_mod = m.addVar(lb=0, ub=math.ceil(maxima[CAP.index(name)] / size),
                             vtype=GRB.INTEGER, name=f"modules_{name}")
            m.addConstr(cap[name] == size * n_mod, name=f"module_{name}")

    # BESS duration 1-6 h
    m.addConstr(cap["bess_mwh"] - 6 * cap["bess_mw"] <= 0)
    m.addConstr(cap["bess_mw"] - cap["bess_mwh"] <= 0)
    big_m = max(cl["max_gas"], cl["gas"], 1.0)
    min_load = 0.35 * cl["gas"] if not sizing else 0.35 * min(big_m, 25.0)
    day = 24
    for t in range(hours):
        m.addConstr(var["pv_use"][t] + var["wind_use"][t] + var["gas"][t]
                    + var["discharge"][t] + var["unserved"][t]
                    - var["export"][t] - var["charge"][t] - var["elec"][t]
                    == demand[t], name=f"balance_{t}")
        m.addConstr(var["pv_use"][t] <= pv_cf[t] * cap["pv"])
        m.addConstr(var["wind_use"][t] <= wind_cf[t] * cap["wind"])
        m.addConstr(var["charge"][t] <= cap["bess_mw"])
        m.addConstr(var["discharge"][t] + var["reserve"][t] <= cap["bess_mw"])
        m.addConstr(var["soc"][t] <= cap["bess_mwh"])
        m.addConstr(var["reserve"][t] <= var["soc"][t])
        m.addConstr(var["gas"][t] <= cap["gas"])
        m.addConstr(var["elec"][t] <= cap["electrolyser"])
        m.addConstr(var["gas"][t] <= big_m * var["u"][t])
        m.addConstr(var["gas"][t] >= min_load * var["u"][t])
        day_start = (t // day) * day
        day_len = min(day, hours - day_start)
        prev = t - 1 if t > day_start else day_start + day_len - 1  # cyclic/day
        m.addConstr(var["soc"][t] - var["soc"][prev]
                    - eta * var["charge"][t]
                    + var["discharge"][t] / eta == 0, name=f"soc_{t}")

    # class-defining constraints (QCP / SOCP family)
    target = EXPORT_TARGET_FRAC * cl["grid_cap"]
    cap_rms = EXPORT_CAP_FRAC * cl["grid_cap"]
    if cls in ("qcp", "miqcp"):
        m.addConstr(gp.quicksum((var["export"][t] - target) ** 2
                                for t in range(hours))
                    <= cap_rms ** 2 * hours, name="export_variance_cap")
    if cls in ("socp", "misocp"):
        dev_norm = m.addVar(lb=0, name="export_deviation_norm")
        m.addConstr(gp.quicksum((var["export"][t] - target) ** 2
                                for t in range(hours))
                    <= dev_norm * dev_norm, name="export_cone")
        m.addConstr(dev_norm <= cap_rms * math.sqrt(hours),
                    name="export_cone_cap")

    # annualised-EUR objective, mirroring milp.py
    annual_factor = crf(p["wacc"] / 100, int(p["life"])) + p["opex_pct"] / 100
    obj = gp.LinExpr()
    if sizing:
        for i, k in enumerate(CAPEX_KEYS):
            if CAP[i] not in cl.get("capex_excluded", []):
                obj += annual_factor * p[k] * 1e6 * cap[CAP[i]]
    for t in range(hours):
        obj += weight * (-price[t] * var["export"][t]
                         - h2_value * var["elec"][t]
                         - ancillary * var["reserve"][t]
                         + gas_unit_cost * var["gas"][t]
                         + (p["unserved_penalty"] + p["ppa_price"])
                         * var["unserved"][t]
                         + 0.5 * var["charge"][t] + 0.5 * var["discharge"][t])
        if "wind" in cl.get("capex_excluded", []):
            obj += weight * cl.get("power_transfer_price", 0) * var["wind_use"][t]
    if cls in ("qp", "miqp"):
        # convex quadratic degradation (annual EUR), fixed reference scale
        deg = DEGRADATION_EUR * weight / DEGRADATION_REF_MW
        obj += deg * gp.quicksum(var["charge"][t] ** 2
                                 + var["discharge"][t] ** 2
                                 for t in range(hours))
    if cls == "bilinear":
        # non-convex cannibalisation: beta * built MW * exported MWh/yr
        obj += BILINEAR_BETA * weight * (cap["pv"] + cap["wind"]) * \
            gp.quicksum(var["export"][t] for t in range(hours))
    m.setObjective(obj, GRB.MINIMIZE)

    try:
        m.optimize()
    except gp.GurobiError as exc:
        if "size-limited" in str(exc) or "too large" in str(exc):
            size = model_size(algorithm, hours, sizing=sizing)
            raise GurobiLicenceError(
                f"Model too large for the size-limited licence bundled "
                f"with gurobipy (2,000 variables / 2,000 linear constraints; "
                f"200 variables for quadratic models). This {cls.upper()} "
                f"model has {size['variables']} variables and "
                f"{size['linear_constraints']} linear constraints"
                + (f" + {size['quadratic_constraints']} quadratic"
                   if size["quadratic_constraints"] else "")
                + f" over {hours} representative hours. "
                + ACADEMIC_LICENCE_STEPS) from exc
        raise GurobiBackendError(f"Gurobi failed: {exc}") from exc
    if m.Status not in (GRB.OPTIMAL, GRB.SUBOPTIMAL):
        hint = (" The exact export-variance/cone cap can be infeasible for "
                "a fixed design (screening only penalises violation); try "
                "sizing, or relax EXPORT_CAP_FRAC."
                if cls in ("qcp", "miqcp", "socp", "misocp") else "")
        raise GurobiBackendError(
            f"Gurobi {cls.upper()} solve ended with status {m.Status} "
            f"(3=infeasible, 4=infeasible-or-unbounded; no optimal "
            f"solution).{hint}")

    caps = {name: float(cap[name].X) for name in CAP}
    series = {v: np.array([var[v][t].X for t in range(hours)])
              for v in HOURLY if v != "u"}
    label = (f"{cls} exact (Gurobi), {hours} representative hours weighted "
             f"to 8,760; screening model, not OptimHYSe")
    result = result_from_series(model, caps, ctx, series, label, weight=weight)
    result["gurobi"] = dict(
        model_class=cls, variables=m.NumVars,
        linear_constraints=m.NumConstrs,
        quadratic_constraints=m.NumQConstrs,
        objective_eur_per_year=round(float(m.ObjVal), 1),
        mip_gap=(round(float(m.MIPGap), 6) if m.IsMIP else None),
        status=int(m.Status), hours=hours)
    if model == "ems_performance":
        result["kpi_deviation"] = dict(
            note="Actual = -8% renewable yield, battery RTE 88%->82%, 4% extra downtime (assumed derates)",
            renewable_yield_deviation_pct=-8.0, battery_rte_forecast_pct=p["bess_rte"],
            battery_rte_actual_pct=82.0, availability_deviation_pct=-4.0,
            revenue_at_risk_eur_m=round(0.08 * result["finance_eur_m"]["revenue"], 1),
            diagnosis_order=["weather/resource", "availability", "curtailment/grid",
                             "battery losses", "residual/model error"])
    return result
