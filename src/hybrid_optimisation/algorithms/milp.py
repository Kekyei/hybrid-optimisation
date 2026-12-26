"""One physical model, three formulations: LP, MILP, MINLP.

Every cluster/hypothesis shares the same hourly energy balance, battery
SOC dynamics, grid cap, firm-demand and ancillary-reserve constraints.
The algorithm changes only two things:
- lp:    binaries relaxed (fractional commitment) — optimistic bound.
- milp:  integer commitment, linear equipment curves.
- minlp: integer commitment plus curved part-load efficiency
         (electrolyser kg/MWh peaks near 60% load; gas fuel cost per MWh
         rises at part load, as ordered piecewise segments with binary
         segment selection), start-up costs and minimum up/down times.

Cluster obligations come from the TotalEnergies report: Ascenty firm
110 MW 24/7, Zeeland 30 kt/yr H2 supply with storage, Rio Cullen site
demand with fuel-gas backup, Brzezinka solar+battery one grid connection,
Centre Manche offshore-wind PPA export. Profiles/prices are synthetic
screening assumptions; capacities/prices named in the report are used
where given. This is not OptimHYSe.
"""
import math
import numpy as np
from scipy.optimize import milp, LinearConstraint, Bounds
from scipy import sparse
from ..data import CLUSTERS, MODELS, SCENARIOS, DEFAULTS, CAPEX_KEYS, HOURS, WEIGHT
from ..profiles import profiles, crf, irr_of

