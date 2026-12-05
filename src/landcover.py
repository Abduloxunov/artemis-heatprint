"""Land cover (IO LULC annual v02, 10 m, 2017-2023) aggregated to the 90 m cells."""
from __future__ import annotations

import numpy as np
from scipy import ndimage

from . import config as C
from . import grid

RAW = C.DATA_DIR / "raw"
NAMES = tuple(C.CLASSES)  # water, trees, crops, built, bare, grass
F = C.RES_CELL // C.RES_LULC  # 9 x 9 land-cover pixels per cell


def shares(L: np.ndarray) -> np.ndarray:
    """(years, H, W) class codes -> (years, classes, h, w) share of each class per 90 m cell."""
    return np.stack([np.stack([grid.block_frac(L[t] == C.CLASSES[n], F) for n in NAMES]) for t in range(len(L))])


def transitions(L: np.ndarray, years=C.LULC_YEARS) -> tuple[np.ndarray, np.ndarray]:
    """T[o, d]: share of the cell whose pixels were class o in both 2017 and 2018 and class d in
    both 2022 and 2023 (stable before and after, so single-year classification noise is ignored).
    Also returns the share of pixels that are stable in both pairs."""
    y = list(years)
    b0, b1, a0, a1 = (L[y.index(k)] for k in (2017, 2018, 2022, 2023))
    stable = (b0 == b1) & (a0 == a1)
    h, w = b0.shape[0] // F, b0.shape[1] // F
    T = np.zeros((len(NAMES), len(NAMES), h, w), "float32")
    for i, o in enumerate(NAMES):
        so = stable & (b0 == C.CLASSES[o])
        for j, d in enumerate(NAMES):
            T[i, j] = grid.block_frac(so & (a1 == C.CLASSES[d]), F)
    return T, grid.block_frac(stable, F)


def run() -> None:
    z = np.load(RAW / "lulc.npz")
    L = z["lulc"]
    S = shares(L)
    T, stable = transitions(L)
    codes = np.array([C.CLASSES[n] for n in NAMES], "uint8")
    majority = codes[np.argmax(S, axis=1)]
    majority[S.sum(axis=1) < 0.5] = 0
    # distance to open water (2023), from 30 m water pixels
    water30 = grid.block_frac(L[-1] == C.CLASSES["water"], C.RES_LANDSAT // C.RES_LULC) >= 0.5
    dist30 = ndimage.distance_transform_edt(~water30).astype("float32") * C.RES_LANDSAT
    np.savez_compressed(
        C.DERIVED_DIR / "landcover.npz",
        shares=S.astype("float32"), trans=T, stable=stable, majority=majority,
        water_dist90=grid.block_mean(dist30, C.RES_CELL // C.RES_LANDSAT),
        names=np.array(NAMES), years=np.array(C.LULC_YEARS, "int16"),
    )
    conv = {f"{o}->{d}": T[i, j].sum() * C.RES_CELL**2 / 1e4 for i, o in enumerate(NAMES)
            for j, d in enumerate(NAMES) if i != j and T[i, j].sum() * C.RES_CELL**2 / 1e4 >= 20}
    print("Land cover: stable conversions 2017->2023 (ha):", {k: round(v) for k, v in sorted(conv.items(), key=lambda kv: -kv[1])})


def load() -> dict:
    z = np.load(C.DERIVED_DIR / "landcover.npz")
    return {k: z[k] for k in z.files}
