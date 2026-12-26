# Hybrid Optimisation

Techno-economic optimisation of hybrid renewable energy systems, segmented
the way an Integrated Power Modelling team works:

**Models** — Sizing · Dispatch · Investment · Battery stacking · PPA/portfolio · EMS performance
**Algorithms** — LP · MILP · MILP piecewise-linear · QP · MIQP · QCP · MIQCP · SOCP · MISOCP · Bilinear · Genetic metaheuristic · MINLP-style nonlinear · Greedy EMS
**Clusters** — Brzezinka (PL) · Ascenty/Casa dos Ventos (BR) · Zeeland/OranjeWind (NL) · Rio Cullen (AR) · Centre Manche 2 (FR)
**Scenarios** — Base · High price · Cannibalisation · Capex inflation · Low resource · Fuel/carbon stress

Outputs: optimal design, project & equity NPV/IRR, LCOE, DSCR, capture price,
firmness, curtailment, battery cycles, CO2, dispatch profile.

**Zeeland Dispatch (MILP)** is representative operation of the report design:
795 MW OranjeWind + 250 MW electrolyser must supply 30 kt H2/yr
(1.5 TWh at 50 kWh/kg, ~171 MW average electrolyser load, ~68% utilisation).
Hourly decisions: electrolyser commitment/min-load/ramp, H2 storage and
continuous delivery (shortfall penalised), battery charge/discharge with
degradation cost, ancillary reserve and grid export sharing the connection.
All H2 parameters are editable inputs; outputs include H2 delivered/shortfall/
compliance, electrolyser utilisation and storage maximum.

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
    gurobi_models.py  optional exact backend for LP..Bilinear (gurobipy + licence)
    genetic.py     genetic-algorithm metaheuristic
    minlp.py       MINLP-style nonlinear (differential evolution)
    greedy.py      greedy EMS heuristic
    _search.py     shared sizing-search helpers
tests/
examples/
```

## Model classes

| Class | Objective | Constraints | Integer? | Energy use case here | Open stack (default) | Gurobi (`--solver gurobi`) |
|---|---|---|---|---|---|---|
| LP | Linear NPV | Linear | No | Fast bound, dispatch screening | HiGHS exact | Exact |
| MILP | Linear NPV | Linear | Gas on/off | Sizing + unit commitment | HiGHS exact | Exact |
| MILP-PWL | Linear (segments) | Linear | Gas on/off | Convex part-load fuel cost | HiGHS exact | — (open only) |
| QP | Convex quadratic degradation `Σ(charge²+discharge²)` | Linear | No | Battery wear-aware sizing | Screening DE | Exact QP |
| MIQP | Quadratic degradation | Linear | Modules + on/off | Wear + whole equipment blocks | Screening DE | Exact MIQP |
| QCP | Linear NPV | Convex quadratic export-variance cap | No | Smooth grid export profile | Screening DE penalty | Exact QCP |
| MIQCP | Linear NPV | Quadratic cap | Modules + on/off | Smooth export + whole blocks | Screening DE penalty | Exact MIQCP |
| SOCP | Linear NPV | Cone `||export−target||₂ ≤ cap` | No | Export smoothing; AC-OPF relaxation family | Screening DE penalty | Exact SOCP (cone) |
| MISOCP | Linear NPV | Cone cap | Modules + on/off | Cone cap + whole blocks | Screening DE penalty | Exact MISOCP |
| Bilinear | Product `capacity × export` (cannibalisation) | Linear coupling | No | Capture-price erosion as you build | Screening DE | Exact non-convex (`NonConvex=2`) |
| MINLP | Nonlinear efficiency curves | Nonlinear | Modules | Part-load gas/electrolyser physics | DE (MINLP-style) | Not yet (see below) |
| Genetic / Greedy | NPV fitness / rules | Simulation | Snapped / fixed | Heuristic baseline | GA / rules | — (open only) |

LP/MILP/MILP-PWL solve exactly with HiGHS (WASM in the browser, scipy/HiGHS
in Python). On the open stack the quadratic/conic/bilinear classes are
screening-grade: differential evolution over capacities with the
class-defining term (degradation penalty, variance/cone violation,
cannibalisation product) evaluated on the rule-based dispatch. Reported
NPV is the unpenalised finance NPV, with the class penalty stated in the
solver label. No optimality proof is claimed for screening classes.
With `--solver gurobi` those same classes solve exactly (next section);
note the exact QCP/SOCP export cap is a hard constraint, so it can be
infeasible for a fixed design where screening would only penalise it.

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

## Exact solver (Gurobi, optional)

`algorithms/gurobi_models.py` formulates LP, MILP, QP, MIQP, QCP, MIQCP,
SOCP, MISOCP and Bilinear exactly in gurobipy — same 288 representative
hours, capacities and finance as the MILP model, with the class term
native (quadratic degradation objective, quadratic/cone export cap,
integer modules, non-convex product with `NonConvex=2`). MINLP is not
in the Gurobi backend yet: curved part-load efficiency needs Gurobi ≥ 12
nonlinear expressions (`nlfunc`) with variable ratios; it stays with the
differential-evolution solver. The web demo is unchanged — Gurobi is
native licensed software and cannot run in a browser.

```bash
pip install '.[gurobi]'        # optional extra, never a hard dependency
hybrid-optimisation --model sizing --cluster brzezinka --algorithm qp --solver gurobi
```

```python
from hybrid_optimisation import solve
result = solve("sizing", "brzezinka", "base", algorithm="socp", solver="gurobi")
print(result["design_mw"], result["finance_eur_m"]["project_npv"], result["gurobi"])
```

### Licence: free academic, unlimited

`pip install gurobipy` alone ships a **size-limited licence** (2,000
variables / 2,000 linear constraints; only 200 variables for quadratic
models; non-production). The full model is ~3,174 variables and ~3,458
constraints, so it needs a full licence. For students/faculty that is
free and unlimited:

1. Register at **gurobi.com** with your university email address.
2. In your Gurobi account, request an **Academic licence** (single-user)
   and accept the academic terms (learning/research, not commercial
   production).
3. Activate it on your machine: `grbgetkey <your-key>` writes the licence
   file (or download the licence file and set `GRB_LICENSE_FILE` to its
   path). You may need to be on the university network/VPN when the
   licence is issued/renewed.
4. Verify: `gurobi_cl --license`, or run the command above — the
   "size-limited" banner/error should be gone.

Without gurobipy, `--solver gurobi` fails with the install command;
with only the size-limited licence it fails stating the model size and
these steps. The default `--solver open` never needs a licence.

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
