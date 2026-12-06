"""How much of the measured spillover could Landsat's thermal blur produce on its own?

Model: every 90 m cell that became built-up 2018-2022 (majority class not built in 2017 and 2018,
built in 2022 and 2023) carries the same temperature excess; the excess is blurred with a Gaussian
point spread function and averaged back to 90 m. The blurred field over cells whose class never
changed, by distance band from new built-up land, is the spillover that blur alone would show.
It is scaled so that the blurred new built-up cells carry the measured on-site effect (cropland ->
built, the same reference as the receipt), which makes it an upper bound for blur.

PSF widths: Landsat 8 TIRS edge extent (10-90 % rise) 184-198 m measured on orbit (Wenny et al. 2015,
Remote Sensing 7:1962); for a Gaussian the edge extent is 2.563 sigma, so sigma ~ 72-77 m; the Landsat 9
TIRS-2 requirement (< 240 m) gives sigma <= 94 m; 64 m brackets a sharper sensor.

Reads only committed app data (outputs/app/data) and outputs/spillover.csv, so it runs in the web stage
after export_web. Writes outputs/spillover_blur_check.csv.
"""
from __future__ import annotations

import base64
import json
import re

import numpy as np
import pandas as pd
from scipy import ndimage

from . import config as C

SIGMAS_M = (64, 75, 94)
FINE_M = 10  # blur on a 10 m grid, then average to 90 m
BUILT = 7  # IO LULC class code


def _js(name: str) -> dict:
    text = (C.OUT_DIR / "app" / "data" / f"{name}.js").read_text(encoding="utf-8")
    return json.loads(re.search(r"window\.HP\.\w+ = (.*);\s*$", text, re.S).group(1))


def _arr(s: str, dtype: str, shape: tuple) -> np.ndarray:
    return np.frombuffer(base64.b64decode(s), dtype=np.dtype(dtype).newbyteorder("<")).reshape(shape)


def blur_only(newbuilt: np.ndarray, unchanged: np.ndarray, edges, sigma_m: float, cell_m: int) -> tuple[float, list]:
    """Blurred share of a unit excess on new built-up cells, and in each distance band (unchanged cells)."""
    f = cell_m // FINE_M
    ny, nx = newbuilt.shape
    fine = np.kron(newbuilt.astype("float32"), np.ones((f, f), "float32"))
    blurred = ndimage.gaussian_filter(fine, sigma_m / FINE_M, mode="constant").reshape(ny, f, nx, f).mean(axis=(1, 3))
    dist = ndimage.distance_transform_edt(~newbuilt) * cell_m
    onsite = float(blurred[newbuilt].mean())
    bands = []
    for lo, hi in zip(edges[:-1], edges[1:]):
        m = unchanged & (dist > lo) & (dist <= hi)
        bands.append(float(blurred[m].mean()) if m.any() else np.nan)
    return onsite, bands


def run() -> dict:
    meta, grid = _js("meta"), _js("grid")
    g = meta["grid"]
    ny, nx = g["ny"], g["nx"]
    years = list(meta["lulcYears"])
    lu = _arr(grid["lulcYears"], "u1", (len(years), ny, nx))
    ok = _arr(grid["anom"], "i2", (ny, nx)) != -32768
    b = lu == BUILT
    i = {y: years.index(y) for y in (2017, 2018, 2022, 2023)}
    newbuilt = ~b[i[2017]] & ~b[i[2018]] & b[i[2022]] & b[i[2023]]
    unchanged = ok & (lu == lu[0]).all(axis=0)
    sp = pd.read_csv(C.OUT_DIR / "spillover.csv")
    onsite_c = float(pd.read_csv(C.OUT_DIR / "price_list.csv").set_index("transition").loc["crops->built", "effect_c"])
    edges = C.SPILL_BANDS_M
    out = pd.DataFrame({"distance_m": [f"{lo}-{hi}" for lo, hi in zip(edges[:-1], edges[1:])]})
    out = out.merge(sp[["distance_m", "effect_c"]].rename(columns={"effect_c": "observed_c"}), on="distance_m", how="left")
    for s in SIGMAS_M:
        on, bands = blur_only(newbuilt, unchanged, edges, s, g["dx"])
        out[f"blur_only_c_sigma{s}"] = np.round(np.array(bands) / on * onsite_c, 3)
    hi = f"blur_only_c_sigma{max(SIGMAS_M)}"
    out["share_blur_max"] = np.round(np.clip(out[hi] / out["observed_c"], 0, None), 2)
    out.to_csv(C.OUT_DIR / "spillover_blur_check.csv", index=False)
    beyond = out[out["distance_m"].isin(["270-360", "360-450", "450-540"])]
    return {"new_built_cells": int(newbuilt.sum()), "onsite_ref_c": onsite_c,
            "blur_share_0_90m_max": float(out["share_blur_max"].iloc[0]),
            "blur_share_180_270m_max": float(out["share_blur_max"].iloc[2]),
            "blur_beyond_270m_max_c": float(beyond[hi].max())}
