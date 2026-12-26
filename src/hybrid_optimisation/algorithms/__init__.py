"""Algorithm registry: LP, MILP and MINLP formulations of one model."""
from .milp import solve_milp

REGISTRY = {
    "lp": lambda m, c, s, i: solve_milp(m, c, s, i, "lp"),
    "milp": lambda m, c, s, i: solve_milp(m, c, s, i, "milp"),
    "minlp": lambda m, c, s, i: solve_milp(m, c, s, i, "minlp"),
}
