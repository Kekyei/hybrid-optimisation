# Hybrid Optimisation

Techno-economic optimisation of hybrid renewable energy systems, segmented
the way an Integrated Power Modelling team works:

**Models** — Sizing · Dispatch · Investment · Battery stacking · PPA/portfolio · EMS performance
**Algorithms** — LP · MILP · MILP piecewise-linear · QP · MIQP · QCP · MIQCP · SOCP · MISOCP · Bilinear · Genetic metaheuristic · MINLP-style nonlinear · Greedy EMS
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
    screening.py   QP/MIQP/QCP/MIQCP/SOCP/MISOCP/Bilinear screening (DE + class penalty)
    genetic.py     genetic-algorithm metaheuristic
    minlp.py       MINLP-style nonlinear (differential evolution)
    greedy.py      greedy EMS heuristic
    _search.py     shared sizing-search helpers
tests/
examples/
```

## Model classes

| Class | Objective | Constraints | Integer? | Energy use case here | Solver (open stack) |
|---|---|---|---|---|---|
| LP | Linear NPV | Linear | No | Fast bound, dispatch screening | HiGHS exact |
| MILP | Linear NPV | Linear | Gas on/off | Sizing + unit commitment | HiGHS exact |
| MILP-PWL | Linear (segments) | Linear | Gas on/off | Convex part-load fuel cost | HiGHS exact |
| QP | Convex quadratic degradation `Σ(charge²+discharge²)` | Linear | No | Battery wear-aware sizing | Screening DE |
| MIQP | Quadratic degradation | Linear | Modules | Wear + whole equipment blocks | Screening DE |
| QCP | Linear NPV | Convex quadratic export-variance cap | No | Smooth grid export profile | Screening DE penalty |
| MIQCP | Linear NPV | Quadratic cap | Modules | Smooth export + whole blocks | Screening DE penalty |
| SOCP | Linear NPV | Cone `||export−target||₂ ≤ cap` | No | Export smoothing; AC-OPF relaxation family | Screening DE penalty |
| MISOCP | Linear NPV | Cone cap | Modules | Cone cap + whole blocks | Screening DE penalty |
| Bilinear | Product `capacity × export` (cannibalisation) | Linear coupling | No | Capture-price erosion as you build | Screening DE |
| MINLP | Nonlinear efficiency curves | Nonlinear | Modules | Part-load gas/electrolyser physics | DE (MINLP-style) |
| Genetic / Greedy | NPV fitness / rules | Simulation | Snapped / fixed | Heuristic baseline | GA / rules |

LP/MILP/MILP-PWL solve exactly with HiGHS (WASM in the browser, scipy/HiGHS
in Python). The quadratic/conic/bilinear classes are screening-grade:
differential evolution over capacities with the class-defining term
(degradation penalty, variance/cone violation, cannibalisation product)
evaluated on the rule-based dispatch. Reported NPV is the unpenalised
finance NPV, with the class penalty stated in the solver label. No
optimality proof is claimed for screening classes.

### Literature techniques behind the classes

- **SOCP branch-flow relaxation** (Baran & Wu; Farivar & Low): AC optimal
  power flow relaxed to second-order cones — the export cone here is the
  same cone family applied to profile smoothing.
- **MIQP battery degradation**: quadratic throughput/ageing costs are the
  standard convex proxy for cycle wear in storage dispatch.
- **Bilinear complementarity & McCormick envelopes**: products such as
  price × quantity or efficiency × load are relaxed with McCormick
  envelopes and tightened by spatial branch-and-bound in exact solvers.
- **Benders decomposition**: sizing master problem + hourly dispatch
  subproblems is the natural scale-up path for larger hour sets.
- **Piecewise-linear convexification** (MILP-PWL): segmented fuel/efficiency
  curves keep a proven optimum while approximating curved physics.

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
13 algorithms), with HiGHS compiled to WebAssembly (loaded from CDN) for
the MILP family. Any model × cluster × scenario × algorithm combination
recalculates with edited inputs; the left pane lists only the parameters
relevant to the selected model + cluster, with Add parameter for
hypothesis tests. Numbers match the Python engine (e.g. Brzezinka sizing
MILP NPV EUR 135.4m); GA/MINLP use a different RNG sequence than numpy,
so those match approximately.
