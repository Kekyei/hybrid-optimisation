"""Command line: hybrid-optimisation --model sizing --cluster brzezinka --algorithm minlp"""
import argparse, json
from .data import CLUSTERS, MODELS, SCENARIOS, ALGORITHMS
from .engine import solve, compare_algorithms
from .parameters import PARAMETERS, relevant_parameters, addable_parameters


def main():
    ap = argparse.ArgumentParser(prog="hybrid-optimisation")
    ap.add_argument("--model", default="sizing", choices=list(MODELS))
    ap.add_argument("--cluster", default="brzezinka", choices=list(CLUSTERS))
    ap.add_argument("--scenario", default="base", choices=list(SCENARIOS))
    ap.add_argument("--algorithm", default="milp", choices=list(ALGORITHMS))
    ap.add_argument("--solver", default="open", choices=["open", "gurobi"],
                    help="open (default, HiGHS/screening) or gurobi (exact, "
                         "optional gurobipy + licence; LP/MILP/QP/MIQP/QCP/"
                         "MIQCP/SOCP/MISOCP/Bilinear)")
    ap.add_argument("--compare", action="store_true", help="run every algorithm")
    ap.add_argument("--list-parameters", action="store_true",
                    help="show relevant vs addable parameters for this selection")
    a = ap.parse_args()
    if a.list_parameters:
        rel = relevant_parameters(a.model, a.cluster, a.algorithm)
        add = addable_parameters(a.model, a.cluster, a.algorithm)
        print("Shown by default:")
        for k in rel: print(f"  {PARAMETERS[k][0]} ({PARAMETERS[k][1]})")
        print("Available via Add parameter:")
        for k in add: print(f"  {PARAMETERS[k][0]} ({PARAMETERS[k][1]})")
    elif a.compare:
        print(json.dumps(compare_algorithms(a.model, a.cluster, a.scenario), indent=1))
    else:
        try:
            print(json.dumps(solve(a.model, a.cluster, a.scenario,
                                   algorithm=a.algorithm, solver=a.solver),
                             indent=1))
        except RuntimeError as exc:
            ap.exit(1, f"error: {exc}\n")


if __name__ == "__main__":
    main()
