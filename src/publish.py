"""Publish outputs/: every GeoTIFF as a Cloud-Optimized GeoTIFF, plus a static STAC catalog.

    python -m src.publish              # convert outputs/*.tif to COG in place, write outputs/stac/
    python -m src.publish --validate   # also validate the catalog against the STAC JSON schemas
                                       # (needs jsonschema and network access to the schema URLs)

Idempotent: a file that is already a COG with our layout is left untouched, and the catalog is
written without timestamps, so a second run changes nothing. Pixel values, nodata, CRS
(EPSG:32642), transform, band descriptions and tags are kept; each rewrite is checked against
the original before it replaces it.
"""
from __future__ import annotations

import argparse
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pystac
import rasterio
import rasterio.shutil
from pystac.extensions.projection import ProjectionExtension
from pystac.layout import CustomLayoutStrategy
from rasterio.warp import transform_bounds, transform_geom

from . import config as C

STAC_DIR = C.OUT_DIR / "stac"
COLLECTION_ID = "heatprint-tashkent"
BLOCK = 512
# Categorical and count rasters get nearest-neighbour overviews, continuous ones average.
NEAREST = {"gi_star_cluster", "hotspot_years", "lst_obs_count"}

# Titles and contents from docs/SYSTEM_DESIGN.md section 7 (Outputs); periods as in config.
RECENT = (f"{C.RECENT_YEARS[0]}-06-01", f"{C.RECENT_YEARS[-1]}-08-31")
ALL_YEARS = (f"{C.YEARS[0]}-06-01", f"{C.YEARS[-1]}-08-31")
CATALOG = {
    "lst_anomaly_recent": ("Recent LST anomaly", "Mean summer LST anomaly 2022-2026, 30 m", RECENT),
    "lst_obs_count": ("Clear-scene count", "Clear-scene count behind the recent anomaly, summers 2022-2026, 30 m",
                      RECENT),
    "hotspot_persistence": ("Hotspot persistence",
                            "Share of clear scenes in which the pixel was a hotspot, 2022-2026, 30 m", RECENT),
    "gi_star_z": ("Gi* z-score", "Getis-Ord Gi* z of the recent LST anomaly, 90 m", RECENT),
    "gi_star_cluster": ("Gi* clusters", "Significant Gi* hot (1) and cool (-1) clusters at FDR 0.05, 90 m", RECENT),
    "hotspot_years": ("Yearly hotspots", "Number of summers 2014-2026 in which the 90 m cell was a hotspot",
                      ALL_YEARS),
    "ndvi_recent": ("NDVI (recent)", "Factor layer: mean summer NDVI 2022-2026, 30 m", RECENT),
    "albedo_recent": ("Albedo (recent)", "Factor layer: mean summer albedo 2022-2026, 30 m", RECENT),
    "priority_score": ("Cooling priority score", "Priority score 0-1 behind the ranked priority areas, 90 m", RECENT),
    f"lst_heldout_{C.HELD_OUT_DATE}": (f"Held-out LST {C.HELD_OUT_DATE}",
                                       "The held-out Landsat 9 scene (validation only, never used for fitting), 30 m",
                                       (C.HELD_OUT_DATE, C.HELD_OUT_DATE)),
}


def describe(stem: str) -> tuple[str, str, tuple[str, str]]:
    """(title, content, (first day, last day)) of one output raster."""
    if stem in CATALOG:
        return CATALOG[stem]
    if m := re.fullmatch(r"lst_summer_(\d{4})", stem):
        y = m.group(1)
        return f"Summer LST {y}", f"Mean summer LST (deg C) {y}, 30 m, QA-masked", (f"{y}-06-01", f"{y}-08-31")
    print(f"publish: {stem}.tif has no entry in CATALOG, catalogued with its GeoTIFF description only")
    return stem, "HeatPrint output raster", ALL_YEARS


# --- Cloud-Optimized GeoTIFF -------------------------------------------------------------------

def is_cog(path: Path) -> bool:
    """GDAL marks a file written by the COG driver with LAYOUT=COG; we also want our tiling."""
    with rasterio.open(path) as src:
        layout = src.tags(ns="IMAGE_STRUCTURE").get("LAYOUT", "")
        tiled = all(b == (BLOCK, BLOCK) for b in src.block_shapes)
        overviews_ok = max(src.shape) <= BLOCK or len(src.overviews(1)) > 0
        return layout.upper() == "COG" and tiled and overviews_ok


