"""Same question, every algorithm."""
from hybrid_optimisation import compare_algorithms

for row in compare_algorithms("dispatch", "brzezinka", "base"):
    print(f"{row['algorithm']:16} NPV EUR{row['project_npv_eur_m']}m "
          f"IRR {row['project_irr_pct']}% LCOE {row['lcoe_eur_mwh']} "
          f"({row['runtime_s']}s) design={row['design_mw']}")
