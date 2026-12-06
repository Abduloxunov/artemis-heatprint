"""Static web app: copy app/ to outputs/app/ and write outputs/app/data/*.js.

Contract: docs/specs/web-data-contract.md. Data files are scripts that set window.HP.*, so the
app works from file:// without a server.
"""
from __future__ import annotations

import base64
import json
import math
import shutil

import geopandas as gpd
import matplotlib
import numpy as np
import pandas as pd
import rasterio
from matplotlib import colormaps
from matplotlib.colors import LinearSegmentedColormap, Normalize
from PIL import Image
from pyproj import Transformer
from rasterio.warp import Resampling, calculate_default_transform, reproject

from . import config as C
from . import experiments as E
from . import grid, landcover, lst

matplotlib.use("Agg")
APP_SRC = C.ROOT / "app"
APP_OUT = C.OUT_DIR / "app"
DATA = APP_OUT / "data"
DIVERGING = LinearSegmentedColormap.from_list("cool_gray_hot", ["#2166ac", "#92c5de", "#e7e7e7", "#f4a582", "#b2182b"])
CLASS_COLORS = {"built": "#c0392b", "trees": "#1e7b34", "irrigated": "#8bc34a", "dry": "#d9b26f", "water": "#2b7bba"}
CLASS_LABELS = {"built": "Built-up / paved", "trees": "Tree canopy", "irrigated": "Irrigated green (fields, lawns)",
                "dry": "Dry open land", "water": "Water"}
LULC_COLORS = {1: "#2b7bba", 2: "#1e7b34", 5: "#8bc34a", 7: "#c0392b", 8: "#d9b26f", 11: "#e8d8a0"}
PRESETS = [
    {"id": "housing", "label": "Housing block on former fields", "shares": {"built": 0.75, "irrigated": 0.15, "trees": 0.10}},
    {"id": "dense", "label": "Dense housing or paving, no greenery", "shares": {"built": 1.0}},
    {"id": "green_built", "label": "Housing with 30 % tree canopy", "shares": {"built": 0.6, "trees": 0.3, "irrigated": 0.1}},
    {"id": "park", "label": "Park with lawns and trees", "shares": {"trees": 0.5, "irrigated": 0.45, "water": 0.05}},
    {"id": "abandon", "label": "Field left without irrigation", "shares": {"dry": 1.0}},
]


def clean(o):
    """JSON-safe: NaN/inf -> null, numpy -> python."""
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, np.ndarray):
        return clean(o.tolist())
    if isinstance(o, (np.floating, float)):
        return None if not math.isfinite(float(o)) else round(float(o), 4)
    if isinstance(o, np.integer):
        return int(o)
    return o


def write_js(name: str, key: str, obj) -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    body = json.dumps(clean(obj), separators=(",", ":"), ensure_ascii=False)
    (DATA / f"{name}.js").write_text(f"window.HP = window.HP || {{}};\nwindow.HP.{key} = {body};\n", encoding="utf-8")


def b64(a: np.ndarray) -> str:
    return base64.b64encode(np.ascontiguousarray(a).astype(a.dtype.newbyteorder("<")).tobytes()).decode()


def png_layer(arr: np.ndarray, res: int, name: str, cmap, vmin: float, vmax: float, min_alpha_value=None) -> list:
    """Reproject a grid layer to Web Mercator, colour it, save PNG; return Leaflet bounds."""
    src_tr = grid.geobox(res).transform
    h, w = arr.shape
    x0, y0, x1, y1 = grid.bounds()
    dst_tr, dw, dh = calculate_default_transform(C.CRS, "EPSG:3857", w, h, left=x0, bottom=y0, right=x1, top=y1)
    dst = np.full((dh, dw), np.nan, "float32")
    reproject(arr.astype("float32"), dst, src_transform=src_tr, src_crs=C.CRS, dst_transform=dst_tr,
              dst_crs="EPSG:3857", resampling=Resampling.nearest, src_nodata=np.nan, dst_nodata=np.nan)
    if isinstance(cmap, dict):  # categorical: code -> hex colour
        rgba = np.zeros((*dst.shape, 4))
        for code, hexc in cmap.items():
            rgba[dst == code] = matplotlib.colors.to_rgba(hexc)
        alpha = (rgba[..., 3] > 0) * 0.85
    else:
        rgba = cmap(Normalize(vmin, vmax, clip=True)(np.nan_to_num(dst, nan=vmin)))
        alpha = np.isfinite(dst).astype(float) * 0.85
    if min_alpha_value is not None:
        alpha[np.nan_to_num(dst, nan=-1e9) < min_alpha_value] = 0
    rgba[..., 3] = alpha
    (DATA / "layers").mkdir(parents=True, exist_ok=True)
    Image.fromarray((rgba * 255).astype("uint8")).save(DATA / "layers" / f"{name}.png", optimize=True)
    tr = Transformer.from_crs("EPSG:3857", "EPSG:4326", always_xy=True)
    west, north = tr.transform(dst_tr.c, dst_tr.f)
    east, south = tr.transform(dst_tr.c + dw * dst_tr.a, dst_tr.f + dh * dst_tr.e)
    return [[south, west], [north, east]]