def _snapshot(path: Path) -> dict:
    with rasterio.open(path) as src:
        return dict(data=src.read(), mask=src.read_masks(), nodata=src.nodata, crs=src.crs, transform=src.transform,
                    dtypes=src.dtypes, descriptions=src.descriptions, tags=src.tags(),
                    band_tags=[src.tags(b) for b in src.indexes])


def same_raster(a: dict, b: dict) -> bool:
    nodata_same = (a["nodata"] == b["nodata"]) or (a["nodata"] is not None and b["nodata"] is not None
                                                   and np.isnan(a["nodata"]) and np.isnan(b["nodata"]))
    floating = np.issubdtype(a["data"].dtype, np.floating)
    return (nodata_same and a["crs"] == b["crs"] and a["transform"] == b["transform"] and a["dtypes"] == b["dtypes"]
            and a["descriptions"] == b["descriptions"] and a["tags"] == b["tags"] and a["band_tags"] == b["band_tags"]
            and np.array_equal(a["mask"], b["mask"])
            and np.array_equal(a["data"], b["data"], equal_nan=floating))


def to_cog(path: Path) -> bool:
    """Rewrite one GeoTIFF as a COG in place. Returns True if the file was rewritten."""
    if is_cog(path):
        return False
    tmp = path.with_suffix(".cog.tmp.tif")
    resampling = "NEAREST" if path.stem in NEAREST else "AVERAGE"
    try:
        rasterio.shutil.copy(path, tmp, driver="COG", BLOCKSIZE=BLOCK, COMPRESS="DEFLATE", LEVEL=9, PREDICTOR="YES",
                             OVERVIEWS="AUTO", RESAMPLING=resampling, BIGTIFF="NO", NUM_THREADS="ALL_CPUS")
        if not same_raster(_snapshot(path), _snapshot(tmp)):
            raise RuntimeError(f"{path.name}: COG differs from the original, left unchanged")
        if not is_cog(tmp):
            raise RuntimeError(f"{path.name}: rewrite did not validate as COG, left unchanged")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
    return True


# --- STAC catalog ------------------------------------------------------------------------------

def _dt(day: str, end: bool = False) -> datetime:
    d = datetime.fromisoformat(day).replace(tzinfo=timezone.utc)
    return d.replace(hour=23, minute=59, second=59) if end else d


def make_item(path: Path) -> pystac.Item:
    stem = path.stem
    title, content, (start, end) = describe(stem)
    with rasterio.open(path) as src:
        bbox = list(transform_bounds(src.crs, "EPSG:4326", *src.bounds, densify_pts=21))
        footprint = {"type": "Polygon", "coordinates": [[
            [src.bounds.left, src.bounds.bottom], [src.bounds.right, src.bounds.bottom],
            [src.bounds.right, src.bounds.top], [src.bounds.left, src.bounds.top],
            [src.bounds.left, src.bounds.bottom]]]}
        geometry = transform_geom(src.crs, "EPSG:4326", footprint, precision=6)
        geometry["coordinates"] = [[list(p) for p in ring] for ring in geometry["coordinates"]]
        epsg, shape, transform = src.crs.to_epsg(), list(src.shape), list(src.transform)[:6]
        band_desc = src.descriptions[0] or ""
        res = src.res[0]
    single_day = start == end
    item = pystac.Item(
        id=stem, geometry=geometry, bbox=[round(v, 6) for v in bbox],
        datetime=_dt(start) if single_day else None,
        start_datetime=_dt(start), end_datetime=_dt(end, end=True),
        properties={"title": title, "description": f"{content}. {band_desc}".strip(), "gsd": res},
        collection=COLLECTION_ID,
    )
    proj = ProjectionExtension.ext(item, add_if_missing=True)
    proj.epsg, proj.shape, proj.transform = epsg, shape, transform
    item.add_asset("data", pystac.Asset(href=str(path.resolve()), title=title, media_type=pystac.MediaType.COG,
                                        roles=["data"]))
    return item


