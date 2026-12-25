# Hybrid Optimisation

Techno-economic optimisation of hybrid renewable energy systems, segmented
the way an Integrated Power Modelling team works:

**Models** — Sizing · Dispatch · Investment · Battery stacking · PPA/portfolio · EMS performance
**Algorithms** — MILP · MILP piecewise-linear · LP relaxation · Genetic metaheuristic · MINLP-style nonlinear · Greedy EMS
**Clusters** — Brzezinka (PL) · Ascenty/Casa dos Ventos (BR) · Zeeland/OranjeWind (NL) · Rio Cullen (AR) · Centre Manche 2 (FR)
**Scenarios** — Base · High price · Cannibalisation · Capex inflation · Low resource · Fuel/carbon stress

Outputs: optimal design, project & equity NPV/IRR, LCOE, DSCR, capture price,
firmness, curtailment, battery cycles, CO2, dispatch profile.

> Screening model. Profiles and prices are synthetic; asset names/capacities
> come from TotalEnergies' Sustainability & Climate 2026 Progress Report.
> This is not OptimHYSe.

## Install

```bash
pip install -e .
```

## Use

```bash
hybrid-optimisation --model sizing --cluster brzezinka --algorithm milp
hybrid-optimisation --model sizing --cluster zeeland --compare
hybrid-optimisation --model battery_stacking --cluster brzezinka --list-parameters
python examples/run_compare.py
```

```python
from hybrid_optimisation import solve, compare_algorithms, relevant_parameters

result = solve("sizing", "ascenty", "base", algorithm="minlp")
print(result["design_mw"], result["finance_eur_m"])
```

## Layout

```
src/hybrid_optimisation/
  data.py          clusters, models, scenarios, defaults
  profiles.py      synthetic resource/price profiles, finance helpers
  parameters.py    parameter schema + relevance rules (what the UI shows)
  simulation.py    rule-based dispatch physics + finance
  engine.py        solve() / compare_algorithms()
  cli.py           command line
  algorithms/
    milp.py        MILP exact · MILP piecewise-linear · LP relaxation
    genetic.py     genetic-algorithm metaheuristic
    minlp.py       MINLP-style nonlinear (differential evolution)
    greedy.py      greedy EMS heuristic
    _search.py     shared sizing-search helpers
tests/
examples/
```

## Parameters

Only parameters relevant to the selected model are shown, filtered by
cluster — a strict per-model matrix (e.g. Sizing/Brzezinka shows PV, wind
and battery capex, WACC, life, opex, ancillary and battery RTE only;
Dispatch/Brzezinka shows battery RTE only; Investment shows the finance
set). The rest are available through **Add parameter** for hypothesis
testing. Rules live in `parameters.py`: `relevant_parameters()` and
`addable_parameters()`, mirroring the web app.

## Web demo (GitHub Pages)

`web/` is a static front-end (no build step, no database) deployed on
GitHub Pages via `.github/workflows/pages.yml` on every push to `main`,
live at https://kekyei.github.io/hybrid-optimisation/. It runs the full engine live in
the browser: `web/engine.js` is a formula-for-formula JS port of the
Python package (data, profiles, simulation, parameter relevance, all
6 algorithms), with HiGHS compiled to WebAssembly (loaded from CDN) for
the MILP family. Any model × cluster × scenario × algorithm combination
recalculates with edited inputs; the left pane lists only the parameters
relevant to the selected model + cluster, with Add parameter for
hypothesis tests. Numbers match the Python engine (e.g. Brzezinka sizing
MILP NPV EUR 135.4m); GA/MINLP use a different RNG sequence than numpy,
so those match approximately.
