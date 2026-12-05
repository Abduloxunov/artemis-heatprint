"""District statistics: LST mean/median/p90, hotspot area and share, residents, greenery, trend."""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config as C
from . import grid, hotspots, indices, landcover, lst

RAW = C.DATA_DIR / "raw"
PX_HA = C.RES_LANDSAT**2 / 1e4  # 0.09 ha
CELL_HA = C.RES_CELL**2 / 1e4  # 0.81 ha


def population() -> np.ndarray:
    return np.load(RAW / "worldpop_90m.npz")["pop"]


def run() -> pd.DataFrame:
    L, H, I, LC = lst.load(), hotspots.load(), indices.load(), landcover.load()
    pop = population()
    d = grid.districts()
    code30, code90 = grid.district_raster(C.RES_LANDSAT), grid.district_raster(C.RES_CELL)
    yi = [list(C.YEARS).index(y) for y in C.MAP_YEARS]
    with np.errstate(invalid="ignore"):
        lst_recent = np.nanmean(L["lst_mean30"][yi], axis=0)
    hot30 = H["hot30"]
    hotfrac90 = grid.block_frac(hot30, C.RES_CELL // C.RES_LANDSAT)
    names = list(LC["names"])
    S23 = LC["shares"][-1]
    T = LC["trans"]
    built = names.index("built")
    built_added = T[:, built].sum(axis=0) - T[built, built]  # share of cell converted to built

    def row(name, m30, m90, area_ha):
        v = lst_recent[m30]
        v = v[np.isfinite(v)]
        a = L["rec_anom30"][m30]
        return {
            "district": name,
            "area_ha": round(area_ha),
            "lst_mean_c": round(float(v.mean()), 2),
            "lst_median_c": round(float(np.median(v)), 2),
            "lst_p90_c": round(float(np.percentile(v, 90)), 2),
            "anomaly_mean_c": round(float(np.nanmean(a)), 2),
            "hotspot_ha": round(float(hot30[m30].sum() * PX_HA), 1),
            "hotspot_share_pct": round(float(100 * hot30[m30].sum() / m30.sum()), 1),
            "residents_2025": int(round(pop[m90].sum(), -2)),
            "residents_in_hotspots": int(round((pop * hotfrac90)[m90].sum(), -2)),
            "ndvi_mean": round(float(np.nanmean(I["ndvi_recent90"][m90])), 3),
            "tree_share_2023_pct": round(float(100 * S23[names.index("trees")][m90].mean()), 1),
            "built_share_2023_pct": round(float(100 * S23[built][m90].mean()), 1),
            "built_added_2017_2023_ha": round(float(built_added[m90].sum() * CELL_HA), 1),
        }

    rows = [row(r.district, code30 == r.code, code90 == r.code, r.geometry.area / 1e4) for r in d.itertuples()]
    rows.append(row("Tashkent (all districts)", code30 > 0, code90 > 0, d.area.sum() / 1e4))
    out = pd.DataFrame(rows)
    out.to_csv(C.OUT_DIR / "district_stats.csv", index=False)

    # trend: district mean anomaly per summer (90 m), and mean LST (30 m)
    trend = []
    for i, y in enumerate(C.YEARS):
        a90, l30 = L["anom_years"][i], L["lst_mean30"][i]
        if not np.isfinite(a90[code90 > 0]).any():
            continue
        for r in d.itertuples():
            with np.errstate(invalid="ignore"):
                trend.append({"district": r.district, "year": y,
                              "anomaly_mean_c": round(float(np.nanmean(a90[code90 == r.code])), 2),
                              "lst_mean_c": round(float(np.nanmean(l30[code30 == r.code])), 2)})
    pd.DataFrame(trend).to_csv(C.OUT_DIR / "district_trend.csv", index=False)
    top = out.iloc[:-1].sort_values("anomaly_mean_c", ascending=False).iloc[0]
    print(f"Districts: hottest relative to the city is {top.district} ({top.anomaly_mean_c:+.2f} C)")
    return out
