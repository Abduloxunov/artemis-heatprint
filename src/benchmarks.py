"""Benchmark zones: places whose heat is known in advance, taken from OpenStreetMap, not from the model.

    python -m src.benchmarks     # rebuild docs/benchmark_zones.geojson (the file is committed)

Expected cool: parks, forest/wood and standing water. Expected hot: industrial land, railway
yards, large car parks and markets. The selection uses only OSM tags and polygon area inside the
13 districts (never LST), so the test in src/validate.py cannot be tuned to the result:
per tag, the largest polygons above a minimum size, after dropping polygons that overlap an
already chosen zone of either kind, and "hot" polygons that OSM's own water, park or forest
polygons cover by more than 10 % (e.g. a fish farm tagged industrial). Data © OpenStreetMap contributors, ODbL 1.0.
"""
from __future__ import annotations

import io
import sys

import geopandas as gpd
import pandas as pd

from . import config as C
from . import grid

OUT = C.ROOT / "docs" / "benchmark_zones.geojson"

# (expected, OSM key, OSM value, minimum ha, how many). Order matters: earlier rules pick first.
RULES = [
    ("cool", "leisure", "park", 5, 6),
    ("cool", "landuse", "forest", 3, 3),
    ("cool", "natural", "wood", 3, 2),
    ("cool", "natural", "water", 2, 4),  # rivers and canals excluded below: too narrow for 30 m
    ("hot", "landuse", "industrial", 5, 6),
    ("hot", "landuse", "railway", 3, 3),
    ("hot", "amenity", "parking", 1, 3),
    ("hot", "amenity", "marketplace", 1, 3),
]
NARROW_WATER = {"river", "canal", "stream", "ditch", "drain", "riverbank"}


def fetch() -> gpd.GeoDataFrame:
    import osmnx as ox

    city = grid.districts()
    poly = city.to_crs(4326).union_all()
    tags: dict[str, list[str]] = {}
    for _, k, v, _, _ in RULES:
        tags.setdefault(k, []).append(v)
    f = ox.features_from_polygon(poly, tags)
    f = f[f.geometry.geom_type.isin(["Polygon", "MultiPolygon"])].reset_index()
    f = f.to_crs(C.CRS)
    f["geometry"] = f.geometry.intersection(city.union_all())  # inside the districts only
    f = f[~f.geometry.is_empty]
    f["area_ha"] = f.area / 1e4
    f["expected"] = None
    for expected, k, v, _, _ in RULES:
        if k in f:
            f.loc[f[k] == v, "expected"] = expected
    # a "hot" polygon that OSM itself maps as partly water or green (e.g. a fish farm tagged
    # industrial) is not an expected hot place: drop it when such polygons cover > 10 % of it
    green = f[f["expected"] == "cool"].union_all()
    chosen: list[dict] = []
    taken = gpd.GeoSeries([], crs=C.CRS)
    for expected, k, v, min_ha, n in RULES:
        if k not in f:
            continue
        c = f[(f[k] == v) & (f["area_ha"] >= min_ha)]
        if (k, v) == ("natural", "water") and "water" in c:
            c = c[~c["water"].isin(NARROW_WATER)]
        picked = 0
        for _, r in c.sort_values("area_ha", ascending=False).iterrows():
            if picked == n:
                break
            if expected == "hot" and r.geometry.intersection(green).area > 0.1 * r.geometry.area:
                continue
            if len(taken) and taken.intersects(r.geometry.buffer(30)).any():
                continue  # one place, one zone; a 30 m gap keeps the Landsat pixels apart
            chosen.append({"expected": expected, "name": latin_name(r, v),
                           "source": f"OSM {k}={v}", "osm_id": f"{r['element']}/{r['id']}",
                           "area_ha": round(float(r["area_ha"]), 1), "geometry": r.geometry})
            taken = pd.concat([taken, gpd.GeoSeries([r.geometry], crs=C.CRS)], ignore_index=True)
            picked += 1
    z = gpd.GeoDataFrame(chosen, crs=C.CRS)
    z["district"] = [", ".join(city[city.intersects(g)].sort_values("district")["district"]) for g in z.geometry]
    z = z.sort_values(["expected", "source", "area_ha"], ascending=[True, True, False]).reset_index(drop=True)
    z.insert(0, "zone_id", [f"{e[0].upper()}{i + 1:02d}" for i, e in
                            zip(z.groupby("expected").cumcount(), z["expected"])])
    z["geometry"] = z.geometry.simplify(5, preserve_topology=True)
    return z


def latin_name(r, v: str) -> str:
    """English or Uzbek Latin OSM name; a plain English label when only a Cyrillic name exists."""
    for key in ("name:en", "name:uz-Latn", "name:uz", "name"):
        n = r.get(key)
        if isinstance(n, str) and n.strip() and not any(0x0400 <= ord(ch) <= 0x04FF for ch in n):
            return n.strip()
    return f"unnamed {v}"


def main() -> None:
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    z = fetch()
    print(z.drop(columns="geometry").to_string(index=False))
    print(f"{(z['expected'] == 'cool').sum()} cool and {(z['expected'] == 'hot').sum()} hot zones")
    z.to_crs(4326).to_file(OUT, driver="GeoJSON", COORDINATE_PRECISION=6)
    print(f"Wrote {OUT.relative_to(C.ROOT)} (© OpenStreetMap contributors, ODbL)")


if __name__ == "__main__":
    main()