def build_catalog(tifs: list[Path]) -> pystac.Catalog:
    items = [make_item(p) for p in tifs]
    west, south = min(i.bbox[0] for i in items), min(i.bbox[1] for i in items)
    east, north = max(i.bbox[2] for i in items), max(i.bbox[3] for i in items)
    collection = pystac.Collection(
        id=COLLECTION_ID,
        title="HeatPrint Tashkent: summer heat rasters",
        description=("Raster outputs of the HeatPrint pipeline for Tashkent: summer land surface temperature from "
                     "Landsat 8/9 Collection 2 Level-2 (QA-masked), hotspot layers, factor layers and the cooling "
                     "priority score. Cloud-Optimized GeoTIFFs in EPSG:32642 (UTM 42N)."),
        extent=pystac.Extent(pystac.SpatialExtent([[west, south, east, north]]),
                             pystac.TemporalExtent([[_dt(ALL_YEARS[0]), _dt(ALL_YEARS[1], end=True)]])),
        license="other",
        keywords=["urban heat island", "land surface temperature", "Landsat", "Tashkent"],
        providers=[pystac.Provider(name="HeatPrint", roles=[pystac.ProviderRole.PROCESSOR])],
    )
    collection.add_items(items)
    catalog = pystac.Catalog(id="heatprint", title="HeatPrint outputs",
                             description="Static STAC catalog of the HeatPrint raster outputs (outputs/*.tif).")
    catalog.add_child(collection)
    return catalog


def write_catalog(catalog: pystac.Catalog) -> None:
    # stac/catalog.json, stac/<collection>/collection.json, stac/<collection>/<item>.json
    layout = CustomLayoutStrategy(item_func=lambda item, parent_dir: f"{parent_dir}/{item.id}.json")
    catalog.normalize_hrefs(str(STAC_DIR), strategy=layout)
    catalog.make_all_asset_hrefs_relative()  # e.g. ../../lst_summer_2024.tif
    if STAC_DIR.exists():  # drop items of rasters that no longer exist
        for old in STAC_DIR.rglob("*.json"):
            old.unlink()
    catalog.save(catalog_type=pystac.CatalogType.SELF_CONTAINED)


def check_catalog(root: Path = STAC_DIR) -> int:
    """Structural check without network: links resolve, assets exist, required fields present."""
    cat = pystac.Catalog.from_file(str(root / "catalog.json"))
    n = 0
    for item in cat.get_items(recursive=True):
        d = json.loads(Path(item.get_self_href()).read_text())
        for key in ("type", "stac_version", "id", "geometry", "bbox", "properties", "links", "assets"):
            assert key in d, (item.id, key)
        p = item.properties
        assert p.get("datetime") or (p.get("start_datetime") and p.get("end_datetime")), item.id
        assert p.get("proj:code") == C.CRS or p.get("proj:epsg") == int(C.CRS.split(":")[1]), item.id
        for asset in d["assets"].values():
            assert not asset["href"].startswith(("/", "http")) and ":" not in asset["href"], (item.id, asset["href"])
            assert (Path(item.get_self_href()).parent / asset["href"]).is_file(), (item.id, asset["href"])
        n += 1
    for link in json.loads((root / "catalog.json").read_text())["links"]:
        assert link["rel"] == "self" or not link["href"].startswith(("/", "http")), link
    return n


def run(validate: bool = False) -> dict:
    """Last stage of python -m src.run: COGs in place + STAC catalog."""
    tifs = sorted(C.OUT_DIR.glob("*.tif"))
    rewritten = [p.name for p in tifs if to_cog(p)]
    print(f"COG: {len(rewritten)} rewritten, {len(tifs) - len(rewritten)} already COG")
    catalog = build_catalog(tifs)
    write_catalog(catalog)
    n = check_catalog()
    print(f"STAC: {n} items in {STAC_DIR.relative_to(C.ROOT)}/catalog.json")
    if validate:
        print(f"STAC schema validation: {catalog.validate_all()} objects valid")
    return {"cog_rasters": len(tifs), "stac_items": n}


def main(validate: bool = False) -> None:
    run(validate)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--validate", action="store_true", help="validate against the STAC JSON schemas (network)")
    main(ap.parse_args().validate)