def _min_up_down(add, idx, t, on_var, start_var, up_h, down_h):
    """Minimum up/down time constraints for one commitment variable."""
    up_h = max(1, round(up_h)); down_h = max(1, round(down_h))
    if t + up_h <= HOURS:
        row = {idx(t, start_var): -up_h}
        for k in range(up_h):
            row[idx(t + k, on_var)] = 1
        add(row, 0, np.inf)
    if down_h > 1 and t > 0 and t + down_h <= HOURS:
        row = {idx(t - 1, on_var): -down_h, idx(t, on_var): down_h}
        for k in range(down_h):
            row[idx(t + k, on_var)] = row.get(idx(t + k, on_var), 0) - 1
        add(row, -down_h, np.inf)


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
    firm_mw = p["firm_demand_mw"] if p["firm_demand_mw"] > 0 else float(cl["firm_block"])
    demand = np.full(HOURS, firm_mw)
    eta = math.sqrt(p["bess_rte"] / 100.0)
    sizing = model == "sizing"
    # Ancillary reserve is available wherever a battery exists and the
    # hypothesis values operation; 0.3 = eligible-hours/market-depth factor.
    ancillary = 0.3 * p["ancillary_price"] * sc["ancillary"] if model in ("battery_stacking", "sizing", "dispatch") and cluster_key in ("brzezinka", "ascenty", "zeeland") else 0.0
    gas_unit_cost = (p["gas_cost"] + p["carbon_cost"]) * sc["fuel_carbon"]   # EUR/MWh_e
    h2_value = p["h2_price"] * 1000.0 / max(p["elec_sec_kwh_kg"], 1.0)       # EUR per MWh_e

    # variable layout: 6 capacities, then 11 per hour
    CAP = ["pv", "wind", "bess_mw", "bess_mwh", "gas", "electrolyser"]
    VAR = ["pv_use", "wind_use", "gas", "charge", "discharge", "soc",
           "export", "elec", "unserved", "reserve", "u"]
    # Which equipment this cluster has (report design or sizing option).
    # In Dispatch the design is fixed, so equipment with 0 MW is absent;
    # in Sizing it is an option the optimiser may build.
    has_bess = (cl["max_bess_mw"] if sizing else cl["bess_mw"]) > 0
    has_gas = (cl["max_gas"] if sizing else cl["gas"]) > 0
    has_elec = (cl["max_electrolyser"] if sizing else cl["electrolyser"]) > 0
    minlp = algorithm == "minlp"
    # Zeeland H2 supply obligation applies in Dispatch and Sizing.
    zeeland_h2 = cluster_key == "zeeland"  # H2 supply obligation in every hypothesis
    zeeland_dispatch = zeeland_h2  # legacy name for output block
    zeeland_minlp = zeeland_h2 and minlp
    VAR += ["elec_on", "batt_charge_on", "gas_start", "elec_start"]
    if zeeland_h2:
        VAR += ["h2_storage_kg", "h2_delivered_kg", "h2_shortfall_kg", "h2_excess_kg"]
    if minlp and has_elec:
        VAR += ["h2_prod_kg"] + [f"elec_seg{i}" for i in range(1, 6)] + \
            [f"elec_seg_on{i}" for i in range(1, 6)]
    if minlp and has_gas:
        VAR += [f"gas_seg{i}" for i in range(1, 5)] + \
            [f"gas_seg_on{i}" for i in range(1, 5)]
    # Electrolyser efficiency curve reference capacity: fixed design in
    # Dispatch, sizing cap in Sizing (curve shape is load-fraction based).
    elec_cap_mw = cl["max_electrolyser"] if sizing else cl["electrolyser"]
    elec_min_mw = elec_cap_mw * p["elec_min_load_pct"] / 100
    curve_frac = [p["elec_min_load_pct"] / 100, 0.30, 0.45, 0.60, 0.80, 1.00]
    curve_frac = [v for i, v in enumerate(curve_frac) if i == 0 or v > curve_frac[i-1]]
    def kg_at(frac):
        return elec_cap_mw * frac * (1000 / max(p["elec_sec_kwh_kg"], 1)) * \
            (0.80 + 0.22 * math.exp(-((frac - 0.6) ** 2) / 0.08)) / 1.02
    curve_mw = [elec_cap_mw * f for f in curve_frac]
    curve_kg = [kg_at(f) for f in curve_frac]
    # Gas part-load fuel-cost curve: marginal EUR/MWh multipliers by load
    # segment (efficiency falls at part load, literature-typical shape).
    gas_cap_mw = cl["max_gas"] if sizing else cl["gas"]
    gas_frac = [p["gas_min_load_pct"] / 100, 0.60, 1.00]
    gas_frac = [v for i, v in enumerate(gas_frac) if i == 0 or v > gas_frac[i-1]]
    gas_mw_pts = [gas_cap_mw * f for f in gas_frac]
    gas_mult = [1.45, 1.10, 0.95][:len(gas_frac)]
    kg_per_mwh = 1000.0 / max(p["elec_sec_kwh_kg"], 1.0)
    h2_demand_kg_h = p["h2_target_kt"] * 1e6 / 8760.0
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
        c[idx(t, "elec")] = 0.0 if zeeland_h2 else -w * h2_value
        if zeeland_h2:
            c[idx(t, "h2_delivered_kg")] = -w * p["h2_price"]
            c[idx(t, "h2_shortfall_kg")] = w * p["h2_shortfall_penalty"]
        if minlp:
            c[idx(t, "elec_start")] = w * p["elec_start_cost"]
            c[idx(t, "gas_start")] = w * p["gas_start_cost"]
            c[idx(t, "elec")] += w * p["elec_degradation"]
        c[idx(t, "reserve")] = -w * ancillary
        c[idx(t, "gas")] = 0.0 if (minlp and has_gas) else w * gas_unit_cost
        if minlp and has_gas:
            # first segment carries min-load fuel at the part-load penalty
            c[idx(t, "u")] += w * gas_unit_cost * gas_mult[0] * gas_mw_pts[0]
            for i in range(1, len(gas_mw_pts)):
                c[idx(t, f"gas_seg{i}")] = w * gas_unit_cost * gas_mult[i]
        c[idx(t, "unserved")] = w * p["unserved_penalty"]
        throughput = p["bess_degradation"] / 2  # EUR/MWh cycled, split charge/discharge
        c[idx(t, "charge")] = w * throughput
        c[idx(t, "discharge")] = w * throughput
        # firm-block energy is sold at PPA price: value served demand
        c[idx(t, "unserved")] += w * p["ppa_price"]

    # Constraint assembly via COO triplets (fast; one sparse build at end).
    _rows, _cols, _vals, lo_b, hi_b = [], [], [], [], []
    def add(coefs, lo, hi):
        r = len(lo_b)
        for j, v in coefs.items():
            if v:
                _rows.append(r); _cols.append(j); _vals.append(v)
        lo_b.append(lo); hi_b.append(hi)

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
        add({idx(t, "elec"): 1, 5: -1}, -np.inf, 0)
        big_m = max(cl["max_gas"], cl["gas"], 1.0)
        add({idx(t, "gas"): 1, idx(t, "u"): -big_m}, -np.inf, 0)
        min_load = p["gas_min_load_pct"] / 100 * (cl["gas"] if not sizing else min(big_m, 25.0))
        add({idx(t, "gas"): 1, idx(t, "u"): -min_load}, 0, np.inf)
        prev = idx(t - 1, "soc") if t % 24 else idx(t + 23, "soc")   # cyclic within each day
        add({idx(t, "soc"): 1, prev: -1, idx(t, "charge"): -eta,
             idx(t, "discharge"): 1 / eta}, 0, 0)
        # --- universal operating constraints (every cluster) ---
        if has_bess:
            # battery cannot charge and discharge in the same hour
            bess_big = max(cl["max_bess_mw"], 1.0)
            add({idx(t, "charge"): 1, idx(t, "batt_charge_on"): -bess_big}, -np.inf, 0)
            add({idx(t, "discharge"): 1, idx(t, "batt_charge_on"): bess_big}, -np.inf, bess_big)
        # ancillary reserve and export share the grid connection
        add({idx(t, "export"): 1, idx(t, "reserve"): 1}, -np.inf, cl["grid_cap"])
        if has_elec:
            # electrolyser commitment, minimum load and ramp limit
            add({idx(t, "elec"): 1, idx(t, "elec_on"): -elec_cap_mw}, -np.inf, 0)
            add({idx(t, "elec"): 1, idx(t, "elec_on"): -elec_min_mw}, 0, np.inf)
            if t > 0:
                add({idx(t, "elec"): 1, idx(t - 1, "elec"): -1}, -np.inf, p["elec_ramp_mw_h"])
                add({idx(t, "elec"): -1, idx(t - 1, "elec"): 1}, -np.inf, p["elec_ramp_mw_h"])
        if minlp and has_gas:
            # gas load = min load (if on) + ordered part-load segments
            row = {idx(t, "gas"): 1, idx(t, "u"): -gas_mw_pts[0]}
            for i in range(1, len(gas_mw_pts)):
                row[idx(t, f"gas_seg{i}")] = -1
                add({idx(t, f"gas_seg{i}"): 1,
                     idx(t, f"gas_seg_on{i}"): -(gas_mw_pts[i] - gas_mw_pts[i-1])}, -np.inf, 0)
                add({idx(t, f"gas_seg_on{i}"): 1,
                     idx(t, "u" if i == 1 else f"gas_seg_on{i-1}"): -1}, -np.inf, 0)
            add(row, 0, 0)
            if t > 0:  # gas ramp + start detection
                ramp = gas_cap_mw * p["gas_ramp_pct_h"] / 100
                add({idx(t, "gas"): 1, idx(t - 1, "gas"): -1}, -np.inf, ramp)
                add({idx(t, "gas"): -1, idx(t - 1, "gas"): 1}, -np.inf, ramp)
                add({idx(t, "gas_start"): 1, idx(t, "u"): -1, idx(t - 1, "u"): 1}, 0, np.inf)
            _min_up_down(add, idx, t, "u", "gas_start", p["gas_min_up_h"], p["gas_min_down_h"])
        if minlp and has_elec and not zeeland_h2:
            # nonlinear H2 production curve outside Zeeland supply model
            load_row = {idx(t, "elec"): 1, idx(t, "elec_on"): -elec_min_mw}
            kg_row = {idx(t, "h2_prod_kg"): 1, idx(t, "elec_on"): -curve_kg[0]}
            for i in range(1, len(curve_mw)):
                load_row[idx(t, f"elec_seg{i}")] = -1
                kg_row[idx(t, f"elec_seg{i}")] = -(curve_kg[i] - curve_kg[i-1]) / (curve_mw[i] - curve_mw[i-1])
                add({idx(t, f"elec_seg{i}"): 1,
                     idx(t, f"elec_seg_on{i}"): -(curve_mw[i] - curve_mw[i-1])}, -np.inf, 0)
                add({idx(t, f"elec_seg_on{i}"): 1,
                     idx(t, "elec_on" if i == 1 else f"elec_seg_on{i-1}"): -1}, -np.inf, 0)
            add(load_row, 0, 0); add(kg_row, 0, 0)
            if t > 0:
                add({idx(t, "elec_start"): 1, idx(t, "elec_on"): -1,
                     idx(t - 1, "elec_on"): 1}, 0, np.inf)
            _min_up_down(add, idx, t, "elec_on", "elec_start",
                         p["elec_min_up_h"], p["elec_min_down_h"])
        if zeeland_h2:
            # continuous H2 delivery obligation
            add({idx(t, "h2_delivered_kg"): 1, idx(t, "h2_shortfall_kg"): 1},
                h2_demand_kg_h, h2_demand_kg_h)
            # H2 storage balance, cyclic over the representative period
            prev_h2 = idx(t - 1, "h2_storage_kg") if t > 0 else idx(HOURS - 1, "h2_storage_kg")
            if zeeland_minlp:
                add({idx(t, "h2_storage_kg"): 1, prev_h2: -1,
                     idx(t, "h2_prod_kg"): -1, idx(t, "h2_delivered_kg"): 1,
                     idx(t, "h2_excess_kg"): 1}, 0, 0)
                load_row = {idx(t, "elec"): 1, idx(t, "elec_on"): -elec_min_mw}
                kg_row = {idx(t, "h2_prod_kg"): 1, idx(t, "elec_on"): -curve_kg[0]}
                for i in range(1, len(curve_mw)):
                    load_row[idx(t, f"elec_seg{i}")] = -1
                    kg_row[idx(t, f"elec_seg{i}")] = -(curve_kg[i] - curve_kg[i-1]) / (curve_mw[i] - curve_mw[i-1])
                    add({idx(t, f"elec_seg{i}"): 1,
                         idx(t, f"elec_seg_on{i}"): -(curve_mw[i] - curve_mw[i-1])}, -np.inf, 0)
                    add({idx(t, f"elec_seg_on{i}"): 1,
                         idx(t, "elec_on" if i == 1 else f"elec_seg_on{i-1}"): -1}, -np.inf, 0)
                add(load_row, 0, 0); add(kg_row, 0, 0)
                if t > 0:
                    add({idx(t, "elec_start"): 1, idx(t, "elec_on"): -1,
                         idx(t - 1, "elec_on"): 1}, 0, np.inf)
                up_h = max(1, round(p["elec_min_up_h"]))
                down_h = max(1, round(p["elec_min_down_h"]))
                if t + up_h <= HOURS:
                    row = {idx(t, "elec_start"): -up_h}
                    for k in range(up_h): row[idx(t + k, "elec_on")] = 1
                    add(row, 0, np.inf)
                if down_h > 1 and t > 0 and t + down_h <= HOURS:
                    row = {idx(t - 1, "elec_on"): -down_h, idx(t, "elec_on"): down_h}
                    for k in range(down_h):
                        row[idx(t + k, "elec_on")] = row.get(idx(t + k, "elec_on"), 0) - 1
                    add(row, -down_h, np.inf)
            else:
                # excess H2 (spot/vent at EUR 0) keeps small-storage cases
                # feasible: shortfall is reported, not an infeasible model
                add({idx(t, "h2_storage_kg"): 1, prev_h2: -1,
                     idx(t, "elec"): -kg_per_mwh, idx(t, "h2_delivered_kg"): 1,
                     idx(t, "h2_excess_kg"): 1}, 0, 0)
    if zeeland_dispatch:
        # annual H2 supply obligation: weighted production >= target (kg/yr)
        add({idx(t, "h2_prod_kg" if zeeland_minlp else "elec"): WEIGHT * (1 if zeeland_minlp else kg_per_mwh) for t in range(HOURS)},
            p["h2_target_kt"] * 1e6, np.inf)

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
        ub[idx(t, "elec_on")] = 1; ub[idx(t, "batt_charge_on")] = 1
        ub[idx(t, "gas_start")] = 1; ub[idx(t, "elec_start")] = 1
        if zeeland_h2:
            ub[idx(t, "h2_storage_kg")] = p["h2_storage_t"] * 1000
            ub[idx(t, "h2_delivered_kg")] = h2_demand_kg_h
            ub[idx(t, "h2_shortfall_kg")] = h2_demand_kg_h
        if minlp and has_elec:
            for i in range(1, len(curve_mw)): ub[idx(t, f"elec_seg_on{i}")] = 1
        if minlp and has_gas:
            for i in range(1, len(gas_mw_pts)): ub[idx(t, f"gas_seg_on{i}")] = 1
    integrality = np.zeros(n)
    if algorithm != "lp":  # LP relaxes every binary
        # only binaries for equipment this cluster actually has
        binary_vars = (["u", "gas_start"] if has_gas else []) + \
            (["elec_on", "elec_start"] if has_elec else []) + \
            (["batt_charge_on"] if has_bess and ancillary > 0 else [])
        if minlp and has_elec:
            binary_vars += [f"elec_seg_on{i}" for i in range(1, len(curve_mw))]
        if minlp and has_gas:
            binary_vars += [f"gas_seg_on{i}" for i in range(1, len(gas_mw_pts))]
        for t in range(HOURS):
            for v in binary_vars:
                integrality[idx(t, v)] = 1

    A = sparse.coo_matrix((_vals, (_rows, _cols)), shape=(len(lo_b), n)).tocsc()
    res = milp(c, integrality=integrality, bounds=Bounds(lb, ub),
               constraints=LinearConstraint(A, lo_b, hi_b),
               options={"time_limit": 60, "mip_rel_gap": 0.03})
    if res.x is None:
        raise RuntimeError(f"{algorithm.upper()} failed: {res.message}")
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
    h2_delivered_kg = annual(series["h2_delivered_kg"]) if zeeland_h2 else elec_mwh * kg_per_mwh
    h2_shortfall_kg = annual(series["h2_shortfall_kg"]) if zeeland_h2 else 0.0
    revenue = (rev_export + served * p["ppa_price"]
               + (h2_delivered_kg * p["h2_price"] if zeeland_h2 else elec_mwh * h2_value)
               + annual(series["reserve"]) * ancillary) / 1e6          # EUR m
    fuel_carbon = annual(series["gas"]) * gas_unit_cost / 1e6 + (annual(series["wind_use"]) * cl.get("power_transfer_price", 0) / 1e6 if "wind" in cl.get("capex_excluded", []) else 0)
    fuel_carbon += ((annual(series["charge"]) + annual(series["discharge"]))
                    * p["bess_degradation"] / 2) / 1e6
    if zeeland_h2:
        fuel_carbon += h2_shortfall_kg * p["h2_shortfall_penalty"] / 1e6
    if minlp:
        fuel_carbon += (annual(series["elec_start"]) * p["elec_start_cost"]
                        + annual(series["gas_start"]) * p["gas_start_cost"]
                        + elec_mwh * p["elec_degradation"]) / 1e6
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
            h2_kt=round(h2_delivered_kg / 1e6, 1),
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
    out["annual"]["ancillary_reserve_mwh"] = round(annual(series["reserve"]), 0)
    if minlp and has_gas:
        out["annual"]["gas_starts"] = round(annual(series["gas_start"]), 0)
    if minlp and has_elec:
        out["annual"]["electrolyser_starts"] = round(annual(series["elec_start"]), 0)
        if "h2_prod_kg" in series:
            out["annual"]["electrolyser_sec_kwh_kg"] = round(
                elec_mwh * 1000 / max(annual(series["h2_prod_kg"]), 1), 1)
    out["solver"] = (
        "LP relaxation (HiGHS): fractional commitment, optimistic bound; "
        "288 representative hours weighted to 8,760" if algorithm == "lp" else
        "MINLP (HiGHS): nonlinear part-load efficiency curves, start costs, "
        "min up/down times; 288 representative hours weighted to 8,760" if minlp else
        "MILP (HiGHS): integer commitment, linear equipment curves; "
        "288 representative hours weighted to 8,760")
    if zeeland_h2:
        avg_elec = float(series["elec"].mean())
        out["annual"].update(
            h2_produced_kt=round((annual(series["h2_prod_kg"]) if zeeland_minlp else elec_mwh * kg_per_mwh) / 1e6, 1),
            h2_delivered_kt=round(h2_delivered_kg / 1e6, 1),
            h2_shortfall_kt=round(h2_shortfall_kg / 1e6, 2),
            h2_compliance_pct=round(100 * h2_delivered_kg / max(p["h2_target_kt"] * 1e6, 1), 1),
            electrolyser_avg_mw=round(avg_elec, 1),
            electrolyser_utilisation_pct=round(100 * avg_elec / cl["electrolyser"], 1) if cl["electrolyser"] else None,
            h2_storage_max_t=round(float(series["h2_storage_kg"].max()) / 1000, 1),
            ancillary_reserve_mwh=round(annual(series["reserve"]), 0),
        )
        out["dispatch_avg_day"]["h2_storage_t"] = [
            round(float(series["h2_storage_kg"][h::24].mean()) / 1000, 1) for h in range(24)]
    if model == "ems_performance":
        # forecast (design expectation) vs a derated actual year: KPI decomposition
        out["kpi_deviation"] = dict(
            note="Actual = -8% renewable yield, battery RTE 88%->82%, 4% extra downtime (assumed derates)",
            renewable_yield_deviation_pct=-8.0, battery_rte_forecast_pct=p["bess_rte"],
            battery_rte_actual_pct=82.0, availability_deviation_pct=-4.0,
            revenue_at_risk_eur_m=round(0.08 * revenue, 1),
            diagnosis_order=["weather/resource", "availability", "curtailment/grid", "battery losses", "residual/model error"])
    return out