def gradient(cmap, n=7) -> list[str]:
    return [matplotlib.colors.to_hex(cmap(i / (n - 1))) for i in range(n)]


def layers(L: dict) -> tuple[list, dict]:
    city30 = grid.city_mask(C.RES_LANDSAT)
    city90 = grid.city_mask(C.RES_CELL)
    yi = [list(C.YEARS).index(y) for y in C.MAP_YEARS]
    lst_maps = {y: np.where(city30, L["lst_mean30"][i], np.nan) for y, i in zip(C.MAP_YEARS, yi)}
    vals = np.concatenate([v[np.isfinite(v)] for v in lst_maps.values()])
    lo, hi = (float(np.round(v)) for v in np.percentile(vals, [2, 98]))
    heat = colormaps["YlOrRd"]
    out, legends = [], {
        "lst": {"min": lo, "max": hi, "unit": "°C", "colors": gradient(heat)},
        "anomaly": {"min": -6, "max": 6, "unit": "°C vs city median", "colors": gradient(DIVERGING)},
        "persistence": {"min": 0, "max": 1, "unit": "share of clear scenes", "colors": gradient(colormaps["Reds"])},
        "ndvi": {"min": 0, "max": 0.7, "unit": "NDVI", "colors": gradient(colormaps["Greens"])},
        "priority": {"min": 0.5, "max": 1, "unit": "score", "colors": gradient(colormaps["Purples"])},
    }
    for y, v in lst_maps.items():
        out.append({"id": f"lst{y}", "label": f"Land surface temperature, summer {y}", "legend": "lst", "group": "Heat",
                    "file": f"layers/lst{y}.png", "bounds": png_layer(v, C.RES_LANDSAT, f"lst{y}", heat, lo, hi)})
    out.append({"id": "anomaly", "label": f"Heat anomaly {min(C.RECENT_YEARS)}–{max(C.RECENT_YEARS)} (vs city median)",
                "legend": "anomaly", "group": "Heat", "file": "layers/anomaly.png",
                "bounds": png_layer(np.where(city30, L["rec_anom30"], np.nan), C.RES_LANDSAT, "anomaly", DIVERGING, -6, 6)})
    out.append({"id": "persistence", "label": "Hotspot persistence (share of clear days hot)", "legend": "persistence",
                "group": "Heat", "file": "layers/persistence.png",
                "bounds": png_layer(np.where(city30, L["persistence30"], np.nan), C.RES_LANDSAT, "persistence",
                                    colormaps["Reds"], 0, 1, min_alpha_value=0.15)})
    ho = C.DERIVED_DIR / "held_out.npz"
    if ho.exists():
        v = np.where(city30, np.load(ho)["anom"], np.nan)  # same scale as the recent anomaly map
        out.append({"id": "heldout", "label": f"Unseen day {C.HELD_OUT_DATE}: heat anomaly", "legend": "anomaly", "group": "Proof",
                    "file": "layers/heldout.png", "bounds": png_layer(v, C.RES_LANDSAT, "heldout", DIVERGING, -6, 6)})
    with rasterio.open(C.OUT_DIR / "ndvi_recent.tif") as src:
        nd = src.read(1)
    out.append({"id": "ndvi", "label": "Vegetation (summer NDVI)", "legend": "ndvi", "group": "Factors",
                "file": "layers/ndvi.png", "bounds": png_layer(np.where(city30, nd, np.nan), C.RES_LANDSAT, "ndvi",
                                                               colormaps["Greens"], 0, 0.7)})
    for i, y in enumerate(C.YEARS):  # time machine: yearly mean anomaly, 90 m
        a = L["anom_years"][i]
        if np.isfinite(a[city90]).mean() < 0.5:
            continue
        out.append({"id": f"anom{y}", "label": f"Heat anomaly, summer {y}", "legend": "anomaly", "group": "Time",
                    "year": y, "file": f"layers/anom{y}.png",
                    "bounds": png_layer(np.where(city90, a, np.nan), C.RES_CELL, f"anom{y}", DIVERGING, -6, 6)})
    maj = landcover.load()["majority"]
    for i, y in enumerate(C.LULC_YEARS):
        out.append({"id": f"lulc{y}", "label": f"Land cover {y} (IO LULC, majority per 90 m cell)", "legend": "lulc",
                    "group": "Time", "year": y, "file": f"layers/lulc{y}.png",
                    "bounds": png_layer(np.where(city90, maj[i], np.nan).astype("float32"), C.RES_CELL, f"lulc{y}",
                                        LULC_COLORS, 0, 1)})
    legends["lulc"] = {"categories": [{"code": k, "color": v, "label": l} for (k, v), l in zip(
        LULC_COLORS.items(), ["Water", "Trees", "Crops (irrigated)", "Built-up", "Bare", "Rangeland (dry)"])]}
    pr = np.load(C.DERIVED_DIR / "priority.npz")["score"]
    out.append({"id": "priority", "label": "Cooling priority score", "legend": "priority", "group": "Action",
                "file": "layers/priority.png", "bounds": png_layer(np.where(city90, pr, np.nan), C.RES_CELL, "priority",
                                                                   colormaps["Purples"], 0.5, 1, min_alpha_value=0.5)})
    return out, legends


