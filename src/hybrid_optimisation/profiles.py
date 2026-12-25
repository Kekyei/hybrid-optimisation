"""Synthetic resource/price profiles and finance helpers."""
import math
import numpy as np
from .data import HOURS

def profiles(cluster, resource_mult=1.0):
    """Deterministic synthetic CF + price profiles, 12 representative days."""
    pv_cf, wind_cf, price = [], [], []
    for d in range(12):
        season = math.sin(2 * math.pi * (d * 30.4 - 80) / 365)   # +1 summer
        for h in range(24):
            t = d * 24 + h
            noise = 0.5 + 0.5 * math.sin(t * 12.9898) * math.sin(t * 3.7)
            solar = max(0.0, math.sin(math.pi * (h - 6) / 12)) ** 1.4
            solar *= (0.72 + 0.38 * season) * (0.55 + 0.45 * noise)
            pv_cf.append(min(0.95, solar * cluster["solar_scale"] * resource_mult))
            wind = 0.38 + 0.16 * math.sin(t / 29.0) - 0.10 * season + 0.10 * (noise - 0.5)
            wind_cf.append(min(0.95, max(0.02, wind * cluster["wind_scale"] * resource_mult)))
            # evening peak, midday solar cannibalisation dip
            shape = 1 + 0.45 * math.exp(-((h - 19) ** 2) / 6) + 0.25 * math.exp(-((h - 8) ** 2) / 4) \
                    - 0.38 * max(0.0, math.sin(math.pi * (h - 9) / 8))
            price.append(cluster["price"] * shape * (1 - 0.08 * season))
    return np.array(pv_cf), np.array(wind_cf), np.array(price)


def crf(rate, years):
    return rate * (1 + rate) ** years / ((1 + rate) ** years - 1) if rate > 0 else 1 / years


def irr_of(capex, annual_cf, years):
    """IRR of -capex then flat annual_cf, by bisection. NaN if no sign change."""
    def npv(r):
        return -capex + annual_cf * ((1 - (1 + r) ** -years) / r if abs(r) > 1e-9 else years)
    lo, hi = -0.9, 3.0
    if npv(lo) * npv(hi) > 0:
        return float("nan")
    for _ in range(90):
        mid = (lo + hi) / 2
        lo, hi = (lo, mid) if npv(lo) * npv(mid) <= 0 else (mid, hi)
    return (lo + hi) / 2
