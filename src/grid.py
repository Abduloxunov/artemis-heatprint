"""Analysis grids (EPSG:32642, 10/30/90 m, all aligned to the 90 m cell) and block helpers."""
from __future__ import annotations

from functools import lru_cache

import geopandas as gpd
import numpy as np
from odc.geo.geobox import GeoBox
from pyproj import Transformer
from rasterio import features

from . import config as C


@lru_cache
def districts() -> gpd.GeoDataFrame:
    """District polygons in EPSG:32642, sorted by name; `code` is 1..N (0 = outside the city)."""
    g = gpd.read_file(C.DISTRICTS_FILE).to_crs(C.CRS).sort_values("district").reset_index(drop=True)
    g["code"] = np.arange(1, len(g) + 1, dtype="int16")
    return g


@lru_cache
def bounds() -> tuple[float, float, float, float]:
    """City bounds + buffer, snapped outwards to multiples of the 90 m cell."""
    x0, y0, x1, y1 = districts().total_bounds
    b, r = C.AOI_BUFFER_M, C.RES_CELL
    return (
        float(np.floor((x0 - b) / r) * r),
        float(np.floor((y0 - b) / r) * r),
        float(np.ceil((x1 + b) / r) * r),
        float(np.ceil((y1 + b) / r) * r),
    )


def geobox(res: int) -> GeoBox:
    return GeoBox.from_bbox(bounds(), crs=C.CRS, resolution=res)


def shape(res: int) -> tuple[int, int]:
    gb = geobox(res)
    return int(gb.shape.y), int(gb.shape.x)


def lonlat_bbox(margin: float = 0.0) -> list[float]:
    x0, y0, x1, y1 = bounds()
    tr = Transformer.from_crs(C.CRS, "EPSG:4326", always_xy=True)
    xs, ys = tr.transform([x0, x0, x1, x1], [y0, y1, y0, y1])
    return [min(xs) - margin, min(ys) - margin, max(xs) + margin, max(ys) + margin]


@lru_cache
def district_raster(res: int) -> np.ndarray:
    """District code per pixel (0 outside the city)."""
    gb = geobox(res)
    g = districts()
    return features.rasterize(
        zip(g.geometry, g["code"].astype(int)),
        out_shape=shape(res),
        transform=gb.transform,
        fill=0,
        dtype="int16",
    )


def city_mask(res: int) -> np.ndarray:
    return district_raster(res) > 0


def block_mean(a: np.ndarray, f: int, min_valid: int = 1) -> np.ndarray:
    """NaN-aware mean over f x f blocks (array dims are exact multiples of f by construction)."""
    h, w = a.shape[-2] // f, a.shape[-1] // f
    b = a[..., : h * f, : w * f].reshape(*a.shape[:-2], h, f, w, f)
    n = np.sum(~np.isnan(b), axis=(-3, -1))
    with np.errstate(invalid="ignore"):
        m = np.nansum(b, axis=(-3, -1)) / n
    m[n < min_valid] = np.nan
    return m.astype("float32")


def block_frac(mask: np.ndarray, f: int) -> np.ndarray:
    h, w = mask.shape[0] // f, mask.shape[1] // f
    return mask[: h * f, : w * f].reshape(h, f, w, f).mean(axis=(1, 3)).astype("float32")


def cell_centers(res: int) -> tuple[np.ndarray, np.ndarray]:
    """x, y coordinates (EPSG:32642) of pixel centres, as 2-D arrays."""
    x0, _, _, y1 = bounds()
    h, w = shape(res)
    xs = x0 + (np.arange(w) + 0.5) * res
    ys = y1 - (np.arange(h) + 0.5) * res
    return np.meshgrid(xs, ys)


def dist_to_center(res: int) -> np.ndarray:
    tr = Transformer.from_crs("EPSG:4326", C.CRS, always_xy=True)
    cx, cy = tr.transform(*C.CITY_CENTER_LONLAT)
    xx, yy = cell_centers(res)
    return np.hypot(xx - cx, yy - cy).astype("float32")


def block_ids(res: int, block_m: int = C.BLOCK_M) -> np.ndarray:
    """Spatial block id per pixel (for bootstrap and cross-validation)."""
    x0, _, _, y1 = bounds()
    xx, yy = cell_centers(res)
    bx = ((xx - x0) // block_m).astype("int32")
    by = ((y1 - yy) // block_m).astype("int32")
    return by * (bx.max() + 1) + bx