def gj(gdf: gpd.GeoDataFrame, simplify_m: float = 0) -> dict:
    g = gdf.to_crs(C.CRS)
    if simplify_m:
        g["geometry"] = g.geometry.simplify(simplify_m, preserve_topology=True)
    g = g.to_crs(4326)
    return json.loads(g.to_json(drop_id=True))


def vectors() -> dict:
    d = grid.districts()[["district", "code", "geometry"]]
    stats = pd.read_csv(C.OUT_DIR / "district_stats.csv")
    debt = pd.read_csv(C.OUT_DIR / "district_heat_debt.csv")
    d = d.merge(stats, on="district", how="left").merge(debt, on="district", how="left")
    hs = gpd.read_file(C.OUT_DIR / "hotspots.gpkg")[["hotspot_id", "area_ha", "anomaly_c", "persistence", "district", "geometry"]]
    pa = gpd.read_file(C.OUT_DIR / "priority_areas.gpkg")
    pa = pa[["rank", "area_ha", "residents", "anomaly_c", "ndvi", "plantable_pct", "in_hotspot_pct", "district", "geometry"]]
    out = {"districts": gj(d, 20), "hotspots": gj(hs, 10), "priority": gj(pa, 20)}
    vs = C.OUT_DIR / "validation_sites.csv"
    if vs.exists():
        s = pd.read_csv(vs)
        s["story"] = None
        out["sites"] = json.loads(gpd.GeoDataFrame(s, geometry=gpd.points_from_xy(s["lon"], s["lat"]), crs=4326).to_json(drop_id=True))
    bz = C.ROOT / "docs" / "benchmark_zones.geojson"
    if bz.exists():
        b = gpd.read_file(bz)
        bc = C.OUT_DIR / "benchmark_zones.csv"
        if bc.exists():
            r = pd.read_csv(bc)
            for col in ("anomaly_c", "pixels", "as_expected"):
                if col in r:
                    b[col] = r[col].values
        out["benchmarks"] = gj(b)
    return out


