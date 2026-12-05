"""Writing outputs: GeoTIFF (EPSG:32642, deflate) and GeoPackage helpers."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import rasterio

from . import config as C
from . import grid


def write_tif(path: Path, arr: np.ndarray, res: int, desc: str = "", dtype: str = "float32") -> None:
    gb = grid.geobox(res)
    h, w = grid.shape(res)
    assert arr.shape[-2:] == (h, w), (arr.shape, (h, w))
    bands = arr[None] if arr.ndim == 2 else arr
    path.parent.mkdir(parents=True, exist_ok=True)
    floating = np.issubdtype(np.dtype(dtype), np.floating)
    profile = dict(
        driver="GTiff", height=h, width=w, count=bands.shape[0], dtype=dtype, crs=C.CRS,
        transform=gb.transform, nodata=np.nan if floating else None, compress="deflate",
        predictor=3 if floating else 2, tiled=True, blockxsize=256, blockysize=256,
    )
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(bands.astype(dtype))
        for b in range(bands.shape[0]):
            dst.set_band_description(b + 1, desc)
        dst.update_tags(DESCRIPTION=desc, PROJECT="HeatPrint", CRS_NOTE="EPSG:32642, areas in m2")
