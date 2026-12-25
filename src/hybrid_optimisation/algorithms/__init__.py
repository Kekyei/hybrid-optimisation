"""Algorithm registry: one module per algorithm/formulation family."""
from .milp import solve_milp
from .genetic import solve_genetic
from .minlp import solve_minlp
from .greedy import solve_greedy
from .screening import SCREENING_CLASSES, solve_screening

REGISTRY = {
    "milp": lambda m, c, s, i: solve_milp(m, c, s, i, "milp"),
    "milp_pwl": lambda m, c, s, i: solve_milp(m, c, s, i, "milp_pwl"),
    "lp_relaxation": lambda m, c, s, i: solve_milp(m, c, s, i, "lp_relaxation"),
    "metaheuristic_ga": solve_genetic,
    "minlp": solve_minlp,
    "greedy": solve_greedy,
}
for _cls in SCREENING_CLASSES:
    REGISTRY[_cls] = (lambda cls: lambda m, c, s, i:
                      solve_screening(m, c, s, i, algorithm=cls))(_cls)
REGISTRY = {k: REGISTRY[k] for k in
            ["milp", "milp_pwl", "lp_relaxation", *SCREENING_CLASSES,
             "metaheuristic_ga", "minlp", "greedy"]}
