"""Writes tests/receipt_cases.json: inputs and Python results the JS receipt must reproduce.

    python -m tests.make_receipt_cases
"""
import json
from pathlib import Path

import numpy as np

from src.receipt import RC, receipt

MODEL = {
    "price": {"built": 4.0, "trees": -3.0, "irrigated": 0.0, "dry": 3.0, "water": -2.5},
    "price_draws": None,
    "spill_edges_m": [0, 90, 180, 270, 360],
    "spill_c": [1.0, 0.7, 0.5, 0.3],
    "spill_ref_c": 3.0,
}
N = 10


def grid_case(name, frac_fn, rows, cols, g):
    frac = np.zeros((5, N, N))
    for r in range(N):
        for c in range(N):
            frac[:, r, c] = [frac_fn(r, c).get(k, 0.0) for k in RC]
    mask = np.zeros((N, N), bool)
    mask[rows[0]:rows[1], cols[0]:cols[1]] = True
    pop = np.full((N, N), 10.0)
    res = receipt(mask, frac, g, MODEL, pop)
    return {"name": name, "ny": N, "nx": N, "dx": 90, "frac": frac.round(4).tolist(), "mask": mask.astype(int).tolist(),
            "pop": pop.tolist(), "scenario": g, "expected": res}


def cases():
    return [
        grid_case("dense housing on irrigated fields", lambda r, c: {"irrigated": 1.0}, (4, 6), (4, 6), {"built": 1.0}),
        grid_case("park on dry open land", lambda r, c: {"dry": 1.0}, (3, 6), (3, 6),
                  {"trees": 0.5, "irrigated": 0.45, "water": 0.05}),
        grid_case("housing on mixed land", lambda r, c: {"built": 0.5, "irrigated": 0.5} if c < 5 else {"dry": 1.0},
                  (2, 7), (3, 7), {"built": 0.75, "irrigated": 0.15, "trees": 0.10}),
    ]


if __name__ == "__main__":
    out = {"model": MODEL, "cases": cases()}
    Path(__file__).with_name("receipt_cases.json").write_text(json.dumps(out, indent=1))
    print("wrote tests/receipt_cases.json")
