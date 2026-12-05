"""Priority areas for cooling: hot, populated and short of greenery, all three at once.

Each component is a percentile rank within the city (0-1) on the 90 m cells:
heat = recent mean LST anomaly, people = residents (cells with < 5 residents get 0),
green deficit = 1 - NDVI rank. Score = geometric mean of the three. Priority cells are the top
10 % of scores among inhabited cells that are also in the hottest quarter of the city.
Patches of >= 3 cells are ranked by person-degrees (residents x anomaly).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import ndimage, stats

from . import config as C
from . import grid, hotspots, indices, landcover, lst
from .districts import CELL_HA, population
from .files import write_tif

TOP_SHARE = 0.10
MIN_HEAT_RANK = 0.75
MIN_RESIDENTS = 5
MIN_CELLS = 3


def prank(v: np.ndarray, ok: np.ndarray) -> np.ndarray:
    r = np.full(v.shape, np.nan, "float32")
    r[ok] = stats.rankdata(v[ok]) / ok.sum()
    return r


def run() -> dict:
    L, I, LC, H = lst.load(), indices.load(), landcover.load(), hotspots.load()
    anom = grid.block_mean(L["rec_anom30"], C.RES_CELL // C.RES_LANDSAT, min_valid=5)
    ndvi, pop = I["ndvi_recent90"], population()
    ok = grid.city_mask(C.RES_CELL) & np.isfinite(anom) & np.isfinite(ndvi)
    heat = prank(anom, ok)
    people = np.where(pop >= MIN_RESIDENTS, prank(pop, ok), 0).astype("float32")
    green_def = 1 - prank(ndvi, ok)
    score = np.cbrt(heat * people * green_def)
    score[~ok] = np.nan
    inhabited = ok & (pop >= MIN_RESIDENTS)
    cut = np.nanpercentile(score[inhabited], 100 * (1 - TOP_SHARE))
    cells = inhabited & (score >= cut) & (heat >= MIN_HEAT_RANK)
    write_tif(C.OUT_DIR / "priority_score.tif", score, C.RES_CELL,
              desc="Cooling priority score 0-1: geometric mean of heat, residents and green-deficit ranks")

    gdf, lab = hotspots.polygons(cells, C.RES_CELL)
    idx = gdf["patch"].to_numpy()
    n = ndimage.sum(cells, lab, idx)
    keep = n >= MIN_CELLS
    gdf, idx = gdf[keep].copy(), idx[keep]
    names = list(LC["names"])
    S23 = LC["shares"][-1]
    plantable = S23[names.index("bare")] + S23[names.index("grass")] + S23[names.index("crops")]
    hotfrac = grid.block_frac(H["hot30"], C.RES_CELL // C.RES_LANDSAT)
    code90 = grid.district_raster(C.RES_CELL)
    dnames = grid.districts().set_index("code")["district"]
    gdf["area_ha"] = np.round(ndimage.sum(cells, lab, idx) * CELL_HA, 1)
    gdf["residents"] = np.round(ndimage.sum(pop, lab, idx), -1).astype(int)
    gdf["anomaly_c"] = np.round(ndimage.mean(np.nan_to_num(anom), lab, idx), 2)
    gdf["ndvi"] = np.round(ndimage.mean(np.nan_to_num(ndvi), lab, idx), 3)
    gdf["score"] = np.round(ndimage.mean(np.nan_to_num(score), lab, idx), 3)
    gdf["person_degrees"] = np.round(ndimage.sum(pop * np.nan_to_num(anom), lab, idx)).astype(int)
    gdf["plantable_pct"] = np.round(100 * ndimage.mean(plantable, lab, idx), 1)
    gdf["in_hotspot_pct"] = np.round(100 * ndimage.mean(hotfrac, lab, idx), 1)
    gdf["district"] = [dnames.get(int(np.bincount(code90[lab == k]).argmax()), "outside") for k in idx]
    gdf = gdf.sort_values("person_degrees", ascending=False).reset_index(drop=True)
    gdf["rank"] = np.arange(1, len(gdf) + 1)
    gdf = gdf.drop(columns="patch")
    out = C.OUT_DIR / "priority_areas.gpkg"
    out.unlink(missing_ok=True)
    gdf.to_file(out, layer="priority_areas", driver="GPKG")
    pd.DataFrame(gdf.drop(columns="geometry")).to_csv(C.OUT_DIR / "priority_areas.csv", index=False)
    np.savez_compressed(C.DERIVED_DIR / "priority.npz", score=score, cells=cells)
    summary = {"priority_areas": len(gdf), "priority_ha": round(float(gdf["area_ha"].sum())),
               "priority_residents": int(gdf["residents"].sum())}
    print("Priority:", summary)
    return summary
