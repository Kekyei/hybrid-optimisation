"""Parameter schema + relevance rules.

The UI shows only parameters relevant to the current model + cluster +
algorithm. Everything else stays available through "Add parameter" for
hypothesis testing. This module is the single source of truth for that.
"""
from .data import CLUSTERS, DEFAULTS

# key: (short label, unit, group)
PARAMETERS = {
    "capex_pv_m": ("PV capex", "EURm/MW", "Capex"),
    "capex_wind_m": ("Wind capex", "EURm/MW", "Capex"),
    "capex_bess_mw_m": ("BESS capex (power)", "EURm/MW", "Capex"),
    "capex_bess_mwh_m": ("BESS capex (energy)", "EURm/MWh", "Capex"),
    "capex_gas_m": ("Gas capex", "EURm/MW", "Capex"),
    "capex_electrolyser_m": ("Electrolyser capex", "EURm/MW", "Capex"),
    "opex_pct": ("Opex", "% capex/yr", "Finance"),
    "wacc": ("WACC", "%", "Finance"),
    "life": ("Life", "years", "Finance"),
    "tax": ("Tax", "%", "Finance"),
    "gearing": ("Gearing", "%", "Finance"),
    "debt_rate": ("Debt rate", "%", "Finance"),
    "debt_tenor": ("Debt tenor", "years", "Finance"),
    "ppa_price": ("PPA price", "EUR/MWh", "Market"),
    "ppa_share": ("PPA share", "%", "Market"),
    "h2_price": ("H2 price", "EUR/kg", "Market"),
    "ancillary_price": ("Ancillary price", "EUR/MW/h", "Market"),
    "gas_cost": ("Gas cost", "EUR/MWh", "Market"),
    "carbon_cost": ("Carbon cost", "EUR/MWh", "Market"),
    "unserved_penalty": ("Unserved penalty", "EUR/MWh", "Plant"),
    "bess_rte": ("Battery RTE", "%", "Plant"),
    "h2_target_kt": ("H2 supply target", "kt/yr", "Hydrogen"),
    "h2_storage_t": ("H2 storage", "t", "Hydrogen"),
    "elec_min_load_pct": ("Electrolyser min load", "%", "Hydrogen"),
    "elec_ramp_mw_h": ("Electrolyser ramp", "MW/h", "Hydrogen"),
    "elec_sec_kwh_kg": ("Electrolyser consumption", "kWh/kg", "Hydrogen"),
    "h2_shortfall_penalty": ("H2 shortfall penalty", "EUR/kg", "Hydrogen"),
    "bess_degradation": ("Battery degradation", "EUR/MWh", "Plant"),
    "elec_start_cost": ("Electrolyser start cost", "EUR/start", "Hydrogen"),
    "elec_min_up_h": ("Electrolyser min up time", "h", "Hydrogen"),
    "elec_min_down_h": ("Electrolyser min down time", "h", "Hydrogen"),
    "elec_degradation": ("Electrolyser degradation", "EUR/MWh", "Hydrogen"),
    "firm_demand_mw": ("Firm demand", "MW", "Demand"),
    "gas_min_load_pct": ("Gas min load", "%", "Gas"),
    "gas_ramp_pct_h": ("Gas ramp", "%/h", "Gas"),
    "gas_start_cost": ("Gas start cost", "EUR/start", "Gas"),
    "gas_min_up_h": ("Gas min up time", "h", "Gas"),
    "gas_min_down_h": ("Gas min down time", "h", "Gas"),
}
assert set(PARAMETERS) == set(DEFAULTS), "schema must cover every default parameter"


