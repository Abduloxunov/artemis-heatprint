"""Hotspots: per-scene rule, persistence across dates, Getis-Ord Gi* clusters, stability across years.

Rule (SYSTEM_DESIGN.md section 4): in each clear scene a pixel is hot when LST >= city mean + 1 SD of that
scene. A pixel is a persistent hotspot when it is hot in >= 50 % of its clear scenes 2022-2026 and
has >= 10 such scenes. Patches smaller than 3 Landsat pixels are dropped.
"""
from __future__ import annotations

import geopandas as gpd
import numpy as np
import pandas as pd
from rasterio import features
from scipy import ndimage, stats
from shapely.geometry import shape

from . import config as C
from . import grid, lst
from .files import write_tif

EIGHT = np.ones((3, 3), bool)


def persistent_mask(persistence: np.ndarray, n_obs: np.ndarray, city: np.ndarray) -> np.ndarray:
    m = (persistence >= C.PERSIST_SHARE) & (n_obs >= C.PERSIST_MIN_OBS) & city
    lab, n = ndimage.label(m, structure=EIGHT)
    if n == 0:
        return m
    size = ndimage.sum(m, lab, index=np.arange(1, n + 1))
    return np.isin(lab, np.flatnonzero(size >= C.MIN_HOTSPOT_PIXELS) + 1)


def gi_star(x: np.ndarray, valid: np.ndarray) -> np.ndarray:
    """Getis-Ord Gi* z-score, binary queen weights including the cell itself (3 x 3 window)."""
    k = np.ones((3, 3))
    xv = np.where(valid, x, 0.0).astype("float64")
    n = int(valid.sum())
    xbar = xv[valid].mean()
    s = np.sqrt((xv[valid] ** 2).mean() - xbar**2)
    W = ndimage.convolve(valid.astype("float64"), k, mode="constant")
    SX = ndimage.convolve(xv, k, mode="constant")
    with np.errstate(invalid="ignore", divide="ignore"):
        z = (SX - xbar * W) / (s * np.sqrt((n * W - W**2) / (n - 1)))
    z[~valid] = np.nan
    return z.astype("float32")


def fdr(p: np.ndarray, q: float) -> np.ndarray:
    """Benjamini-Hochberg: True where p is significant at false discovery rate q."""
    ok = np.isfinite(p)
    ps = np.sort(p[ok])
    m = len(ps)
    below = np.flatnonzero(ps <= q * np.arange(1, m + 1) / m)
    if len(below) == 0:
        return np.zeros(p.shape, bool)
    return ok & (p <= ps[below.max()])


def yearly_hot(anom_years: np.ndarray, city: np.ndarray) -> np.ndarray:
    """Yearly hotspot cells (90 m): yearly mean anomaly >= city mean + 1 SD of that year."""
    out = np.zeros(anom_years.shape, bool)
    for i, a in enumerate(anom_years):
        v = city & np.isfinite(a)
        if v.sum() < 100:
            continue
        out[i] = v & (a >= a[v].mean() + C.HOT_Z * a[v].std())
    return out


def jaccard(a: np.ndarray, b: np.ndarray) -> float:
    u = (a | b).sum()
    return float((a & b).sum() / u) if u else np.nan


def polygons(mask: np.ndarray, res: int) -> tuple[gpd.GeoDataFrame, np.ndarray]:
    """Connected patches (8-neighbour) -> polygons; also returns the label raster."""
    lab, n = ndimage.label(mask, structure=EIGHT)
    tr = grid.geobox(res).transform
    shp = [(shape(g), int(v)) for g, v in features.shapes(lab.astype("int32"), mask=lab > 0, transform=tr, connectivity=8)]
    gdf = gpd.GeoDataFrame({"patch": [v for _, v in shp]}, geometry=[g for g, _ in shp], crs=C.CRS)
    return gdf.dissolve(by="patch").reset_index(), lab


