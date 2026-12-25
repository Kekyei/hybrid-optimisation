from hybrid_optimisation import solve, relevant_parameters, addable_parameters


def test_milp_brzezinka_sizing():
    r = solve("sizing", "brzezinka", "base", algorithm="milp")
    assert r["design_mw"]["wind"] == 245.0
    assert 100 < r["finance_eur_m"]["project_npv"] < 180


def test_greedy_dispatch_runs():
    r = solve("dispatch", "rio_cullen", "base", algorithm="greedy")
    assert r["annual"]["firmness_pct"] > 95


def test_parameter_relevance():
    zeeland = relevant_parameters("sizing", "zeeland", "milp")
    brzezinka = relevant_parameters("sizing", "brzezinka", "milp")
    assert "h2_price" in zeeland and "h2_price" not in brzezinka
    assert "h2_price" in addable_parameters("sizing", "brzezinka", "milp")
    dispatch = relevant_parameters("dispatch", "brzezinka", "milp")
    assert "ancillary_price" not in dispatch
    battery = relevant_parameters("battery_stacking", "brzezinka", "milp")
    assert "ancillary_price" in battery


def test_strict_per_model_matrix():
    # the selected model decides the set; nothing irrelevant shows
    assert relevant_parameters("sizing", "brzezinka") == [
        "capex_pv_m", "capex_wind_m", "capex_bess_mw_m", "capex_bess_mwh_m",
        "opex_pct", "wacc", "life", "ancillary_price", "bess_rte"]
    assert relevant_parameters("dispatch", "brzezinka") == ["bess_rte"]
    assert relevant_parameters("battery_stacking", "brzezinka") == [
        "capex_bess_mw_m", "capex_bess_mwh_m", "ancillary_price", "bess_rte"]
    assert relevant_parameters("ppa_portfolio", "ascenty") == [
        "ppa_price", "ppa_share", "unserved_penalty"]
    assert relevant_parameters("ems_performance", "centre_manche") == []
    investment = relevant_parameters("investment", "brzezinka")
    assert {"tax", "gearing", "debt_rate", "debt_tenor"} <= set(investment)
    assert "capex_pv_m" not in investment and "h2_price" not in investment
