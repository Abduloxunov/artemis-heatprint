"""DATA STEP: download everything the pipeline reads into HP_DATA_DIR (default ./data).

    python -m src.fetch               # all sources; anything already cached is skipped
    python -m src.fetch --districts   # rebuild assets/tashkent_districts.geojson from OSM
                                      # (the file is committed, a judge never needs this)

Planetary Computer needs no account. Each year is searched again just before it is read, so
the short-lived SAS tokens never expire mid-download, and an interrupted run resumes.
"""
from __future__ import annotations

import argparse
import io
import sys
import time
import urllib.request
import warnings

import numpy as np

from . import config as C

warnings.filterwarnings("ignore", category=RuntimeWarning)
RAW = C.DATA_DIR / "raw"
SR_BANDS = ("blue", "green", "red", "nir08", "swir16", "swir22")
SR_SCENES_PER_YEAR = 3  # clearest scenes of each summer used for the reflectance composite
WORLDPOP_URL = (
    "https://data.worldpop.org/GIS/Population/Global_2015_2030/R2025A/2025/UZB/v1/100m/"
    "constrained/uzb_pop_2025_CN_100m_R2025A_v1.tif"
)


def save_npz(path, **arrays) -> None:
    """Write atomically, so an interrupted run never leaves a half file that looks finished."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.stem + ".part.npz")
    np.savez_compressed(tmp, **arrays)
    tmp.replace(path)


def fetch_districts() -> None:
    import osmnx as ox

    ids = list(C.DISTRICT_RELATIONS.items())
    g = ox.geocode_to_gdf([f"R{rid}" for _, rid in ids], by_osmid=True)
    by_id = {rid: name for name, rid in ids}
    g["osm_id"] = g["osm_id"].astype(int)
    g["district"] = g["osm_id"].map(by_id)
    g = g[["district", "osm_id", "name", "geometry"]].rename(columns={"name": "name_osm"})
    g = g.sort_values("district").set_crs(4326, allow_override=True)
    a = g.to_crs(C.CRS)
    overlap_ha = (a.area.sum() - a.union_all().area) / 1e4
    print(f"{len(g)} districts, {a.area.sum() / 1e4:,.0f} ha, overlap {overlap_ha:,.1f} ha")
    C.ASSETS_DIR.mkdir(exist_ok=True)
    g.to_file(C.DISTRICTS_FILE, driver="GeoJSON", COORDINATE_PRECISION=6)


def fetch_landsat(cat) -> None:
    for year in C.YEARS:
        for attempt in range(1, 4):  # blob reads fail now and then; a retry re-signs the URLs
            try:
                fetch_landsat_year(cat, year)
                break
            except Exception as e:  # noqa: BLE001
                print(f"{year}: attempt {attempt} failed ({type(e).__name__}); retrying", flush=True)
                time.sleep(5 * attempt)
        else:
            raise RuntimeError(f"Landsat {year} failed three times; run the data step again to resume")


def fetch_landsat_year(cat, year: int) -> None:
    import odc.stac

    from . import grid, stac

    out = RAW / "landsat" / f"{year}.npz"
    if out.exists():
        return
    t0 = time.time()
    items = stac.landsat_items(cat, year)
    if not items:
        print(f"{year}: no scenes", flush=True)
        return
    gb = grid.geobox(C.RES_LANDSAT)
    city = grid.city_mask(C.RES_LANDSAT)
    # fail_on_error=False: a few archive files are unreadable (e.g. ST_QA of 2022-07-01); such a
    # band comes back as a constant fill, and the scene is dropped below instead of stopping the run.
    ds = odc.stac.load(items, bands=["lwir11", "qa_pixel", "qa"], geobox=gb, groupby="solar_day",
                       resampling="nearest", pool=16, fail_on_error=False)
    broken = [k for k in range(ds.sizes["time"])
              if any(np.all(ds[b].values[k] == ds[b].values[k].flat[0]) for b in ("lwir11", "qa_pixel", "qa"))]
    for k in broken:
        print(f"{year}: dropped {str(ds.time.values[k])[:10]} (a band could not be read)", flush=True)
    ds = ds.isel(time=[k for k in range(ds.sizes["time"]) if k not in broken])
    dates = np.array([str(t)[:10] for t in ds.time.values])
    meta = {i.datetime.strftime("%Y-%m-%d"): i for i in items}
    qa = ds["qa_pixel"].values
    clear = ((qa & C.QA_BAD_BITS) == 0) & (ds["lwir11"].values > 0)
    valid = clear[:, city].mean(axis=1)
    # Reflectance composite from the clearest scenes (indices: NDVI, NDBI, MNDWI, albedo).
    # Kept in date order, because odc-stac returns the loaded scenes in date order.
    order = sorted(k for k in np.argsort(-valid) if valid[k] >= C.MIN_VALID_FRACTION)
    order = sorted(sorted(order, key=lambda k: -valid[k])[:SR_SCENES_PER_YEAR]) or [int(np.argmax(valid))]
    sr = odc.stac.load([meta[dates[k]] for k in order], bands=list(SR_BANDS), geobox=gb,
                       groupby="solar_day", resampling="nearest", pool=16, fail_on_error=False)
    assert [str(t)[:10] for t in sr.time.values] == list(dates[order])
    ok = clear[order]
    comp = {}
    for b in SR_BANDS:
        v = sr[b].values.astype("float32")
        v[~ok | (v == 0)] = np.nan
        comp[b] = np.nan_to_num(np.nanmedian(v, axis=0), nan=0).round().astype("uint16")
    save_npz(
        out,
        st=ds["lwir11"].values.astype("uint16"),
        qa_pixel=qa.astype("uint16"),
        st_qa=ds["qa"].values.astype("int16"),
        dates=dates,
        ids=np.array([meta[d].id for d in dates]),
        platform=np.array([meta[d].properties["platform"] for d in dates]),
        valid_city=valid.astype("float32"),
        sr_dates=dates[order],
        **{f"sr_{b}": comp[b] for b in SR_BANDS},
    )
    print(f"{year}: {len(dates)} scenes, SR from {len(order)}, {time.time() - t0:.0f} s", flush=True)


def fetch_lulc(cat) -> None:
    import odc.stac

    from . import grid

    out = RAW / "lulc.npz"
    if out.exists():
        return
    items = list(cat.search(collections=["io-lulc-annual-v02"], bbox=grid.lonlat_bbox(), max_items=200).items())
    gb = grid.geobox(C.RES_LULC)
    stack = []
    for year in C.LULC_YEARS:
        its = [i for i in items if i.properties["start_datetime"].startswith(str(year))]
        arr = np.zeros(grid.shape(C.RES_LULC), "uint8")
        for it in its:  # mosaic if the city ever spans two tiles
            a = odc.stac.load([it], bands=["data"], geobox=gb, resampling="nearest", pool=8)["data"].values[0]
            arr = np.where(arr == 0, a, arr)
        stack.append(arr)
        print(f"LULC {year}: {len(its)} tile(s)", flush=True)
    save_npz(out, lulc=np.stack(stack), years=np.array(C.LULC_YEARS))


def fetch_dem(cat) -> None:
    import odc.stac

    from . import grid

    out = RAW / "dem.npz"
    if out.exists():
        return
    items = list(cat.search(collections=["cop-dem-glo-30"], bbox=grid.lonlat_bbox()).items())
    ds = odc.stac.load(items, bands=["data"], geobox=grid.geobox(C.RES_LANDSAT), resampling="bilinear", pool=8)
    save_npz(out, dem=ds["data"].values[0].astype("float32"))
    print(f"DEM: {len(items)} tile(s)", flush=True)


def fetch_worldpop() -> None:
    """WorldPop 2025 (100 m, constrained) re-binned to the 90 m grid, mass-conserving."""
    import rasterio
    from pyproj import Transformer
    from rasterio.windows import from_bounds

    from . import grid

    out = RAW / "worldpop_90m.npz"
    if out.exists():
        return
    tif = RAW / "worldpop_2025.tif"
    if not tif.exists():
        tif.parent.mkdir(parents=True, exist_ok=True)
        tmp = tif.with_suffix(".part")
        urllib.request.urlretrieve(WORLDPOP_URL, tmp)
        tmp.replace(tif)
    lon0, lat0, lon1, lat1 = grid.lonlat_bbox(margin=0.01)
    with rasterio.open(tif) as src:
        win = from_bounds(lon0, lat0, lon1, lat1, src.transform).round_offsets().round_lengths()
        pop = src.read(1, window=win).astype("float64")
        tr = src.window_transform(win)
        nod = src.nodata
    pop[(pop == nod) | ~np.isfinite(pop) | (pop < 0)] = 0
    # split each source pixel into 4 x 4 sub-pixels so the 100 m -> 90 m binning has no aliasing
    s = 4
    rows, cols = np.indices(pop.shape)
    sub = (np.arange(s) + 0.5) / s
    lon = tr.c + (cols[..., None, None] + sub[None, None, None, :]) * tr.a
    lat = tr.f + (rows[..., None, None] + sub[None, None, :, None]) * tr.e
    lon, lat = np.broadcast_arrays(lon, lat)
    w = np.broadcast_to((pop / s**2)[..., None, None], lon.shape)
    x, y = Transformer.from_crs("EPSG:4326", C.CRS, always_xy=True).transform(lon.ravel(), lat.ravel())
    x0, _, _, y1 = grid.bounds()
    h, wd = grid.shape(C.RES_CELL)
    c = np.floor((x - x0) / C.RES_CELL).astype(int)
    r = np.floor((y1 - y) / C.RES_CELL).astype(int)
    keep = (r >= 0) & (r < h) & (c >= 0) & (c < wd)
    p90 = np.bincount(r[keep] * wd + c[keep], weights=w.ravel()[keep], minlength=h * wd).reshape(h, wd)
    city = grid.city_mask(C.RES_CELL)
    print(f"WorldPop 2025: {p90[city].sum():,.0f} residents inside the districts", flush=True)
    save_npz(out, pop=p90.astype("float32"))


def main() -> None:
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--districts", action="store_true", help="rebuild the district asset from OSM and stop")
    ap.add_argument("--only", choices=["landsat", "lulc", "dem", "worldpop"], help="fetch one source")
    args = ap.parse_args()
    if args.districts or not C.DISTRICTS_FILE.exists():
        fetch_districts()
        if args.districts:
            return
    import odc.stac

    from . import stac

    odc.stac.configure_rio(cloud_defaults=True)
    t0 = time.time()
    print(f"Data directory: {C.DATA_DIR}", flush=True)
    steps = {
        "worldpop": fetch_worldpop,
        "dem": lambda: fetch_dem(stac.client()),
        "lulc": lambda: fetch_lulc(stac.client()),
        "landsat": lambda: fetch_landsat(stac.client()),
    }
    for name, step in steps.items():
        if args.only in (None, name):
            step()
    print(f"Data step finished in {(time.time() - t0) / 60:.1f} min", flush=True)


if __name__ == "__main__":
    main()
