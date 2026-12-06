"""PlanetScope 3 m check of the back-test sites (research and validation only).

Planet Education and Research licence: imagery stays in data/planet/ (never committed, never in the app,
slides or video); only the derived numbers in outputs/planet_check*.csv are published, citing Planet.
PlanetScope has no thermal band, so Landsat stays the only temperature source.

What it checks, on one 2018 and one 2023 clear summer PlanetScope scene (surface reflectance, harmonised
to Sentinel-2) clipped to the back-test sites they both cover:
  1. Conversions: does 3 m NDVI fall from 2018 to 2023 on sites the back-test calls crops -> built, and
     rise or stay on the others? (confirms the IO LULC labels the price list is tested on)
  2. Street trees: inside 2023 IO LULC "built" pixels, the share of 3 m pixels with tree-like NDVI,
     i.e. the canopy that IO LULC folds into built.

  python -m src.planet_check search     # pick the scene pair (no quota used)
  python -m src.planet_check order      # one clipped order per scene (uses quota)
  python -m src.planet_check download   # wait for the orders, download to data/planet/
  python -m src.planet_check analyse    # derived numbers -> outputs/planet_check*.csv
Needs PL_API_KEY in the environment or in ../.env.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from shapely.geometry import MultiPoint, Point, mapping, shape
from urllib3.util.retry import Retry

from src import config as C

PDIR = C.ROOT / "data" / "planet"
DATA_API = "https://api.planet.com/data/v1"
ORDERS_API = "https://api.planet.com/compute/ops/orders/v2"
YEARS = (2018, 2023)          # back-test conversions happen 2017-2023; 2018 is the first good PS2 summer
NDVI_TREE = 0.45              # 3 m summer NDVI above this inside a built pixel: tree canopy (or lawn)
NDVI_DROP = 0.10              # site NDVI falling by more than this 2018 -> 2023: vegetation removed


def api_key() -> str:
    k = os.environ.get("PL_API_KEY")
    if not k:
        env = C.ROOT.parent / ".env"
        if env.exists():
            k = next((l.split("=", 1)[1].strip() for l in env.read_text().splitlines() if l.startswith("PL_API_KEY=")), None)
    if not k:
        sys.exit("PL_API_KEY not set")
    return k


def session() -> requests.Session:
    s = requests.Session()
    s.auth = (api_key(), "")
    s.mount("https://", HTTPAdapter(max_retries=Retry(total=6, backoff_factor=2, status_forcelist=[429, 500, 502, 503, 504],
                                                      allowed_methods=None)))
    return s


def sites() -> pd.DataFrame:
    return pd.read_csv(C.OUT_DIR / "validation_sites.csv")


def search() -> dict:
    """Clear (>= 98 %) summer scenes with surface reflectance; keep the 2018/2023 pair covering most sites."""
    s, S = session(), sites()
    pts = [Point(x, y) for x, y in zip(S.lon, S.lat)]
    hull = MultiPoint(pts).envelope.buffer(0.01)
    cands = {}
    for yr in YEARS:
        flt = {"type": "AndFilter", "config": [
            {"type": "GeometryFilter", "field_name": "geometry", "config": mapping(hull)},
            {"type": "DateRangeFilter", "field_name": "acquired",
             "config": {"gte": f"{yr}-06-15T00:00:00Z", "lte": f"{yr}-08-31T23:59:59Z"}},
            {"type": "RangeFilter", "field_name": "clear_percent", "config": {"gte": 98}},
            {"type": "AssetFilter", "config": ["ortho_analytic_4b_sr"]}]}
        r = s.post(f"{DATA_API}/quick-search?_page_size=250", json={"item_types": ["PSScene"], "filter": flt}, timeout=120)
        r.raise_for_status()
        feats = [(sum(shape(f["geometry"]).contains(p) for p in pts), f) for f in r.json()["features"]]
        cands[yr] = [f for _, f in sorted(feats, key=lambda t: -t[0])[:8]]
    best = None
    for a in cands[YEARS[0]]:
        for b in cands[YEARS[1]]:
            inter = shape(a["geometry"]).intersection(shape(b["geometry"]))
            n = sum(inter.contains(p) for p in pts)
            if best is None or n > best[0]:
                best = (n, a, b, inter)
    n, a, b, inter = best
    inside = [p for p in pts if inter.contains(p)]
    aoi = MultiPoint(inside).convex_hull.buffer(0.005).intersection(inter)
    pair = {"sites": n, "aoi": mapping(aoi), "aoi_km2": round(aoi.area * 111.32 * 83.6, 1),
            "scenes": {str(YEARS[0]): a["id"], str(YEARS[1]): b["id"]},
            "acquired": {str(YEARS[0]): a["properties"]["acquired"], str(YEARS[1]): b["properties"]["acquired"]},
            "instrument": {str(YEARS[0]): a["properties"].get("instrument"), str(YEARS[1]): b["properties"].get("instrument")}}
    PDIR.mkdir(parents=True, exist_ok=True)
    (PDIR / "pair.json").write_text(json.dumps(pair, indent=1))
    print(f"pair {pair['scenes']} covers {n} sites, AOI {pair['aoi_km2']} km2")
    return pair


def quota(s: requests.Session) -> float:
    r = s.get("https://api.planet.com/auth/v1/experimental/public/my/subscriptions", timeout=60)
    return float(r.json()[0]["quota_used"])


def order(test: bool = False) -> None:
    s, pair = session(), json.loads((PDIR / "pair.json").read_text())
    aoi = shape(pair["aoi"])
    if test:  # ~1 km2 clip to see how quota is counted before the real order
        aoi = aoi.centroid.buffer(0.0055).envelope
    ids = {}
    for yr, item in pair["scenes"].items():
        body = {"name": f"heatprint-{'test-' if test else ''}{yr}",
                "products": [{"item_ids": [item], "item_type": "PSScene", "product_bundle": "analytic_sr_udm2"}],
                "tools": [{"clip": {"aoi": mapping(aoi)}}, {"harmonize": {"target_sensor": "Sentinel-2"}}]}
        r = s.post(ORDERS_API, json=body, timeout=120)
        if r.status_code >= 300:
            sys.exit(f"order failed {r.status_code}: {r.text[:400]}")
        ids[yr] = r.json()["id"]
        print(yr, "order", ids[yr])
        if test:
            break
    (PDIR / ("orders_test.json" if test else "orders.json")).write_text(json.dumps(ids))


def download(test: bool = False) -> None:
    s = session()
    ids = json.loads((PDIR / ("orders_test.json" if test else "orders.json")).read_text())
    for yr, oid in ids.items():
        while True:
            o = s.get(f"{ORDERS_API}/{oid}", timeout=60).json()
            if o["state"] in ("success", "partial", "failed", "cancelled"):
                break
            print(yr, o["state"], "...", flush=True)
            time.sleep(30)
        if o["state"] not in ("success", "partial"):
            sys.exit(f"{yr} order {o['state']}")
        out = PDIR / ("test" if test else yr)
        out.mkdir(parents=True, exist_ok=True)
        for res in o["_links"]["results"]:
            name = Path(res["name"]).name
            if name.endswith((".tif", ".json")) and not (out / name).exists():
                for attempt in range(8):  # flaky links: stream to a part file, retry from scratch
                    try:
                        part = out / (name + ".part")
                        with s.get(res["location"], stream=True, timeout=(30, 120)) as r:
                            r.raise_for_status()
                            with open(part, "wb") as f:
                                for chunk in r.iter_content(1 << 20):
                                    f.write(chunk)
                        part.replace(out / name)
                        break
                    except requests.RequestException as e:
                        print(yr, name, "retry", attempt + 1, type(e).__name__, flush=True)
                        time.sleep(10)
                else:
                    sys.exit(f"could not download {name}")
        print(yr, "downloaded to", out)
    print("quota used (km2):", quota(s))


def _sr(yr: str):
    import rioxarray  # noqa: F401
    import xarray as xr
    d = PDIR / yr
    sr = next(d.glob("*_SR_harmonized_clip.tif"), None) or next(d.glob("*SR*clip*.tif"))
    udm = next(d.glob("*udm2*clip*.tif"))
    a = xr.open_dataarray(sr, engine="rasterio").astype("float32")
    clear = xr.open_dataarray(udm, engine="rasterio").sel(band=1) == 1
    ndvi = ((a.sel(band=4) - a.sel(band=3)) / (a.sel(band=4) + a.sel(band=3))).where(clear & (a.sel(band=4) > 0))
    return ndvi


def analyse() -> None:
    import geopandas as gpd
    S = sites()
    pair = json.loads((PDIR / "pair.json").read_text())
    y0, y1 = (str(y) for y in YEARS)
    n0, n1 = _sr(y0), _sr(y1)
    n1 = n1.rio.reproject_match(n0)
    crs = n0.rio.crs
    g = gpd.GeoDataFrame(S, geometry=gpd.points_from_xy(S.lon, S.lat), crs=4326).to_crs(crs)
    aoi = gpd.GeoSeries([shape(pair["aoi"])], crs=4326).to_crs(crs).iloc[0]
    g = g[g.within(aoi)].copy()
    # site footprint: a circle with the site's area (cells are 90 m; centroid + area is what the CSV keeps)
    g["r"] = np.sqrt(g.area_ha * 1e4 / np.pi)
    xs, ys = n0.x.values, n0.y.values
    X, Y = np.meshgrid(xs, ys)
    a0, a1 = n0.values, n1.values
    rows = []
    for _, s in g.iterrows():
        m = (X - s.geometry.x) ** 2 + (Y - s.geometry.y) ** 2 <= s.r ** 2
        v0, v1 = a0[m], a1[m]
        ok = np.isfinite(v0) & np.isfinite(v1)
        if ok.sum() < 20:
            continue
        rows.append({"site_id": s.site_id, "transition": s.transition, "area_ha": s.area_ha,
                     "ndvi_2018": round(float(np.median(v0[ok])), 3), "ndvi_2023": round(float(np.median(v1[ok])), 3),
                     "px": int(ok.sum())})
    R = pd.DataFrame(rows)
    R["d_ndvi"] = (R.ndvi_2023 - R.ndvi_2018).round(3)
    R["veg_removed"] = R.d_ndvi < -NDVI_DROP
    R.to_csv(C.OUT_DIR / "planet_check_sites.csv", index=False)

    summ = []
    for t, grp in R.groupby("transition"):
        summ.append({"check": "conversion", "group": t, "n_sites": len(grp),
                     "median_ndvi_2018": grp.ndvi_2018.median(), "median_ndvi_2023": grp.ndvi_2023.median(),
                     "median_d_ndvi": grp.d_ndvi.median(), "share_veg_removed": round(grp.veg_removed.mean(), 3)})
    # direction: NDVI should fall where vegetation became built or water, rise where built became green
    exp = {"crops->built": -1, "crops->water": -1, "built->crops": 1, "built->grass": 1}
    for t, sgn in exp.items():
        grp = R[R.transition == t]
        if len(grp):
            summ.append({"check": "direction", "group": t, "n_sites": len(grp),
                         "share_expected_sign": round(float((np.sign(grp.d_ndvi) == sgn).mean()), 3)})
    M = R.merge(S[["site_id", "observed_c"]], on="site_id")
    summ.append({"check": "link to Landsat", "group": "r(3 m NDVI change, observed LST change), all sites",
                 "n_sites": len(M), "r": round(float(M[["d_ndvi", "observed_c"]].corr().iloc[0, 1]), 3)})
    big = R[(R.transition == "crops->built") & (R.area_ha >= 4)]
    if len(big):
        summ.append({"check": "conversion", "group": "crops->built, sites >= 4 ha", "n_sites": len(big),
                     "median_ndvi_2018": big.ndvi_2018.median(), "median_ndvi_2023": big.ndvi_2023.median(),
                     "median_d_ndvi": big.d_ndvi.median(), "share_veg_removed": round(big.veg_removed.mean(), 3)})

    # street trees: 2023 IO LULC built pixels (10 m) vs 3 m NDVI
    summ += street_trees(n1, crs)  # n1 is already on the 2018 grid
    out = pd.DataFrame(summ)
    out["scenes"] = f"{pair['scenes'][y0]} ({pair['acquired'][y0][:10]}), {pair['scenes'][y1]} ({pair['acquired'][y1][:10]})"
    out["source"] = "PlanetScope SR harmonised to Sentinel-2 (c) Planet Labs PBC, Education and Research licence"
    out.to_csv(C.OUT_DIR / "planet_check.csv", index=False)
    print(out.drop(columns=["scenes", "source"]).to_string(index=False))


def street_trees(ndvi, crs) -> list:
    """Share of 3 m pixels with tree-like NDVI inside IO LULC 2023 built (class 7), per district in the AOI."""
    import planetary_computer as pc
    import pystac_client
    import rioxarray  # noqa: F401
    from rasterio.enums import Resampling
    import geopandas as gpd
    b = ndvi.rio.transform_bounds("EPSG:4326")
    cat = pystac_client.Client.open("https://planetarycomputer.microsoft.com/api/stac/v1", modifier=pc.sign_inplace)
    items = list(cat.search(collections=["io-lulc-annual-v02"], bbox=b, datetime="2023").items())
    import xarray as xr
    from rioxarray.merge import merge_arrays
    lc = merge_arrays([xr.open_dataarray(it.assets["data"].href, engine="rasterio").squeeze()
                       .rio.clip_box(*b, crs="EPSG:4326") for it in items])
    built = lc.rio.reproject_match(ndvi, resampling=Resampling.nearest).values == 7
    v = ndvi.values
    ok = built & np.isfinite(v)
    out = [{"check": "street trees", "group": "IO LULC 2023 built, whole AOI", "n_pixels_3m": int(ok.sum()),
            "share_tree_ndvi": round(float((v[ok] > NDVI_TREE).mean()), 3)}]
    d = gpd.read_file(C.ROOT / "assets" / "tashkent_districts.geojson").to_crs(crs)
    X, Y = np.meshgrid(ndvi.x.values, ndvi.y.values)
    from shapely import contains_xy
    for _, r in d.iterrows():
        m = ok & contains_xy(r.geometry, X, Y)
        if m.sum() > 10000:
            out.append({"check": "street trees", "group": f"IO LULC 2023 built, {r.get('district', r.get('name'))}",
                        "n_pixels_3m": int(m.sum()), "share_tree_ndvi": round(float((v[m] > NDVI_TREE).mean()), 3)})
    return out


if __name__ == "__main__":
    step = sys.argv[1] if len(sys.argv) > 1 else "search"
    test = "--test" in sys.argv
    {"search": search, "order": lambda: order(test), "download": lambda: download(test), "analyse": analyse,
     "quota": lambda: print(quota(session()))}[step]()
