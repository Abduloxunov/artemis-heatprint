"""Land surface temperature: QA masking, per-scene anomaly, hotspot counts and composites.

One pass over the cached scenes. Nothing is held for all scenes at 30 m at once: 30 m layers are
accumulated scene by scene; only the 90 m anomaly stack (used by the experiments) is kept whole.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config as C
from . import grid

RAW = C.DATA_DIR / "raw"


def to_celsius(st_dn: np.ndarray) -> np.ndarray:
    """Landsat C2 L2 ST_B10 digital number -> land surface temperature in degrees C."""
    return (st_dn.astype("float32") * C.ST_SCALE + C.ST_OFFSET - 273.15).astype("float32")


def clear_mask(st_dn: np.ndarray, qa_pixel: np.ndarray, st_qa: np.ndarray) -> np.ndarray:
    """True where the pixel is usable: no fill, dilated cloud, cirrus, cloud, shadow or snow
    (QA_PIXEL bits 0-5), a valid ST value and ST uncertainty <= ST_QA_MAX_K."""
    return (
        (st_dn > 0)
        & ((qa_pixel & C.QA_BAD_BITS) == 0)
        & (st_qa >= 0)
        & (st_qa.astype("float32") * 0.01 <= C.ST_QA_MAX_K)
    )


def scene_lst(st_dn, qa_pixel, st_qa) -> np.ndarray:
    lst = to_celsius(st_dn)
    lst[~clear_mask(st_dn, qa_pixel, st_qa)] = np.nan
    return lst


def anomaly(lst: np.ndarray, city: np.ndarray) -> tuple[np.ndarray, float]:
    """LST minus the scene's city median: removes weather and sensor differences between dates."""
    med = float(np.nanmedian(lst[city]))
    return lst - med, med


def iter_scenes():
    """Yield (meta, lst_30m) for every cached scene in date order, held-out scene included."""
    for year in C.YEARS:
        f = RAW / "landsat" / f"{year}.npz"
        if not f.exists():
            continue
        z = np.load(f)
        for k, d in enumerate(z["dates"]):
            meta = {"date": str(d), "year": year, "id": str(z["ids"][k]), "platform": str(z["platform"][k])}
            yield meta, scene_lst(z["st"][k], z["qa_pixel"][k], z["st_qa"][k])