def run() -> dict:
    L = lst.load()
    city30, city90 = grid.city_mask(C.RES_LANDSAT), grid.city_mask(C.RES_CELL)
    hot30 = persistent_mask(L["persistence30"], L["rec_n30"], city30)

    # Gi* on the recent mean anomaly, 90 m
    anom90 = grid.block_mean(L["rec_anom30"], C.RES_CELL // C.RES_LANDSAT, min_valid=5)
    v90 = city90 & np.isfinite(anom90)
    z = gi_star(anom90, v90)
    p = 2 * stats.norm.sf(np.abs(np.nan_to_num(z)))
    p[~v90] = np.nan
    sig = fdr(p, C.GI_FDR)
    cluster = np.where(sig & (z > 0), 1, np.where(sig & (z < 0), -1, 0)).astype("int8")

    # polygons with attributes
    gdf, lab = polygons(hot30, C.RES_LANDSAT)
    idx = gdf["patch"].to_numpy()
    code30 = grid.district_raster(C.RES_LANDSAT)
    names = grid.districts().set_index("code")["district"]
    hot_gi30 = np.kron(cluster == 1, np.ones((3, 3), bool))
    gdf["area_ha"] = (gdf.area / 1e4).round(2)
    gdf["anomaly_c"] = np.round(ndimage.mean(np.nan_to_num(L["rec_anom30"]), lab, idx), 2)
    gdf["persistence"] = np.round(ndimage.mean(np.nan_to_num(L["persistence30"]), lab, idx), 2)
    gdf["min_obs"] = ndimage.minimum(L["rec_n30"], lab, idx).astype(int)
    gdf["gi_hot_share"] = np.round(ndimage.mean(hot_gi30, lab, idx), 2)
    gdf["district"] = [names.get(int(np.bincount(code30[lab == k]).argmax()), "outside") for k in idx]
    gdf["rule"] = (f"LST >= scene mean + {C.HOT_Z:g} SD in >= {C.PERSIST_SHARE:.0%} of >= {C.PERSIST_MIN_OBS} "
                   f"clear scenes {min(C.RECENT_YEARS)}-{max(C.RECENT_YEARS)}")
    gdf = gdf.sort_values("area_ha", ascending=False).reset_index(drop=True)
    gdf["hotspot_id"] = np.arange(1, len(gdf) + 1)
    out = C.OUT_DIR / "hotspots.gpkg"
    out.unlink(missing_ok=True)
    gdf.drop(columns="patch").to_file(out, layer="persistent_hotspots", driver="GPKG")
    write_tif(C.OUT_DIR / "gi_star_z.tif", z, C.RES_CELL, desc="Getis-Ord Gi* z of recent mean LST anomaly (90 m)")
    write_tif(C.OUT_DIR / "gi_star_cluster.tif", cluster, C.RES_CELL, dtype="int8",
              desc=f"Gi* cluster at FDR {C.GI_FDR}: 1 hot, -1 cool, 0 not significant")

    # stability across years (90 m)
    yhot = yearly_hot(L["anom_years"], city90)
    have = np.array([np.isfinite(a[city90]).mean() > 0.5 for a in L["anom_years"]])
    pers90 = grid.block_frac(hot30, C.RES_CELL // C.RES_LANDSAT) >= 0.5
    rows = []
    for i, y in enumerate(C.YEARS):
        if not have[i]:
            continue
        prev = i - 1 if i > 0 and have[i - 1] else None
        rows.append({
            "year": y,
            "scenes": int((L["years"] == y).sum()),
            "hotspot_ha": round(yhot[i].sum() * C.RES_CELL**2 / 1e4),
            "jaccard_vs_recent_persistent": round(jaccard(yhot[i], pers90), 3),
            "jaccard_vs_previous_year": round(jaccard(yhot[i], yhot[prev]), 3) if prev is not None else np.nan,
            "share_of_persistent_hot_this_year": round(float((yhot[i] & pers90).sum() / max(pers90.sum(), 1)), 3),
        })
    stab = pd.DataFrame(rows)
    stab.to_csv(C.OUT_DIR / "hotspot_stability.csv", index=False)
    years_hot = yhot[have].sum(axis=0).astype("float32")
    years_hot[~city90] = np.nan
    write_tif(C.OUT_DIR / "hotspot_years.tif", years_hot, C.RES_CELL,
              desc=f"Number of summers (of {int(have.sum())}) in which the 90 m cell was a hotspot")
    np.savez_compressed(C.DERIVED_DIR / "hotspots.npz", hot30=hot30, cluster90=cluster, gi90=z, years_hot90=years_hot)

    summary = {
        "hotspot_patches": len(gdf),
        "hotspot_ha": round(float(gdf["area_ha"].sum())),
        "hotspot_share_city_pct": round(100 * hot30.sum() / city30.sum(), 1),
        "gi_hot_cells_pct": round(100 * (cluster == 1).sum() / v90.sum(), 1),
        "jaccard_years_median": round(float(stab["jaccard_vs_previous_year"].median()), 2),
    }
    print("Hotspots:", summary)
    return summary


def load() -> dict:
    z = np.load(C.DERIVED_DIR / "hotspots.npz")
    return {k: z[k] for k in z.files}