def relevant_parameters(model="sizing", cluster_key="brzezinka", algorithm="milp"):
    """Ordered list of parameter keys to show by default for this selection.

    Strict per-model matrix, filtered by what the cluster actually has or
    can build. The selected model decides the set; everything else stays
    hidden behind "Add parameter" for hypothesis testing. Mirrors the web
    app's relevantParams() exactly.
    """
    cl = CLUSTERS[cluster_key]
    can = {tech: cl[f"max_{tech}"] > 0 for tech in
           ("pv", "wind", "bess_mw", "gas", "electrolyser")}
    has = {tech: cl[tech] > 0 for tech in ("pv", "wind", "bess_mw", "gas", "electrolyser")}
    firm = cl["firm_block"] > 0
    show = []
    if model == "sizing":
        # capex only for technologies this cluster is deciding between
        if can["pv"]: show.append("capex_pv_m")
        if can["wind"]: show.append("capex_wind_m")
        if can["bess_mw"]: show += ["capex_bess_mw_m", "capex_bess_mwh_m"]
        if can["gas"] and has["gas"]: show.append("capex_gas_m")  # gas only where the cluster already has it
        if can["electrolyser"]: show.append("capex_electrolyser_m")
        show += ["opex_pct", "wacc", "life"]
        if can["electrolyser"]: show.append("h2_price")
        if can["bess_mw"]: show.append("ancillary_price")
        if can["gas"] and has["gas"]: show += ["gas_cost", "carbon_cost"]
        if can["bess_mw"]: show += ["bess_rte", "bess_degradation"]
        if firm: show += ["firm_demand_mw", "unserved_penalty"]
        if cluster_key == "zeeland":
            show += ["h2_target_kt", "h2_storage_t", "elec_sec_kwh_kg"]
    elif model == "dispatch":
        # Representative operating inputs per cluster, from the report:
        # Brzezinka solar+battery one grid connection (ancillary/arbitrage);
        # Ascenty 110 MW firm 24/7 PPA; Zeeland 30 kt/yr H2 supply;
        # Rio Cullen off-grid site demand + fuel-gas backup;
        # Centre Manche offshore wind PPA export.
        if cluster_key == "brzezinka":
            show += ["ancillary_price", "bess_rte", "bess_degradation"]
        elif cluster_key == "ascenty":
            show += ["firm_demand_mw", "ppa_price", "unserved_penalty",
                     "ancillary_price", "bess_rte", "bess_degradation"]
        elif cluster_key == "zeeland":
            show += ["h2_price", "h2_target_kt", "h2_storage_t",
                     "elec_min_load_pct", "elec_ramp_mw_h", "elec_sec_kwh_kg",
                     "h2_shortfall_penalty", "ancillary_price", "bess_rte",
                     "bess_degradation", "elec_start_cost", "elec_min_up_h",
                     "elec_min_down_h", "elec_degradation"]
        elif cluster_key == "rio_cullen":
            show += ["firm_demand_mw", "unserved_penalty", "gas_cost",
                     "carbon_cost", "gas_min_load_pct", "gas_ramp_pct_h",
                     "gas_start_cost", "gas_min_up_h", "gas_min_down_h",
                     "bess_rte", "bess_degradation"]
        elif cluster_key == "centre_manche":
            show += ["ppa_price", "ppa_share"]
    elif model == "investment":
        show += ["opex_pct", "wacc", "life", "tax", "gearing",
                 "debt_rate", "debt_tenor", "ppa_price", "ppa_share"]
        if has["electrolyser"]: show.append("h2_price")
        if has["gas"]: show += ["gas_cost", "carbon_cost"]
    elif model == "battery_stacking":
        if has["bess_mw"] or can["bess_mw"]:
            show += ["capex_bess_mw_m", "capex_bess_mwh_m",
                     "ancillary_price", "bess_rte", "bess_degradation"]
    elif model == "ppa_portfolio":
        show += ["ppa_price", "ppa_share"]
        if firm: show += ["firm_demand_mw", "unserved_penalty"]
    elif model == "ems_performance":
        if has["bess_mw"]: show += ["bess_rte", "bess_degradation"]
    # de-duplicate, keep schema order
    return [k for k in PARAMETERS if k in show]


def addable_parameters(model="sizing", cluster_key="brzezinka", algorithm="milp",
                       already_shown=()):
    """Hidden parameters the user can add for a hypothesis, short names only."""
    shown = set(relevant_parameters(model, cluster_key, algorithm)) | set(already_shown)
    return [k for k in PARAMETERS if k not in shown]