def run() -> dict:
    """Write the LST layers and the per-scene 90 m anomaly stack. Returns summary numbers."""
    from .files import write_tif

    city30 = grid.city_mask(C.RES_LANDSAT)
    h30, w30 = grid.shape(C.RES_LANDSAT)
    f = C.RES_CELL // C.RES_LANDSAT
    years = list(C.YEARS)
    lst_sum = np.zeros((len(years), h30, w30), "float32")
    lst_n = np.zeros((len(years), h30, w30), "uint16")
    rec_anom_sum = np.zeros((h30, w30), "float32")
    rec_n = np.zeros((h30, w30), "uint16")
    rec_hot = np.zeros((h30, w30), "uint16")
    rows, anom90, held = [], [], None

    for meta, lst in iter_scenes():
        valid = float(np.mean(~np.isnan(lst[city30])))
        row = {**meta, "valid_city": round(valid, 3)}
        held_out = meta["date"] == C.HELD_OUT_DATE
        if valid < (0.3 if held_out else C.MIN_VALID_FRACTION):
            rows.append({**row, "used": False, "reason": "clear share below threshold"})
            continue
        a, med = anomaly(lst, city30)
        mu, sd = float(np.nanmean(lst[city30])), float(np.nanstd(lst[city30]))
        hot = lst >= mu + C.HOT_Z * sd  # scene hotspot rule (NaN compares False)
        row.update(city_median=round(med, 2), city_mean=round(mu, 2), city_sd=round(sd, 2),
                   hot_threshold=round(mu + C.HOT_Z * sd, 2))
        if held_out:
            held = {"lst": lst, "anom": a, "hot": hot & city30, "meta": row}
            rows.append({**row, "used": False, "reason": "held out for validation"})
            continue
        rows.append({**row, "used": True, "reason": ""})
        i = years.index(meta["year"])
        ok = ~np.isnan(lst)
        lst_sum[i][ok] += lst[ok]
        lst_n[i] += ok
        if meta["year"] in C.RECENT_YEARS:
            rec_anom_sum[ok] += a[ok]
            rec_n += ok
            rec_hot += hot
        anom90.append(grid.block_mean(a, f, min_valid=5))

    scenes = pd.DataFrame(rows)
    used = scenes[scenes["used"]].reset_index(drop=True)
    C.OUT_DIR.mkdir(exist_ok=True)
    scenes.to_csv(C.OUT_DIR / "scenes.csv", index=False)

    with np.errstate(invalid="ignore", divide="ignore"):
        lst_mean = np.where(lst_n > 0, lst_sum / lst_n, np.nan).astype("float32")
        rec_anom = np.where(rec_n > 0, rec_anom_sum / rec_n, np.nan).astype("float32")
        persistence = np.where(rec_n > 0, rec_hot / rec_n, np.nan).astype("float32")
    rec_anom[rec_n < 3] = np.nan
    persistence[rec_n < C.PERSIST_MIN_OBS] = np.nan

    for y in C.MAP_YEARS:
        i = years.index(y)
        write_tif(C.OUT_DIR / f"lst_summer_{y}.tif", lst_mean[i], C.RES_LANDSAT,
                  desc=f"Mean land surface temperature (deg C), summer {y}, {int(used['year'].eq(y).sum())} scenes")
    rec_label = f"{min(C.RECENT_YEARS)}-{max(C.RECENT_YEARS)}"
    write_tif(C.OUT_DIR / "lst_anomaly_recent.tif", rec_anom, C.RES_LANDSAT,
              desc=f"Mean LST anomaly vs city median (deg C), summers {rec_label}")
    write_tif(C.OUT_DIR / "hotspot_persistence.tif", persistence, C.RES_LANDSAT,
              desc=f"Share of clear scenes {rec_label} in which the pixel was a hotspot (LST >= mean + 1 SD)")
    write_tif(C.OUT_DIR / "lst_obs_count.tif", rec_n.astype("float32"), C.RES_LANDSAT,
              desc=f"Number of clear scenes per pixel, summers {rec_label}")

    A = np.stack(anom90)  # (scenes, 90 m rows, 90 m cols)
    yrs = used["year"].to_numpy()
    anom_years = np.full((len(years), *A.shape[1:]), np.nan, "float32")
    for i, y in enumerate(years):
        if (yrs == y).any():
            with np.errstate(invalid="ignore"):
                anom_years[i] = np.nanmean(A[yrs == y], axis=0)
    C.DERIVED_DIR.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        C.DERIVED_DIR / "lst.npz",
        anom90=A, dates=used["date"].to_numpy().astype("U10"), years=yrs.astype("int16"), anom_years=anom_years,
        lst_mean30=lst_mean, rec_anom30=rec_anom, persistence30=persistence, rec_n30=rec_n,
    )
    if held is not None:
        np.savez_compressed(C.DERIVED_DIR / "held_out.npz", lst=held["lst"], anom=held["anom"], hot=held["hot"])
        write_tif(C.OUT_DIR / f"lst_heldout_{C.HELD_OUT_DATE}.tif", held["lst"], C.RES_LANDSAT,
                  desc=f"LST (deg C) on {C.HELD_OUT_DATE}, never used for fitting")
    summary = {
        "scenes_total": len(scenes),
        "scenes_used": len(used),
        "scenes_per_year": used.groupby("year").size().to_dict(),
        "held_out_found": held is not None,
    }
    print(f"LST: {summary['scenes_used']} of {summary['scenes_total']} scenes used; held-out found: {summary['held_out_found']}")
    return summary


def load() -> dict:
    z = np.load(C.DERIVED_DIR / "lst.npz", allow_pickle=False)
    return {k: z[k] for k in z.files}
