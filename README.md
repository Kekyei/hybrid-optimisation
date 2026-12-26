# Hybrid Optimisation

Techno-economic optimisation of hybrid renewable energy systems, segmented
the way an Integrated Power Modelling team works. One physical model,
three formulations — **LP, MILP, MINLP** — across five report-anchored
asset clusters and six hypotheses.

**Live demo:** https://kekyei.github.io/hybrid-optimisation/

**Hypotheses** — Sizing · Dispatch · Investment · Battery stacking ·
PPA/portfolio · EMS performance
**Clusters** — Brzezinka (PL) · Ascenty/Casa dos Ventos (BR) ·
Zeeland/OranjeWind (NL) · Rio Cullen (AR) · Centre Manche 2 (FR)
**Scenarios** — Base · High price · Cannibalisation · Capex +25% ·
Low resource · Fuel/carbon stress

> Screening model. Profiles and prices are synthetic; asset
> names/capacities come from TotalEnergies' Sustainability & Climate 2026
> Progress Report. This is not OptimHYSe.

## The model

288 representative hours (12 days × 24 h), weighted to 8,760 h/yr.
Every hour, for every cluster:

```
renewables used + gas + battery discharge + unserved
  = firm demand + export + battery charge + electrolyser
soc[h+1] = soc[h] + eta*charge[h] - discharge[h]/eta
export[h] + ancillary reserve[h] <= grid cap
```

Objective: maximise operating profit (export + PPA/firm + H2 + ancillary
revenue − fuel/carbon − degradation − shortfall penalties), with
annualised capex charged in Sizing. Finance outputs: project/equity
NPV and IRR, LCOE, DSCR, payback, capture price, curtailment, firmness,
battery cycles, CO2.

| Formulation | Commitment | Equipment curves |
|---|---|---|
| LP | fractional (relaxed) | linear — optimistic bound |
| MILP | integer on/off | linear |
| MINLP | integer + start costs + min up/down | curved part-load efficiency (ordered piecewise segments) |

MINLP curves: electrolyser kg/MWh peaks near 60% load; gas fuel cost per
MWh rises at part load (segment multipliers 1.45 / 1.10 / 0.95).

## Representative inputs per cluster (Dispatch)

Inputs change with cluster + hypothesis; only relevant parameters show.
Design MW defaults to the report design and is editable (caps in Sizing,
exact fixed design otherwise). Nothing is hidden in the backend.

| Cluster | Report anchor | Dispatch inputs shown |
|---|---|---|
| Brzezinka | 303 MW solar + 106 MW battery, one grid connection, wind under study | ancillary price, battery RTE, degradation |
| Ascenty | 110 MW firm 24/7 from 0.3 GW solar+wind | firm demand, PPA price, unserved penalty, ancillary, RTE, degradation |
| Zeeland | 795 MW OranjeWind + 250 MW electrolyser, 30 kt H2/yr | H2 price/target/storage, electrolyser min load/ramp/consumption/start/min up-down/degradation, shortfall penalty, ancillary, RTE, degradation |
| Rio Cullen | 8.4 MW wind + 9.2 MWh battery, site demand, fuel-gas backup | firm demand, unserved penalty, gas/carbon cost, gas min load/ramp/start/min up-down, RTE, degradation |
| Centre Manche 2 | 1.5 GW offshore wind, FID 2029 | PPA price, PPA share |

Zeeland H2: 30 kt/yr at 50 kWh/kg = 1.5 TWh/yr, so the 250 MW
electrolyser averages ~171 MW (68% utilisation) in MILP; MINLP curved
efficiency raises this to ~184 MW at 53.6 kWh/kg real consumption.

## Replicate

```bash
pip install -e .
hybrid-optimisation --model dispatch --cluster zeeland --algorithm minlp
hybrid-optimisation --model dispatch --cluster rio_cullen --algorithm milp
hybrid-optimisation --compare --model dispatch --cluster ascenty
hybrid-optimisation --list-parameters --model dispatch --cluster brzezinka
python -m pytest tests/ -q
```

Python API:

```python
from hybrid_optimisation import solve, relevant_parameters
r = solve("dispatch", "zeeland", "base", algorithm="minlp")
print(r["annual"]["h2_delivered_kt"], r["finance_eur_m"]["project_npv"])
```

## Layout (lean, commented)

```
src/hybrid_optimisation/
  data.py        clusters, scenarios, defaults, LP/MILP/MINLP labels
  parameters.py  parameter schema + per-cluster/hypothesis relevance
  profiles.py    synthetic wind/solar/price profiles, finance helpers
  algorithms/
    milp.py      the one formulation builder (LP/MILP/MINLP), HiGHS
  engine.py      solve() / compare_algorithms()
  cli.py         command line
web/
  engine.js      formula-for-formula JS port, HiGHS WASM
  index.html     ribbon UI, relevant inputs, charts, Help, Algorithm tab
tests/           relevance matrix, all-cluster LP/MILP, Zeeland H2/MINLP
```

Solver: HiGHS (scipy in Python, WASM in browser), MIP gap 3%.
No database, no licence, stateless calculation.
