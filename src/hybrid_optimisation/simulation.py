"""Rule-based dispatch simulation (linear or nonlinear physics) + finance."""
import math
import numpy as np
from .data import CLUSTERS, SCENARIOS, DEFAULTS, CAPEX_KEYS, MODELS, HOURS, WEIGHT
from .profiles import profiles, crf, irr_of

CAP = ["pv", "wind", "bess_mw", "bess_mwh", "gas", "electrolyser"]

def build_context(model, cluster_key, scenario_key, inputs):
    p = {**DEFAULTS, **(inputs or {})}
    cl = dict(CLUSTERS[cluster_key]); sc = SCENARIOS[scenario_key]
    for k in CAPEX_KEYS:
        p[k] = p[k] * sc["capex"]
    if "wind_capex_m" in cl and not (inputs and "capex_wind_m" in inputs):
        p["capex_wind_m"] = cl["wind_capex_m"] * sc["capex"]
    if "ppa_price" in cl and not (inputs and "ppa_price" in inputs):
        p["ppa_price"] = cl["ppa_price"]
    pv_cf, wind_cf, price = profiles(cl, sc["resource"])
    return dict(p=p, cl=cl, sc=sc, pv_cf=pv_cf, wind_cf=wind_cf,
                price=price * sc["price"], demand=np.full(HOURS, float(cl["firm_block"])),
                ancillary=(0.3 * p["ancillary_price"] * sc["ancillary"]
                           if model in ("battery_stacking", "sizing") else 0.0),
                gas_unit_cost=(p["gas_cost"] + p["carbon_cost"]) * sc["fuel_carbon"])


def simulate(caps, ctx, nonlinear=False):
    """Rule-based hourly dispatch over representative hours. Returns aggregates + series."""
    p, cl = ctx["p"], ctx["cl"]
    eta = math.sqrt(p["bess_rte"] / 100.0)
    soc = 0.5 * caps["bess_mwh"]
    agg = dict.fromkeys(["potential", "used_ren", "export", "elec", "served", "unserved",
                         "gas", "discharge", "reserve", "wind_used", "h2_kg",
                         "gas_cost_eur", "export_value_eur"], 0.0)
    series = {v: np.zeros(HOURS) for v in
              ["pv_use", "wind_use", "gas", "charge", "discharge", "export", "elec"]}
    price_hi = np.percentile(ctx["price"], 75)
    for t in range(HOURS):
        pv_av = caps["pv"] * ctx["pv_cf"][t]; wind_av = caps["wind"] * ctx["wind_cf"][t]
        ren = pv_av + wind_av; dem = ctx["demand"][t]; pr = ctx["price"][t]
        agg["potential"] += ren
        to_dem = min(ren, dem); surplus = ren - to_dem; need = dem - to_dem
        discharge = charge = gas = elec = export = 0.0
        if need > 0 and caps["bess_mwh"] > 0:
            discharge = min(caps["bess_mw"], need, soc * eta); soc -= discharge / eta; need -= discharge
        if need > 0 and caps["gas"] > 0:
            gas = min(caps["gas"], max(need, 0.35 * caps["gas"])); need -= min(gas, need)
            surplus += max(0.0, gas - (dem - to_dem - discharge))
        if surplus > 0 and caps["bess_mwh"] > 0 and (pr < price_hi or dem > 0):
            charge = min(caps["bess_mw"], surplus, (caps["bess_mwh"] - soc) / eta)
            soc += charge * eta; surplus -= charge
        h2_value = p["h2_price"] * 20.0
        if surplus > 0 and caps["electrolyser"] > 0 and h2_value >= pr:
            elec = min(caps["electrolyser"], surplus); surplus -= elec
        if discharge == 0 and caps["bess_mwh"] > 0 and pr >= price_hi and dem == 0:
            discharge = min(caps["bess_mw"], soc * eta, cl["grid_cap"]); soc -= discharge / eta
        export = min(cl["grid_cap"], surplus + (discharge if dem == 0 else 0.0))
        ren_used = ren - max(0.0, surplus - export)
        pv_use = ren_used * pv_av / ren if ren > 0 else 0.0
        wind_use = ren_used - pv_use
        reserve = min(max(0.0, caps["bess_mw"] - discharge), soc) if ctx["ancillary"] else 0.0
        # nonlinear equipment physics (MINLP) vs linearised constants
        if nonlinear and gas > 0:
            load = gas / caps["gas"]
            gas_cost = gas * ctx["gas_unit_cost"] * (1 + 0.45 * (1 - load) ** 2)
        else:
            gas_cost = gas * ctx["gas_unit_cost"]
        if nonlinear and elec > 0:
            load = elec / caps["electrolyser"]
            kg_per_mwh = 20.0 * (0.80 + 0.22 * math.exp(-((load - 0.6) ** 2) / 0.08))
        else:
            kg_per_mwh = 20.0
        agg["used_ren"] += ren_used; agg["wind_used"] += wind_use
        agg["export"] += export; agg["elec"] += elec; agg["gas"] += gas
        agg["discharge"] += discharge; agg["reserve"] += reserve
        agg["served"] += dem - need; agg["unserved"] += need
        agg["h2_kg"] += elec * kg_per_mwh; agg["gas_cost_eur"] += gas_cost
        agg["export_value_eur"] += export * pr
        for v, val in [("pv_use", pv_use), ("wind_use", wind_use), ("gas", gas),
                       ("charge", charge), ("discharge", discharge),
                       ("export", export), ("elec", elec)]:
            series[v][t] = val
    for k in agg:
        agg[k] *= WEIGHT
    return agg, series


