"""Asset clusters, objective models, scenarios, default parameters."""

HOURS = 288
WEIGHT = 8760.0 / HOURS

CLUSTERS = {
    "brzezinka": dict(
        name="Brzezinka, Poland — solar + BESS + wind under study, one grid connection [Report p.31]",
        pv=303, wind=0, bess_mw=106, bess_mwh=212, gas=0, electrolyser=0,
        max_pv=350, max_wind=245, max_bess_mw=220, max_bess_mwh=880, max_gas=100, max_electrolyser=0,
        grid_cap=250, firm_block=0, price=72, min_pv=303, solar_scale=0.75, wind_scale=0.85, seed=11),
    "ascenty": dict(
        name="Casa dos Ventos / Ascenty, Brazil — 110 MW firm 24/7 from 0.3 GW PV+wind [Report p.25]",
        pv=150, wind=150, bess_mw=55, bess_mwh=220, gas=0, electrolyser=0,
        max_pv=400, max_wind=400, max_bess_mw=160, max_bess_mwh=960, max_gas=0, max_electrolyser=0,
        grid_cap=120, ppa_price=65, firm_block=110, price=58, solar_scale=1.40, wind_scale=1.20, seed=23),
    "zeeland": dict(
        name="Zeeland + OranjeWind, Netherlands — 795 MW OranjeWind + 250 MW electrolyser, up to 30 kt H2/yr [Report p.54]",
        pv=0, wind=795, bess_mw=50, bess_mwh=200, gas=0, electrolyser=250,
        max_pv=200, max_wind=795, capex_excluded=["wind"], power_transfer_price=65, max_bess_mw=200, max_bess_mwh=800, max_gas=0, max_electrolyser=400,
        grid_cap=300, firm_block=0, price=78, min_wind=795, min_electrolyser=250, wind_capex_m=2.80, solar_scale=0.80, wind_scale=1.15, seed=37),
    "rio_cullen": dict(
        name="Rio Cullen / Canandon Alfa, Argentina — 8.4 MW wind + 9.2 MWh battery hybrid [Report p.50]",
        pv=0, wind=8.4, bess_mw=4.6, bess_mwh=9.2, gas=6, electrolyser=0,
        max_pv=20, max_wind=30, max_bess_mw=15, max_bess_mwh=60, max_gas=15, max_electrolyser=0,
        grid_cap=10, firm_block=6, price=65, min_wind=8.4, ppa_price=70, solar_scale=0.95, wind_scale=1.35, seed=41),
    "centre_manche": dict(
        name="Centre Manche 2, France — 1.5 GW offshore wind, FID 2029 [Report pp.30,34]",
        pv=0, wind=1500, bess_mw=0, bess_mwh=0, gas=0, electrolyser=0,
        max_pv=0, max_wind=1500, min_wind=1500, wind_capex_m=3.00, ppa_price=75, max_bess_mw=400, max_bess_mwh=1600, max_gas=0, max_electrolyser=300,
        grid_cap=1500, firm_block=0, price=70, solar_scale=0.80, wind_scale=1.45, seed=53),
}

MODELS = {
    "sizing": "1 · Design & sizing — optimal capacities for investment decisions",
    "dispatch": "2 · Operational dispatch — MILP hourly operation, fixed design",
    "investment": "3 · Techno-economics — project/equity NPV, IRR, LCOE, DSCR",
    "battery_stacking": "4 · Battery revenue stacking — arbitrage + ancillary reserve",
    "ppa_portfolio": "5 · Portfolio & PPA valuation — capture price, firmness, shortfall",
    "ems_performance": "6 · EMS performance — forecast vs actual KPI deviations",
}

SCENARIOS = {
    "base": dict(name="Base case", price=1.0, capex=1.0, resource=1.0, fuel_carbon=1.0, ancillary=1.0),
    "high_price": dict(name="High power prices (+30%)", price=1.30, capex=1.0, resource=1.0, fuel_carbon=1.15, ancillary=1.2),
    "cannibalisation": dict(name="Capture-price cannibalisation (-35% merchant)", price=0.65, capex=1.0, resource=1.05, fuel_carbon=1.0, ancillary=0.9),
    "capex_inflation": dict(name="Capex inflation (+25%)", price=1.0, capex=1.25, resource=1.0, fuel_carbon=1.0, ancillary=1.0),
    "low_resource": dict(name="Low resource year (-15% wind/solar)", price=1.08, capex=1.0, resource=0.85, fuel_carbon=1.0, ancillary=1.0),
    "fuel_carbon_stress": dict(name="Fuel + carbon stress (x1.8)", price=1.12, capex=1.05, resource=1.0, fuel_carbon=1.8, ancillary=1.1),
}

DEFAULTS = dict(
    capex_pv_m=0.75, capex_wind_m=1.40, capex_bess_mw_m=0.12, capex_bess_mwh_m=0.28,
    capex_gas_m=0.90, capex_electrolyser_m=2.40, opex_pct=2.2, wacc=7.0, life=25,
    tax=25.0, ppa_price=85.0, ppa_share=70.0, h2_price=5.0, ancillary_price=9.0,
    gas_cost=58.0, carbon_cost=28.0, gearing=65.0, debt_rate=5.0, debt_tenor=15,
    unserved_penalty=300.0, bess_rte=88.0,
    # Zeeland dispatch (report: up to 30 kt H2/yr from 250 MW electrolyser)
    h2_target_kt=30.0, h2_storage_t=200.0, elec_min_load_pct=15.0,
    elec_ramp_mw_h=100.0, elec_sec_kwh_kg=50.0, h2_shortfall_penalty=10.0,
    bess_degradation=4.0,
    elec_start_cost=2000.0, elec_min_up_h=4.0, elec_min_down_h=2.0,
    elec_degradation=2.0,
    # Firm/site demand: 0 means "use the cluster report value"
    # (Ascenty 110 MW 24/7, Rio Cullen site demand). Editable in the UI,
    # where the cluster value is shown.
    firm_demand_mw=0.0,
    # Gas backup (Rio Cullen fuel-gas turbines): literature-typical
    # commitment parameters, labelled assumptions, all editable.
    gas_min_load_pct=35.0, gas_ramp_pct_h=50.0, gas_start_cost=500.0,
    gas_min_up_h=2.0, gas_min_down_h=1.0,
)
CAPEX_KEYS = ["capex_pv_m", "capex_wind_m", "capex_bess_mw_m", "capex_bess_mwh_m",
              "capex_gas_m", "capex_electrolyser_m"]  # EUR m per MW (BESS energy: per MWh)

# Three formulations of the same physical model. LP relaxes every binary
# (optimistic bound), MILP keeps binaries with linear equipment curves,
# MINLP adds curved part-load efficiency, start costs and min up/down times.
ALGORITHMS = {
    "lp": "LP — linear relaxation, fractional commitment, optimistic bound",
    "milp": "MILP — integer commitment, linear equipment curves, proven optimal for the linear model",
    "minlp": "MINLP — nonlinear part-load efficiency curves, start costs, min up/down times",
}
ALGORITHM_NOTES = {
    "lp": "Units can run at fractional commitment. Quickest solve; an optimistic bound no real plant can beat. Compare MILP against it to price the integer decisions.",
    "milp": "Straight-line equipment curves; on/off, battery charge/discharge and electrolyser commitment are integer. Proven optimal — for the simplified linear model, not reality.",
    "minlp": "Curved physics: electrolyser kg/MWh peaks near 60% load, gas fuel cost per MWh rises at part load; start-up costs and minimum up/down times apply. Most representative here.",
}