def grids(L: dict) -> dict:
    LC = landcover.load()
    names = list(LC["names"])
    S23 = LC["shares"][-1]
    frac = np.stack([sum(S23[names.index(k)] for k in names if E.TO_RC[k] == r) for r in E.RC])
    tot = frac.sum(axis=0)
    frac = np.where(tot > 0, frac / np.where(tot > 0, tot, 1), 0)
    anom = grid.block_mean(L["rec_anom30"], C.RES_CELL // C.RES_LANDSAT, min_valid=5)
    pop = np.load(C.DATA_DIR / "raw" / "worldpop_90m.npz")["pop"]
    ndvi = np.load(C.DERIVED_DIR / "indices.npz")["ndvi_recent90"]

    def i16(a, scale, nod=-32768):
        return np.where(np.isfinite(a), np.clip(np.round(a * scale), -32767, 32767), nod).astype("int16")

    def i8(a, scale, nod=-128):
        return np.where(np.isfinite(a), np.clip(np.round(a * scale), -127, 127), nod).astype("int8")

    return {
        "frac": b64(np.round(frac * 200).astype("uint8")),
        "pop": b64(np.clip(np.round(pop), 0, 65535).astype("uint16")),
        "anom": b64(i16(anom, 100)),
        "ndvi": b64(i8(ndvi, 100)),
        "anomYears": b64(i8(L["anom_years"], 10)),
        "lulcYears": b64(LC["majority"].astype("uint8")),
        "district": b64(grid.district_raster(C.RES_CELL).astype("uint8")),
    }


def model() -> dict:
    z = np.load(C.DERIVED_DIR / "model.npz")
    classes = [str(c) for c in z["classes"]]
    price = pd.read_csv(C.OUT_DIR / "receipt_prices.csv").set_index("receipt_class")
    val = pd.read_csv(C.OUT_DIR / "validation.csv")
    return {
        "classes": classes, "reference": "irrigated",
        "price": dict(zip(classes, z["price"].tolist())),
        "priceDraws": np.round(z["price_draws"], 3).tolist(),
        "priceSource": price["source"].to_dict(),
        "spill": {"edges_m": list(C.SPILL_BANDS_M), "c": z["spill_c"].tolist(), "ref_c": float(z["spill_ref_c"])},
        "eta": float(z["eta"]),
        "classNdvi": dict(zip(classes, z["class_ndvi"].tolist())),
        "priceList": pd.read_csv(C.OUT_DIR / "price_list.csv").to_dict("records"),
        "spillover": pd.read_csv(C.OUT_DIR / "spillover.csv").to_dict("records"),
        "eventStudy": pd.read_csv(C.OUT_DIR / "event_study.csv").to_dict("records"),
        "presets": PRESETS,
        "validation": val.where(val.notna(), None).to_dict("records"),
        "factors": pd.read_csv(C.OUT_DIR / "factors.csv").to_dict("records"),
        "factorModels": pd.read_csv(C.OUT_DIR / "factor_models.csv").to_dict("records"),
        "stability": pd.read_csv(C.OUT_DIR / "hotspot_stability.csv").to_dict("records"),
        "receiptPrices": pd.read_csv(C.OUT_DIR / "receipt_prices.csv").to_dict("records"),
    }


def run() -> dict:
    L = lst.load()
    if APP_OUT.exists():
        shutil.rmtree(APP_OUT)
    if APP_SRC.exists():
        shutil.copytree(APP_SRC, APP_OUT, ignore=shutil.ignore_patterns("sample", "data", "check_engine.js"))
    DATA.mkdir(parents=True, exist_ok=True)
    lay, legends = layers(L)
    h, w = grid.shape(C.RES_CELL)
    x0, _, _, y1 = grid.bounds()
    scenes = pd.read_csv(C.OUT_DIR / "scenes.csv")
    by_heat = scenes.sort_values("city_median", ascending=False).reset_index(drop=True)
    hd = by_heat.index[by_heat["date"].astype(str) == C.HELD_OUT_DATE]
    write_js("meta", "meta", {
        "title": "HeatPrint — Tashkent", "bbox4326": grid.lonlat_bbox(),
        "grid": {"crs": C.CRS, "proj4": "+proj=utm +zone=42 +datum=WGS84 +units=m +no_defs",
                 "x0": x0, "y1": y1, "dx": C.RES_CELL, "nx": w, "ny": h},
        "years": list(C.YEARS), "lulcYears": list(C.LULC_YEARS), "classes": list(E.RC),
        "classColors": CLASS_COLORS, "classLabels": CLASS_LABELS, "lulcColors": LULC_COLORS,
        "scenes": {"used": int(scenes["used"].sum()), "total": len(scenes), "heldOut": C.HELD_OUT_DATE,
                   "heldOutMedianC": float(by_heat.loc[hd[0], "city_median"]) if len(hd) else None,
                   "heldOutRank": int(hd[0]) + 1 if len(hd) else None, "medianC": float(scenes["city_median"].median())},
        "legends": legends,
        "summary": pd.read_csv(C.OUT_DIR / "summary_metrics.csv").to_dict("records"),
    })
    write_js("layers", "layers", lay)
    write_js("vectors", "vectors", vectors())
    write_js("grid", "grid", grids(L))
    write_js("model", "model", model())
    size = sum(f.stat().st_size for f in DATA.rglob("*") if f.is_file()) / 1e6
    print(f"Web: {len(lay)} raster layers, data {size:.1f} MB in {DATA}")
    return {"web_layers": len(lay), "web_data_mb": round(size, 1)}