def result_from_sim(model, cluster_key, caps, ctx, nonlinear=False):
    p, cl = ctx["p"], ctx["cl"]
    agg, series = simulate(caps, ctx, nonlinear)
    capture = agg["export_value_eur"] / agg["export"] if agg["export"] > 0 else float("nan")
    ppa_share = p["ppa_share"] / 100
    revenue = (agg["export"] * (ppa_share * p["ppa_price"] + (1 - ppa_share) * (capture if capture == capture else 0))
               + agg["served"] * p["ppa_price"] + agg["h2_kg"] * p["h2_price"]
               + agg["reserve"] * ctx["ancillary"]) / 1e6
    fuel_carbon = agg["gas_cost_eur"] / 1e6 + (
        agg["wind_used"] * cl.get("power_transfer_price", 0) / 1e6
        if "wind" in cl.get("capex_excluded", []) else 0)
    capex = sum(caps[CAP[i]] * p[CAPEX_KEYS[i]] for i in range(6)
                if CAP[i] not in cl.get("capex_excluded", []))
    opex = capex * p["opex_pct"] / 100
    ebitda = revenue - fuel_carbon - opex
    dep = capex / p["life"]
    cf = ebitda - max(0.0, ebitda - dep) * p["tax"] / 100
    r, life = p["wacc"] / 100, int(p["life"])
    npv = -capex + cf * (1 - (1 + r) ** -life) / r
    debt = capex * p["gearing"] / 100; tenor = int(p["debt_tenor"])
    debt_service = debt * crf(p["debt_rate"] / 100, tenor) if debt > 0 else 0.0
    def eq_npv(rate):
        return -(capex - debt) + sum(
            ((cf - debt_service) if y <= tenor else cf) / (1 + rate) ** y
            for y in range(1, life + 1))
    lo_r, hi_r, equity_irr = -0.9, 3.0, float("nan")
    if capex - debt > 0 and eq_npv(lo_r) * eq_npv(hi_r) < 0:
        for _ in range(90):
            mid = (lo_r + hi_r) / 2
            lo_r, hi_r = (lo_r, mid) if eq_npv(lo_r) * eq_npv(mid) <= 0 else (mid, hi_r)
        equity_irr = (lo_r + hi_r) / 2
    useful = agg["served"] + agg["export"] + agg["elec"]
    demand_annual = float(ctx["demand"].sum() * WEIGHT)
    return dict(
        model=model, model_label=MODELS[model], cluster=cl["name"], scenario=ctx["sc"]["name"],
        solver="simulation-based algorithm, 288 representative hours weighted to 8,760",
        design_mw={k: round(v, 1) + 0.0 for k, v in caps.items()},
        annual=dict(
            renewable_potential_twh=round(agg["potential"] / 1e6, 3),
            renewable_used_twh=round(agg["used_ren"] / 1e6, 3),
            curtailment_pct=round(100 * (1 - agg["used_ren"] / agg["potential"]), 1) if agg["potential"] else 0,
            export_twh=round(agg["export"] / 1e6, 3), firm_served_twh=round(agg["served"] / 1e6, 3),
            firmness_pct=round(100 * agg["served"] / demand_annual, 1) if demand_annual else None,
            electrolyser_twh=round(agg["elec"] / 1e6, 3), h2_kt=round(agg["h2_kg"] / 1e6, 1),
            gas_twh=round(agg["gas"] / 1e6, 3),
            battery_cycles=round(agg["discharge"] / caps["bess_mwh"], 0) if caps["bess_mwh"] else 0,
            capture_price_eur_mwh=round(capture, 1) if capture == capture else None,
            co2_kt=round(agg["gas"] * 0.37 / 1000, 1)),
        finance_eur_m=dict(
            capex=round(capex, 1), revenue=round(revenue, 1), fuel_carbon=round(fuel_carbon, 1),
            opex=round(opex, 1), ebitda=round(ebitda, 1), annual_cashflow=round(cf, 1),
            project_npv=round(npv, 1), project_irr_pct=round(100 * irr_of(capex, cf, life), 1),
            equity_npv=round(eq_npv(r + 0.03), 1), equity_irr_pct=round(100 * equity_irr, 1),
            lcoe_eur_mwh=round((capex * crf(r, life) + opex + fuel_carbon) * 1e6 / useful, 1) if useful else None,
            dscr=round(cf / debt_service, 2) if debt_service else None,
            payback_years=round(capex / cf, 1) if cf > 0 else None),
        dispatch_avg_day={v: [round(float(series[v][h::24].mean()), 1) for h in range(24)]
                          for v in series},
        assumptions="Synthetic profiles/prices; report capacities where named; capex/finance are editable screening assumptions.",
        _unserved_mwh=agg["unserved"])


