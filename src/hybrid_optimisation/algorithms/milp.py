"""MILP family: exact linearised, piecewise-linear convex, LP relaxation.

One formulation builder, three variants selected by `algorithm`:
- milp: integer gas commitment, linearised equipment curves
- milp_pwl: gas fuel cost in convex segments (marginal cost rises with output)
- lp_relaxation: no integer commitment (fast optimistic bound)
"""
import math
import numpy as np
from scipy.optimize import milp, LinearConstraint, Bounds
from scipy import sparse
from ..data import CLUSTERS, MODELS, SCENARIOS, DEFAULTS, CAPEX_KEYS, HOURS, WEIGHT
from ..profiles import profiles, crf, irr_of

def solve_milp(model="sizing", cluster_key="brzezinka", scenario_key="base", inputs=None, algorithm="milp"):
    """Run one segmented model. Returns dict of design, dispatch summary, finance."""
    p = {**DEFAULTS, **(inputs or {})}
    cl = dict(CLUSTERS[cluster_key]); sc = SCENARIOS[scenario_key]
    for k in CAPEX_KEYS:
        p[k] = p[k] * sc["capex"]
    if "wind_capex_m" in cl and not (inputs and "capex_wind_m" in inputs):
        p["capex_wind_m"] = cl["wind_capex_m"] * sc["capex"]
    if "ppa_price" in cl and not (inputs and "ppa_price" in inputs):
        p["ppa_price"] = cl["ppa_price"]
    pv_cf, wind_cf, price = profiles(cl, sc["resource"])
    price = price * sc["price"]
    demand = np.full(HOURS, float(cl["firm_block"]))
    eta = math.sqrt(p["bess_rte"] / 100.0)
    sizing = model == "sizing"
    ancillary = 0.3 * p["ancillary_price"] * sc["ancillary"] if model in ("battery_stacking", "sizing") else 0.0  # 30% eligible-hours/market-depth factor
    gas_unit_cost = (p["gas_cost"] + p["carbon_cost"]) * sc["fuel_carbon"]   # EUR/MWh_e
    h2_value = p["h2_price"] * 20.0                                          # EUR per MWh_e (50 kWh/kg)

    # variable layout: 6 capacities, then 11 per hour
    CAP = ["pv", "wind", "bess_mw", "bess_mwh", "gas", "electrolyser"]
    VAR = ["pv_use", "wind_use", "gas", "charge", "discharge", "soc",
           "export", "elec", "unserved", "reserve", "u"]
    if algorithm == "milp_pwl":
        VAR = VAR + ["gas_seg1", "gas_seg2", "gas_seg3"]
    n = 6 + HOURS * len(VAR)
    def idx(t, v): return 6 + t * len(VAR) + VAR.index(v)

    c = np.zeros(n)  # minimise
    annual_factor = crf(p["wacc"] / 100, int(p["life"])) + p["opex_pct"] / 100
    if sizing:
        for i, k in enumerate(CAPEX_KEYS):
            if CAP[i] not in cl.get("capex_excluded", []):
                c[i] = annual_factor * p[k] * 1e6          # annualised capex + fixed opex, EUR/yr
    for t in range(HOURS):
        w = WEIGHT
        c[idx(t, "export")] = -w * price[t]
        if "wind" in cl.get("capex_excluded", []):
            c[idx(t, "wind_use")] = w * cl.get("power_transfer_price", 0)  # portfolio power is not free
        c[idx(t, "elec")] = -w * h2_value
        c[idx(t, "reserve")] = -w * ancillary
        c[idx(t, "gas")] = 0.0 if algorithm == "milp_pwl" else w * gas_unit_cost
        if algorithm == "milp_pwl":  # convex segments: marginal fuel cost rises with output
            for seg, mult in [("gas_seg1", 0.85), ("gas_seg2", 1.0), ("gas_seg3", 1.25)]:
                c[idx(t, seg)] = w * gas_unit_cost * mult
        c[idx(t, "unserved")] = w * p["unserved_penalty"]
        c[idx(t, "charge")] = w * 0.5                  # tiny throughput cost, avoids degeneracy
        c[idx(t, "discharge")] = w * 0.5
        # firm-block energy is sold at PPA price: value served demand
        c[idx(t, "unserved")] += w * p["ppa_price"]

    rows, lo_b, hi_b = [], [], []
    def add(coefs, lo, hi):
        row = sparse.lil_matrix((1, n))
        for j, v in coefs.items():
            row[0, j] = v
        rows.append(row); lo_b.append(lo); hi_b.append(hi)

    # BESS duration 1-6 h, capacities tied together
    add({3: 1, 2: -6}, -np.inf, 0); add({2: 1, 3: -1}, -np.inf, 0)
    for t in range(HOURS):
        # energy balance: supply = demand + export + charge + electrolyser
        add({idx(t, "pv_use"): 1, idx(t, "wind_use"): 1, idx(t, "gas"): 1,
             idx(t, "discharge"): 1, idx(t, "unserved"): 1, idx(t, "export"): -1,
             idx(t, "charge"): -1, idx(t, "elec"): -1}, demand[t], demand[t])
        add({idx(t, "pv_use"): 1, 0: -pv_cf[t]}, -np.inf, 0)
        add({idx(t, "wind_use"): 1, 1: -wind_cf[t]}, -np.inf, 0)
        add({idx(t, "charge"): 1, 2: -1}, -np.inf, 0)
        add({idx(t, "discharge"): 1, idx(t, "reserve"): 1, 2: -1}, -np.inf, 0)
        add({idx(t, "soc"): 1, 3: -1}, -np.inf, 0)
        add({idx(t, "reserve"): 1, idx(t, "soc"): -1}, -np.inf, 0)   # reserve needs stored energy
        add({idx(t, "gas"): 1, 4: -1}, -np.inf, 0)
        if algorithm == "milp_pwl":
            add({idx(t, "gas"): 1, idx(t, "gas_seg1"): -1, idx(t, "gas_seg2"): -1,
                 idx(t, "gas_seg3"): -1}, 0, 0)
            for seg, frac in [("gas_seg1", 0.35), ("gas_seg2", 0.35), ("gas_seg3", 0.30)]:
                add({idx(t, seg): 1, 4: -frac}, -np.inf, 0)
        add({idx(t, "elec"): 1, 5: -1}, -np.inf, 0)
        big_m = max(cl["max_gas"], cl["gas"], 1.0)
        add({idx(t, "gas"): 1, idx(t, "u"): -big_m}, -np.inf, 0)
        min_load = 0.35 * cl["gas"] if not sizing else 0.35 * min(big_m, 25.0)
        add({idx(t, "gas"): 1, idx(t, "u"): -min_load}, 0, np.inf)
        prev = idx(t - 1, "soc") if t % 24 else idx(t + 23, "soc")   # cyclic within each day
        add({idx(t, "soc"): 1, prev: -1, idx(t, "charge"): -eta,
             idx(t, "discharge"): 1 / eta}, 0, 0)

    lb, ub = np.zeros(n), np.full(n, np.inf)
    defaults = [cl["pv"], cl["wind"], cl["bess_mw"], cl["bess_mwh"], cl["gas"], cl["electrolyser"]]
    maxima = [cl["max_pv"], cl["max_wind"], cl["max_bess_mw"], cl["max_bess_mwh"],
              cl["max_gas"], cl["max_electrolyser"]]
    for i in range(6):
        lb[i], ub[i] = (cl.get(f"min_{CAP[i]}", 0), maxima[i]) if sizing else (defaults[i], defaults[i])
    for t in range(HOURS):
        ub[idx(t, "export")] = cl["grid_cap"]
        ub[idx(t, "unserved")] = demand[t]
        ub[idx(t, "u")] = 1
    integrality = np.zeros(n)
    if algorithm != "lp_relaxation":
        for t in range(HOURS):
            integrality[idx(t, "u")] = 1

    A = sparse.vstack(rows).tocsc()
    res = milp(c, integrality=integrality, bounds=Bounds(lb, ub),
               constraints=LinearConstraint(A, lo_b, hi_b),
               options={"time_limit": 60, "mip_rel_gap": 0.005})
    if not res.success:
        raise RuntimeError(f"MILP failed: {res.message}")
    x = res.x
    caps = {CAP[i]: float(x[i]) for i in range(6)}
    series = {v: np.array([x[idx(t, v)] for t in range(HOURS)]) for v in VAR}
    annual = lambda a: float(a.sum() * WEIGHT)   # MWh/yr

    potential = annual(pv_cf * caps["pv"] + wind_cf * caps["wind"])
    used_ren = annual(series["pv_use"] + series["wind_use"])
    export_mwh, elec_mwh = annual(series["export"]), annual(series["elec"])
    served = annual(demand - series["unserved"])
    capture = float((series["export"] * price).sum() / series["export"].sum()) \
        if series["export"].sum() > 0 else float("nan")
    ppa_share = p["ppa_share"] / 100
    rev_export = export_mwh * (ppa_share * p["ppa_price"] + (1 - ppa_share) * (capture if capture == capture else 0))
    revenue = (rev_export + served * p["ppa_price"] + elec_mwh * h2_value
               + annual(series["reserve"]) * ancillary) / 1e6          # EUR m
    fuel_carbon = annual(series["gas"]) * gas_unit_cost / 1e6 + (annual(series["wind_use"]) * cl.get("power_transfer_price", 0) / 1e6 if "wind" in cl.get("capex_excluded", []) else 0)
    capex = sum(caps[CAP[i]] * p[CAPEX_KEYS[i]] for i in range(6) if CAP[i] not in cl.get("capex_excluded", []))       # EUR m
    opex = capex * p["opex_pct"] / 100
    ebitda = revenue - fuel_carbon - opex
    dep = capex / p["life"]
    cf = ebitda - max(0.0, ebitda - dep) * p["tax"] / 100
    r, life = p["wacc"] / 100, int(p["life"])
    npv = -capex + cf * (1 - (1 + r) ** -life) / r
    debt = capex * p["gearing"] / 100
    tenor = int(p["debt_tenor"]); dr = p["debt_rate"] / 100
    debt_service = debt * crf(dr, tenor) if debt > 0 else 0.0
    equity_cf_tenor, equity_cf_after = cf - debt_service, cf
    equity_npv = -(capex - debt) + sum(
        (equity_cf_tenor if y <= tenor else equity_cf_after) / (1 + r + 0.03) ** y
        for y in range(1, life + 1))
    # equity IRR on the two-phase cash-flow profile
    def eq_npv(rate):
        return -(capex - debt) + sum(
            (equity_cf_tenor if y <= tenor else equity_cf_after) / (1 + rate) ** y
            for y in range(1, life + 1))
    lo_r, hi_r = -0.9, 3.0
    equity_irr = float("nan")
    if capex - debt > 0 and eq_npv(lo_r) * eq_npv(hi_r) < 0:
        for _ in range(90):
            mid = (lo_r + hi_r) / 2
            lo_r, hi_r = (lo_r, mid) if eq_npv(lo_r) * eq_npv(mid) <= 0 else (mid, hi_r)
        equity_irr = (lo_r + hi_r) / 2
    useful = served + export_mwh + elec_mwh
    out = dict(
        model=model, model_label=MODELS[model], cluster=cl["name"], scenario=sc["name"],
        solver=f"{algorithm} (HiGHS), 288 representative hours weighted to 8,760; screening model, not OptimHYSe",
        design_mw={k: round(v, 1) + 0.0 for k, v in caps.items()},
        annual=dict(
            renewable_potential_twh=round(potential / 1e6, 3),
            renewable_used_twh=round(used_ren / 1e6, 3),
            curtailment_pct=round(100 * (1 - used_ren / potential), 1) if potential else 0,
            export_twh=round(export_mwh / 1e6, 3), firm_served_twh=round(served / 1e6, 3),
            firmness_pct=round(100 * served / annual(demand), 1) if demand.sum() else None,
            electrolyser_twh=round(elec_mwh / 1e6, 3),
            h2_kt=round(elec_mwh * 20 / 1e6, 1),
            gas_twh=round(annual(series["gas"]) / 1e6, 3),
            battery_cycles=round(annual(series["discharge"]) / caps["bess_mwh"], 0) if caps["bess_mwh"] else 0,
            capture_price_eur_mwh=round(capture, 1) if capture == capture else None,
            co2_kt=round(annual(series["gas"]) * 0.37 / 1000, 1),
        ),
        finance_eur_m=dict(
            capex=round(capex, 1), revenue=round(revenue, 1), fuel_carbon=round(fuel_carbon, 1),
            opex=round(opex, 1), ebitda=round(ebitda, 1), annual_cashflow=round(cf, 1),
            project_npv=round(npv, 1), project_irr_pct=round(100 * irr_of(capex, cf, life), 1),
            equity_npv=round(equity_npv, 1), equity_irr_pct=round(100 * equity_irr, 1),
            lcoe_eur_mwh=round((capex * crf(r, life) + opex + fuel_carbon) * 1e6 / useful, 1) if useful else None,
            dscr=round(cf / debt_service, 2) if debt_service else None,
            payback_years=round(capex / cf, 1) if cf > 0 else None,
        ),
        dispatch_avg_day={v: [round(float(series[v][h::24].mean()), 1) for h in range(24)]
                          for v in ["pv_use", "wind_use", "gas", "charge", "discharge", "export", "elec"]},
        assumptions="Synthetic profiles/prices; report capacities where named; capex/finance are editable screening assumptions.",
    )
    if model == "ems_performance":
        # forecast (design expectation) vs a derated actual year: KPI decomposition
        out["kpi_deviation"] = dict(
            note="Actual = -8% renewable yield, battery RTE 88%->82%, 4% extra downtime (assumed derates)",
            renewable_yield_deviation_pct=-8.0, battery_rte_forecast_pct=p["bess_rte"],
            battery_rte_actual_pct=82.0, availability_deviation_pct=-4.0,
            revenue_at_risk_eur_m=round(0.08 * revenue, 1),
            diagnosis_order=["weather/resource", "availability", "curtailment/grid", "battery losses", "residual/model error"])
    return out
