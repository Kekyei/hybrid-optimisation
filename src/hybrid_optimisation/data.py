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
)
CAPEX_KEYS = ["capex_pv_m", "capex_wind_m", "capex_bess_mw_m", "capex_bess_mwh_m",
              "capex_gas_m", "capex_electrolyser_m"]  # EUR m per MW (BESS energy: per MWh)

ALGORITHMS = {
    "milp": "MILP exact (linearised) — branch-and-cut, proven optimal for the linear model",
    "milp_pwl": "MILP piecewise-linear — convex segments approximate curved equipment costs",
    "lp_relaxation": "LP — linear programming relaxation, no integer commitment, fast optimistic bound",
    "qp": "QP — convex quadratic programming, degradation/risk penalty in objective (screening DE)",
    "miqp": "MIQP — integer modules + quadratic degradation objective (screening DE)",
    "qcp": "QCP — quadratically constrained, export-variance cap (screening DE penalty)",
    "miqcp": "MIQCP — integer modules + quadratic export-variance constraint (screening DE penalty)",
    "socp": "SOCP — second-order cone, ||export deviation||2 cap (screening DE penalty)",
    "misocp": "MISOCP — integer modules + second-order cone export cap (screening DE penalty)",
    "bilinear": "Bilinear — non-convex capacity x export cannibalisation product (screening DE)",
    "metaheuristic_ga": "Metaheuristic — genetic algorithm sizing search, heuristic dispatch",
    "minlp": "MINLP-style nonlinear — differential evolution, curved part-load physics, integer modules",
    "greedy": "Greedy EMS heuristic — rule-based dispatch of the report design, no search",
}
ALGORITHM_NOTES = {
    "milp": "Straight-line equipment curves; gas on/off is integer. Fast and proven optimal — for the simplified model, not reality.",
    "milp_pwl": "Gas fuel cost split into 3 convex segments (marginal cost rises with output), the standard bridge from MILP toward nonlinear physics while keeping a proven optimum.",
    "lp_relaxation": "Gas units can run at fractional commitment. Quickest solve; result is an optimistic bound no real plant can beat.",
    "qp": "Convex quadratic objective: NPV minus a battery-throughput degradation penalty (charge^2 + discharge^2). Solved at screening grade by differential evolution on the open stack (HiGHS covers LP/MILP; no QP/conic solver bundled).",
    "miqp": "QP degradation objective plus integer equipment modules (battery/gas/electrolyser snap to module sizes). Screening DE on the open stack.",
    "qcp": "Linear NPV objective with a convex quadratic constraint capping export variance around a target profile. Screening enforces it as a DE penalty.",
    "miqcp": "QCP export-variance constraint plus integer modules. Screening DE penalty on the open stack.",
    "socp": "Second-order cone constraint ||export - target||2 <= cap: limits how spiky grid export can be, the same cone family as branch-flow AC-OPF relaxations. Screening DE penalty on the open stack.",
    "misocp": "SOCP export cone plus integer modules. Screening DE penalty on the open stack.",
    "bilinear": "Non-convex product term: cannibalisation cost grows with renewable capacity x exported energy, so capture price falls as you build more. Screening DE on the open stack; exact bilinear solving would use McCormick envelopes / spatial branch-and-bound.",
    "metaheuristic_ga": "Evolutionary search over capacities with rule-based dispatch. No optimality proof; useful when the model is too nonlinear or discrete for MILP.",
    "minlp": "Curved physics: gas efficiency falls at part load, electrolyser kg/MWh peaks near 60% load, battery efficiency varies with C-rate; gas/electrolyser sizes snap to integer modules. Most realistic here, slowest, no optimality proof.",
    "greedy": "Fixed priority rules like a simple EMS. Baseline to judge how much optimisation itself is worth.",
}