CAP = ["pv", "wind", "bess_mw", "bess_mwh", "gas", "electrolyser"]


def result_from_series(model, caps, ctx, series, solver_label, weight=WEIGHT):
    """Finance/result dict from an optimised hourly series (not rule dispatch).

    Same finance formulas as algorithms/milp.py: capture-price export revenue
    blended with PPA share, served firm block at PPA price, H2 at
    h2_price x 20 kg/MWh, ancillary reserve revenue, tax/debt/equity block.
    ``series`` needs pv_use, wind_use, gas, charge, discharge, export, elec,
    unserved, reserve arrays over the representative hours; ``weight``
    annualises them (8760 / hours).
    """
    p, cl = ctx["p"], ctx["cl"]
    price, demand = ctx["price"], ctx["demand"]
    h2_value = p["h2_price"] * 20.0
    annual = lambda a: float(np.sum(a) * weight)
    potential = annual(ctx["pv_cf"] * caps["pv"] + ctx["wind_cf"] * caps["wind"])
    used_ren = annual(series["pv_use"] + series["wind_use"])
    export_mwh, elec_mwh = annual(series["export"]), annual(series["elec"])
    served = annual(demand - series["unserved"])
    capture = float((series["export"] * price).sum() / series["export"].sum()) \
        if series["export"].sum() > 0 else float("nan")
    ppa_share = p["ppa_share"] / 100
    rev_export = export_mwh * (ppa_share * p["ppa_price"]
                               + (1 - ppa_share) * (capture if capture == capture else 0))
    revenue = (rev_export + served * p["ppa_price"] + elec_mwh * h2_value
               + annual(series["reserve"]) * ctx["ancillary"]) / 1e6
    fuel_carbon = annual(series["gas"]) * ctx["gas_unit_cost"] / 1e6 + (
        annual(series["wind_use"]) * cl.get("power_transfer_price", 0) / 1e6
        if "wind" in cl.get("capex_excluded", []) else 0)
    capex = sum(caps[CAP[i]] * p[CAPEX_KEYS[i]] for i in range(6)
                if CAP[i] not in cl.get("capex_excluded", []))
    opex = capex * p["opex_pct"] / 100
    ebitda = revenue - fuel_carbon - opex
    dep = capex / p["life"]
    cf = ebitda - max(0.0, ebitda - dep) * p["tax"] / 100
    r, life = p["wacc"] / 100, int(p["life"])
    npv = -capex + cf * (1 - (1 + r) ** -life) / r
    debt = capex * p["gearing"] / 100
    tenor = int(p["debt_tenor"])
    debt_service = debt * crf(p["debt_rate"] / 100, tenor) if debt > 0 else 0.0

    def eq_npv(rate):
        return -(capex - debt) + sum(
            ((cf - debt_service) if y <= tenor else cf) / (1 + rate) ** y
            for y in range(1, life + 1))

    lo_r, hi_r, equity_irr = -0.9, 3.0, float("nan")
    if capex - debt > 0 and eq_npv(lo_r) * eq_npv(hi_r) < 0:
        for _ in range(90):
            mid = (lo_r + hi_r) / 2
            lo_r, hi_r = (lo_r, mid) if eq_npv(lo_r) * eq_npv(mid) <= 0 else (mid, hi_r)
        equity_irr = (lo_r + hi_r) / 2
    useful = served + export_mwh + elec_mwh
    hours = len(price)
    return dict(
        model=model, model_label=MODELS[model], cluster=cl["name"],
        scenario=ctx["sc"]["name"], solver=solver_label,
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
            co2_kt=round(annual(series["gas"]) * 0.37 / 1000, 1)),
        finance_eur_m=dict(
            capex=round(capex, 1), revenue=round(revenue, 1),
            fuel_carbon=round(fuel_carbon, 1), opex=round(opex, 1),
            ebitda=round(ebitda, 1), annual_cashflow=round(cf, 1),
            project_npv=round(npv, 1),
            project_irr_pct=round(100 * irr_of(capex, cf, life), 1),
            equity_npv=round(eq_npv(r + 0.03), 1),
            equity_irr_pct=round(100 * equity_irr, 1),
            lcoe_eur_mwh=round((capex * crf(r, life) + opex + fuel_carbon) * 1e6 / useful, 1) if useful else None,
            dscr=round(cf / debt_service, 2) if debt_service else None,
            payback_years=round(capex / cf, 1) if cf > 0 else None),
        dispatch_avg_day={v: [round(float(series[v][h::24].mean()), 1)
                              for h in range(min(24, hours))]
                          for v in ["pv_use", "wind_use", "gas", "charge",
                                    "discharge", "export", "elec"]},
        assumptions="Synthetic profiles/prices; report capacities where named; capex/finance are editable screening assumptions.",
        _unserved_mwh=annual(series["unserved"]))
