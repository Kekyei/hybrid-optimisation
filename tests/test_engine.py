from hybrid_optimisation import solve, relevant_parameters, addable_parameters


def test_milp_brzezinka_sizing():
    r = solve("sizing", "brzezinka", "base", algorithm="milp")
    assert r["design_mw"]["wind"] == 245.0
    assert 100 < r["finance_eur_m"]["project_npv"] < 180


def test_rio_dispatch_meets_site_demand():
    r = solve("dispatch", "rio_cullen", "base", algorithm="milp")
    assert r["annual"]["firmness_pct"] > 95


def test_parameter_relevance():
    zeeland = relevant_parameters("sizing", "zeeland", "milp")
    brzezinka = relevant_parameters("sizing", "brzezinka", "milp")
    assert "h2_price" in zeeland and "h2_price" not in brzezinka
    assert "h2_price" in addable_parameters("sizing", "brzezinka", "milp")
    dispatch = relevant_parameters("dispatch", "brzezinka", "milp")
    assert "ancillary_price" in dispatch and "h2_price" not in dispatch
    battery = relevant_parameters("battery_stacking", "brzezinka", "milp")
    assert "ancillary_price" in battery


def test_strict_per_model_matrix():
    # Representative inputs per cluster + hypothesis; nothing irrelevant.
    assert relevant_parameters("dispatch", "brzezinka") == [
        "ancillary_price", "bess_rte", "bess_degradation"]
    assert set(relevant_parameters("dispatch", "ascenty")) == {
        "firm_demand_mw", "ppa_price", "unserved_penalty",
        "ancillary_price", "bess_rte", "bess_degradation"}
    assert set(relevant_parameters("dispatch", "rio_cullen")) == {
        "firm_demand_mw", "unserved_penalty", "gas_cost", "carbon_cost",
        "gas_min_load_pct", "gas_ramp_pct_h", "gas_start_cost",
        "gas_min_up_h", "gas_min_down_h", "bess_rte", "bess_degradation"}
    assert relevant_parameters("dispatch", "centre_manche") == [
        "ppa_price", "ppa_share"]
    assert "h2_target_kt" in relevant_parameters("dispatch", "zeeland")
    assert relevant_parameters("ems_performance", "centre_manche") == []
    investment = relevant_parameters("investment", "brzezinka")
    assert {"tax", "gearing", "debt_rate", "debt_tenor"} <= set(investment)
    assert "capex_pv_m" not in investment and "h2_price" not in investment


def test_all_clusters_dispatch_lp_milp():
    # LP is the optimistic bound: NPV >= MILP NPV (within solver gap).
    for cluster in ("brzezinka", "ascenty", "zeeland", "rio_cullen",
                    "centre_manche"):
        lp = solve("dispatch", cluster, "base", algorithm="lp")
        milp = solve("dispatch", cluster, "base", algorithm="milp")
        assert lp["finance_eur_m"]["project_npv"] >= \
            milp["finance_eur_m"]["project_npv"] - 15


def test_zeeland_dispatch_milp_supplies_hydrogen():
    from hybrid_optimisation.algorithms.milp import solve_milp
    r = solve_milp("dispatch", "zeeland", "base", algorithm="milp")
    a = r["annual"]
    assert r["design_mw"]["wind"] == 795.0
    assert r["design_mw"]["electrolyser"] == 250.0
    assert a["h2_delivered_kt"] == 30.0
    assert a["h2_compliance_pct"] == 100.0
    assert a["h2_shortfall_kt"] == 0.0
    # 30 kt at 50 kWh/kg = 1.5 TWh -> ~171 MW average, ~68% utilisation
    assert 165 < a["electrolyser_avg_mw"] < 178
    assert 65 < a["electrolyser_utilisation_pct"] < 72
    assert "h2_target_kt" in relevant_parameters("dispatch", "zeeland", "milp")


def test_zeeland_dispatch_small_storage_reports_shortfall():
    from hybrid_optimisation.algorithms.milp import solve_milp
    r = solve_milp("dispatch", "zeeland", "base", {"h2_storage_t": 20},
                   algorithm="milp")
    assert r["annual"]["h2_compliance_pct"] < 100.0
    assert r["annual"]["h2_shortfall_kt"] > 0


def test_zeeland_dispatch_minlp_nonlinear_efficiency():
    from hybrid_optimisation.algorithms.milp import solve_milp
    milp = solve_milp("dispatch", "zeeland", "base", algorithm="milp")
    minlp = solve_milp("dispatch", "zeeland", "base", algorithm="minlp")
    assert minlp["annual"]["h2_delivered_kt"] == 30.0
    # curved efficiency: more electricity per kg than the linear 50 kWh/kg
    assert minlp["annual"]["electrolyser_sec_kwh_kg"] > 50.0
    assert minlp["annual"]["electrolyser_avg_mw"] > milp["annual"]["electrolyser_avg_mw"]
    assert minlp["finance_eur_m"]["project_npv"] < milp["finance_eur_m"]["project_npv"]
