"""Command line: hybrid-optimisation --model dispatch --cluster brzezinka --algorithm minlp"""
import argparse, json
from .data import CLUSTERS, MODELS, SCENARIOS, ALGORITHMS
from .engine import solve, compare_algorithms
from .parameters import PARAMETERS, relevant_parameters, addable_parameters


def main():
    ap = argparse.ArgumentParser(prog="hybrid-optimisation")
    ap.add_argument("--model", default="dispatch", choices=list(MODELS))
    ap.add_argument("--cluster", default="brzezinka", choices=list(CLUSTERS))
    ap.add_argument("--scenario", default="base", choices=list(SCENARIOS))
    ap.add_argument("--algorithm", default="milp", choices=list(ALGORITHMS))
    else:
        try:
            print(json.dumps(solve(a.model, a.cluster, a.scenario,
                                   algorithm=a.algorithm),
                             indent=1))
        except RuntimeError as exc:
            ap.exit(1, f"error: {exc}\n")


if __name__ == "__main__":
    main()
