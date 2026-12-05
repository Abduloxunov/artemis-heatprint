"""Heat Receipt: Python reference of the arithmetic the app runs in the browser.

Spec: docs/specs/receipt-engine.md. The JS in app/app.js must give the same numbers on the
cases in tests/receipt_cases.json (checked by tests/test_receipt.py for Python).
"""
from __future__ import annotations

import numpy as np
from scipy import ndimage

RC = ("built", "trees", "irrigated", "dry", "water")
NEAR_BANDS_M = ((0, 135), (135, 225), (225, 315))  # reported as ~100 / ~200 / ~300 m
AFFECTED_C = 0.1
CROWN_M2 = 50.0  # one mature tree crown, rough


def spill_at(d: np.ndarray, edges, c) -> np.ndarray:
    """Measured spillover (degrees C) for distances d: value of the band (lo, hi] containing d, 0 beyond."""
    out = np.zeros(np.shape(d), "float64")
    for lo, hi, v in zip(edges[:-1], edges[1:], c):
        out[(d > lo) & (d <= hi)] = v
    return out


def receipt(mask: np.ndarray, frac: np.ndarray, g: dict, model: dict, pop: np.ndarray, dx: float = 90.0) -> dict:
    """mask: (ny, nx) bool project cells; frac: (5, ny, nx) current shares of RC; g: scenario shares
    by class (missing = 0, must sum to 1); model: price (dict), price_draws (n, 5) or None,
    spill_edges_m, spill_c, spill_ref_c; pop: (ny, nx) residents per cell."""
    if not mask.any():
        raise ValueError("the project covers no cell")
    gv = np.array([g.get(r, 0.0) for r in RC], "float64")
    if abs(gv.sum() - 1) > 1e-6:
        raise ValueError("scenario shares must sum to 1")
    p = np.array([model["price"][r] for r in RC], "float64")
    f = frac[:, mask].astype("float64")  # (5, nP)
    change = gv[:, None] - f
    onsite = float((p @ change).mean())
    out = {"cells": int(mask.sum()), "area_ha": round(mask.sum() * dx * dx / 1e4, 2), "onsite_c": onsite}
    if model.get("price_draws") is not None:
        dm = (np.asarray(model["price_draws"]) @ change).mean(axis=1)
        out["onsite_lo_c"], out["onsite_hi_c"] = (float(v) for v in np.percentile(dm, [5, 95]))

    d = ndimage.distance_transform_edt(~mask) * dx
    dj = spill_at(d, model["spill_edges_m"], model["spill_c"]) * onsite / model["spill_ref_c"]
    dj[mask] = 0.0
    out["near_c"] = [float(dj[(d > lo) & (d <= hi)].mean()) if ((d > lo) & (d <= hi)).any() else 0.0
                     for lo, hi in NEAR_BANDS_M]
    affected = (~mask) & (np.abs(dj) >= AFFECTED_C)
    out["affected_ha"] = round(affected.sum() * dx * dx / 1e4, 2)
    out["residents_onsite"] = float(pop[mask].sum())
    out["residents_affected"] = float(pop[mask].sum() + pop[affected].sum())

    pg = float(p @ gv)
    slope = model["price"]["trees"] - pg  # d(onsite)/dt when t of the scenario turns into canopy
    if onsite <= 0:
        t = 0.0
    elif slope < 0 and -onsite / slope <= 1:
        t = -onsite / slope
    else:
        t = None
    out["neutral_canopy_share"] = t
    out["neutral_trees"] = None if t is None else round(t * mask.sum() * dx * dx / CROWN_M2)
    return out
