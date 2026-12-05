"""Spectral indices from the yearly summer reflectance composites (Landsat C2 L2 SR)."""
from __future__ import annotations

import numpy as np

from . import config as C
from . import grid

RAW = C.DATA_DIR / "raw"


def reflectance(dn: np.ndarray) -> np.ndarray:
    r = dn.astype("float32") * C.SR_SCALE + C.SR_OFFSET
    r[dn == 0] = np.nan
    return r


def norm_diff(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    with np.errstate(invalid="ignore", divide="ignore"):
        return ((a - b) / (a + b)).astype("float32")


def compute(sr: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    """sr: reflectance per band name -> NDVI, NDBI, MNDWI and broadband albedo."""
    return {
        "ndvi": norm_diff(sr["nir08"], sr["red"]),
        "ndbi": norm_diff(sr["swir16"], sr["nir08"]),
        "mndwi": norm_diff(sr["green"], sr["swir16"]),
        # Liang (2001) shortwave albedo, as commonly applied to OLI bands 2, 4, 5, 6, 7
        "albedo": (0.356 * sr["blue"] + 0.130 * sr["red"] + 0.373 * sr["nir08"]
                   + 0.085 * sr["swir16"] + 0.072 * sr["swir22"] - 0.0018).astype("float32"),
    }


def run() -> None:
    from .files import write_tif

    f = C.RES_CELL // C.RES_LANDSAT
    names = ("ndvi", "ndbi", "mndwi", "albedo")
    h, w = grid.shape(C.RES_CELL)
    per_year90 = {n: np.full((len(C.YEARS), h, w), np.nan, "float32") for n in names}
    recent30 = {n: [] for n in names}
    for i, year in enumerate(C.YEARS):
        p = RAW / "landsat" / f"{year}.npz"
        if not p.exists():
            continue
        z = np.load(p)
        idx = compute({b: reflectance(z[f"sr_{b}"]) for b in ("blue", "green", "red", "nir08", "swir16", "swir22")})
        for n in names:
            per_year90[n][i] = grid.block_mean(idx[n], f, min_valid=5)
            if year in C.RECENT_YEARS:
                recent30[n].append(idx[n])
    rec = {}
    for n in names:
        with np.errstate(invalid="ignore"):
            rec[n] = np.nanmean(np.stack(recent30[n]), axis=0).astype("float32")
    label = f"{min(C.RECENT_YEARS)}-{max(C.RECENT_YEARS)}"
    write_tif(C.OUT_DIR / "ndvi_recent.tif", rec["ndvi"], C.RES_LANDSAT, desc=f"Mean summer NDVI {label}")
    write_tif(C.OUT_DIR / "albedo_recent.tif", rec["albedo"], C.RES_LANDSAT, desc=f"Mean summer albedo {label}")
    C.DERIVED_DIR.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        C.DERIVED_DIR / "indices.npz",
        **{f"{n}90": per_year90[n] for n in names},
        **{f"{n}_recent90": grid.block_mean(rec[n], f, min_valid=5) for n in names},
        years=np.array(C.YEARS, "int16"),
    )
    print("Indices: NDVI, NDBI, MNDWI, albedo per year (90 m) and recent mean (30 m)")


def load() -> dict:
    z = np.load(C.DERIVED_DIR / "indices.npz")
    return {k: z[k] for k in z.files}
