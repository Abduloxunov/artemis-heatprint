"""Validation of the natural-experiment model and the mandatory layers.

1. Back-test: every converted site is predicted by a model fitted without it (5-fold spatial
   blocks, sites and a 600 m ring around them removed from training), then compared with the
   difference-in-differences the satellite measured. Baselines: zero change, and a snapshot model
   (gradient boosting on 2024-2026 land cover -> LST, the way existing what-if simulators work).
2. Placebos: a pre-period test (2014-15 vs 2016-17, before any conversion) and fake treatment.
3. Held-out scene 2026-07-20: map agreement and hotspot precision / recall on an unseen day.
4. Benchmark zones from OpenStreetMap (docs/benchmark_zones.geojson, built by src/benchmarks.py).
"""
from __future__ import annotations

import json

import geopandas as gpd
import lightgbm as lgb
import numpy as np
import pandas as pd
from pyproj import Transformer
from scipy import ndimage
from sklearn.model_selection import GroupKFold

from . import config as C
from . import experiments as E
from . import grid, hotspots, lst

DOCS = C.ROOT / "docs"


def metrics(obs, pred, w=None) -> dict:
    obs, pred = np.asarray(obs, float), np.asarray(pred, float)
    w = np.ones_like(obs) if w is None else np.asarray(w, float)
    err = pred - obs
    r = np.corrcoef(obs, pred)[0, 1] if np.std(pred) > 0 else np.nan
    return {"rmse_c": round(float(np.sqrt(np.average(err**2, weights=w))), 3),
            "mae_c": round(float(np.average(np.abs(err), weights=w)), 3),
            "bias_c": round(float(np.average(err, weights=w)), 3),
            "r": round(float(r), 3) if np.isfinite(r) else None,
            "sign_ok_pct": round(float(100 * np.average(np.sign(pred) == np.sign(obs), weights=w)), 1)}


def sites(D: E.Data) -> tuple[np.ndarray, pd.DataFrame]:
    """Connected patches of converted cells (>= 50 % of the cell changed class)."""
    off = D.T.copy()
    for k in range(len(E.NAMES)):
        off[k, k] = 0
    flat = off.reshape(len(E.NAMES) ** 2, *D.dA.shape)
    best = flat.argmax(axis=0)
    conv = (flat.max(axis=0) >= C.TREATED_MIN_FRAC) & D.ok
    lab, n = ndimage.label(conv, structure=np.ones((3, 3)))
    rows = []
    xx, yy = grid.cell_centers(C.RES_CELL)
    tr = Transformer.from_crs(C.CRS, "EPSG:4326", always_xy=True)
    for s in range(1, n + 1):
        m = lab == s
        o, d = np.unravel_index(np.bincount(best[m], minlength=flat.shape[0]).argmax(), (len(E.NAMES),) * 2)
        lon, lat = tr.transform(xx[m].mean(), yy[m].mean())
        rows.append({"site_id": s, "transition": f"{E.NAMES[o]}->{E.NAMES[d]}", "from": E.NAMES[o],
                     "n_cells": int(m.sum()), "area_ha": round(m.sum() * E.CELL_HA, 1),
                     "block": int(np.bincount(D.block[m]).argmax()), "lon": round(lon, 5), "lat": round(lat, 5)})
    return lab, pd.DataFrame(rows)


def observed_effect(D: E.Data, lab: np.ndarray, S: pd.DataFrame, rng) -> pd.Series:
    """Site DiD: mean over its cells of (change - change of 5 matched far, stable cells of the origin class)."""
    out = {}
    dA = D.dA.ravel()
    for o, grp in S.groupby("from"):
        ko = E.NAMES.index(o)
        pool = D.ok & (D.T[ko, ko] >= C.CONTROL_MIN_STABLE) & (D.dist_change >= C.CONTROL_MIN_DIST_M)
        if pool.sum() < 50:
            continue
        treated = np.isin(lab, grp["site_id"].to_numpy())
        ti, cj = E.match_controls(D, treated, pool)
        eff = dA[ti] - dA[cj].mean(axis=1)
        sid = lab.ravel()[ti]
        out.update(pd.Series(eff).groupby(sid).mean().to_dict())
    return pd.Series(out)


def snapshot_model(D: E.Data, train: np.ndarray, with_ndvi: bool):
    """Cross-sectional model of the 2024-2026 anomaly from 2023 land-cover shares and location
    (+ summer NDVI if with_ndvi). Predicts a change as f(after) - f(before)."""
    def feats(S, ndvi):
        cols = [S[k].ravel() for k in range(len(E.NAMES))] + [D.dist_center.ravel()]
        return np.column_stack(cols + ([np.nan_to_num(ndvi.ravel())] if with_ndvi else []))

    m = train.ravel() & np.isfinite(D.A1.ravel())
    gbm = lgb.LGBMRegressor(n_estimators=300, learning_rate=0.05, num_leaves=31, min_child_samples=50,
                            random_state=C.SEED, verbose=-1).fit(feats(D.S[-1], D.ndvi1)[m], D.A1.ravel()[m])
    return lambda S, ndvi: gbm.predict(feats(S, ndvi))


def backtest(D: E.Data, rng) -> tuple[pd.DataFrame, dict]:
    lab, S = sites(D)
    S = S[S["from"].isin(["crops", "grass", "bare", "built", "water", "trees"])]
    obs = observed_effect(D, lab, S, rng)
    S = S[S["site_id"].isin(obs.index)].copy()
    S["observed_c"] = S["site_id"].map(obs)
    S["fold"] = -1
    pred, snap, price_only, snap2 = {}, {}, {}, {}
    for f, (_, te) in enumerate(GroupKFold(n_splits=5).split(S, groups=S["block"])):
        test_ids = S.iloc[te]["site_id"].to_numpy()
        test = np.isin(lab, test_ids)
        near = ndimage.distance_transform_edt(~test) * C.RES_CELL <= C.CONTROL_MIN_DIST_M
        M = E.estimate(D, rng, exclude=near, n_boot=C.N_DRAWS)
        P0 = E.onsite(D, M["p"]).ravel()
        P = P0 + E.greenery_adjust(D, M).ravel()
        f1, f2 = snapshot_model(D, ~near, False), snapshot_model(D, ~near, True)
        Psnap = f1(D.S[-1], D.ndvi1) - f1(D.S[0], D.ndvi0)
        Psnap2 = f2(D.S[-1], D.ndvi1) - f2(D.S[0], D.ndvi0)
        for s in test_ids:
            m = (lab == s).ravel()
            pred[s], snap[s], price_only[s] = float(P[m].mean()), float(Psnap[m].mean()), float(P0[m].mean())
            snap2[s] = float(Psnap2[m].mean())
        S.loc[S["site_id"].isin(test_ids), "fold"] = f
    S["predicted_c"] = S["site_id"].map(pred).round(3)
    S["snapshot_c"] = S["site_id"].map(snap).round(3)
    S["price_only_c"] = S["site_id"].map(price_only).round(3)
    S["snapshot_ndvi_c"] = S["site_id"].map(snap2).round(3)
    S["observed_c"] = S["observed_c"].round(3)
    rows = []
    for name, col in (("HeatPrint (natural experiments)", "predicted_c"), ("HeatPrint, class prices only", "price_only_c"),
                      ("Snapshot model, land cover (existing simulators)", "snapshot_c"),
                      ("Snapshot model, land cover + NDVI", "snapshot_ndvi_c")):
        rows.append({"test": "back-test, all sites", "model": name, **metrics(S["observed_c"], S[col], S["n_cells"]), "n": len(S)})
    rows.append({"test": "back-test, all sites", "model": "Zero change", **metrics(S["observed_c"], np.zeros(len(S)), S["n_cells"]), "n": len(S)})
    big = S[S["n_cells"] >= 5]
    for name, col in (("HeatPrint (natural experiments)", "predicted_c"), ("Snapshot model, land cover (existing simulators)", "snapshot_c"),
                      ("Snapshot model, land cover + NDVI", "snapshot_ndvi_c")):
        rows.append({"test": "back-test, sites >= 4 ha", "model": name, **metrics(big["observed_c"], big[col], big["n_cells"]), "n": len(big)})
    rows.append({"test": "back-test, sites >= 4 ha", "model": "Zero change", **metrics(big["observed_c"], np.zeros(len(big)), big["n_cells"]), "n": len(big)})
    return S, rows


def greenery_consistency(D: E.Data, rng) -> list[dict]:
    """Two independent estimates of the NDVI effect: eta from unchanged cells, and the slope of the
    treated cells' DiD residual on their extra greening. Agreement supports the receipt's canopy line."""
    M = E.estimate(D, rng, n_boot=C.N_DRAWS)
    H = E.onsite(D, M["p"]).ravel()
    implied = sum(D.dS_rc[i] * M["ndvi"][r] for i, r in enumerate(E.RC)).ravel()
    dev = np.nan_to_num((D.ndvi1 - D.ndvi0).ravel()) - implied
    ti = np.concatenate([r["_ti"] for r in M["res"].values()])
    eff = np.concatenate([r["_eff"] for r in M["res"].values()])
    slope = float(np.linalg.lstsq(dev[ti][:, None], eff - H[ti], rcond=None)[0][0])
    return [{"test": "consistency: degrees C per +1 NDVI, unchanged cells (eta) vs converted cells", "model": "two estimates",
             "effect_c": round(M["eta"], 2), "ci_low": round(float(np.percentile(M["eta_draws"], 2.5)), 2),
             "ci_high": round(float(np.percentile(M["eta_draws"], 97.5)), 2), "note": f"converted cells: {slope:.2f}",
             "n": int(len(ti))}]


def placebos(D: E.Data, rng) -> list[dict]:
    rows = []
    # 1) pre-trend: 2014-2015 vs 2016-2017 for cropland -> built cells whose buildings first appear in
    #    2021-2023, i.e. >= 4 years after 2017 (the event study shows warming starts ~4 years earlier
    #    with land clearing, so earlier conversions are not a clean pre-period)
    A, yrs = D.L["anom90"], D.L["years"]
    with np.errstate(invalid="ignore"):
        a0 = np.nanmean(A[np.isin(yrs, (2014, 2015))], axis=0)
        a1 = np.nanmean(A[np.isin(yrs, (2016, 2017))], axis=0)
    kc, kb = E.NAMES.index("crops"), E.NAMES.index("built")
    cand = np.flatnonzero((D.ok & (D.T[kc, kb] >= C.TREATED_MIN_FRAC)).ravel())
    late = np.zeros(D.dA.size, bool)
    late[cand[E.conversion_year(D, "built", cand) >= 2021]] = True
    saved = D.dA, D.ok
    D.dA, D.ok = a1 - a0, saved[1] & np.isfinite(a1 - a0)
    r = E.did(D, "crops", "built", rng, treated=late.reshape(D.dA.shape) & D.ok)
    D.dA, D.ok = saved
    if r:
        rows.append({"test": "placebo: cropland -> built cells built 2021-23, 2014-15 vs 2016-17 (pre-trend)",
                     "model": "DiD", "effect_c": r["effect_c"], "ci_low": r["ci_low"], "ci_high": r["ci_high"],
                     "n": r["n_cells"]})
    # 2) fake treatment: random far, stable cropland cells labelled as converted
    for o in ("crops", "built"):
        ko = E.NAMES.index(o)
        pool = D.ok & (D.T[ko, ko] >= C.CONTROL_MIN_STABLE) & (D.dist_change >= C.CONTROL_MIN_DIST_M)
        idx = np.flatnonzero(pool.ravel())
        fake = np.zeros(pool.size, bool)
        fake[rng.choice(idx, min(1000, len(idx) // 3), replace=False)] = True
        fake = fake.reshape(pool.shape)
        ti, cj = E.match_controls(D, fake, pool & ~fake)
        eff = D.dA.ravel()[ti] - D.dA.ravel()[cj].mean(axis=1)
        lo, hi = np.percentile(E.block_boot(eff, D.block.ravel()[ti], 300, rng), [2.5, 97.5])
        rows.append({"test": f"placebo: random stable {o} cells as fake treatment", "model": "DiD",
                     "effect_c": round(float(eff.mean()), 3), "ci_low": round(float(lo), 3), "ci_high": round(float(hi), 3),
                     "n": len(ti)})
    return rows


def held_out() -> list[dict]:
    p = C.DERIVED_DIR / "held_out.npz"
    if not p.exists():
        return [{"test": "held-out scene", "model": "-", "note": f"{C.HELD_OUT_DATE} not available"}]
    z = np.load(p)
    L, H = lst.load(), hotspots.load()
    city = grid.city_mask(C.RES_LANDSAT)
    a, m = z["anom"], L["rec_anom30"]
    ok = city & np.isfinite(a) & np.isfinite(m)
    r = float(np.corrcoef(a[ok], m[ok])[0, 1])
    hot_day, pers = z["hot"] & ok, H["hot30"] & ok
    precision = float((pers & hot_day).sum() / max(pers.sum(), 1))
    recall = float((pers & hot_day).sum() / max(hot_day.sum(), 1))
    base = float(hot_day.sum() / ok.sum())
    return [
        {"test": f"held-out scene {C.HELD_OUT_DATE}: recent mean anomaly vs that day's anomaly (30 m)", "model": "map",
         "r": round(r, 3), "n": int(ok.sum())},
        {"test": f"held-out scene {C.HELD_OUT_DATE}: persistent hotspots vs that day's hotspots", "model": "hotspots",
         "precision": round(precision, 3), "recall": round(recall, 3), "base_rate": round(base, 3), "n": int(ok.sum())},
    ]


def zone_stats(gdf: gpd.GeoDataFrame, a30: np.ndarray) -> tuple[list[float], list[int]]:
    """Mean of a 30 m layer over the pixels whose centre lies in each zone (edges not mixed in)."""
    from rasterio import features

    g = gdf.to_crs(C.CRS)
    lab = features.rasterize(((geom, i + 1) for i, geom in enumerate(g.geometry)), out_shape=a30.shape,
                             transform=grid.geobox(C.RES_LANDSAT).transform, fill=0, all_touched=False)
    means, counts = [], []
    for i in range(len(g)):
        v = a30[lab == i + 1]
        v = v[np.isfinite(v)]
        means.append(float(v.mean()) if len(v) else np.nan)
        counts.append(int(len(v)))
    return means, counts


def benchmarks() -> list[dict]:
    """OSM zones expected hot (industry, rail yards, car parks, markets) or cool (parks, forest,
    water), chosen by src/benchmarks.py from tags and area only. Compares the 2022-2026 anomaly."""
    p = DOCS / "benchmark_zones.geojson"
    if not p.exists():
        return [{"test": "benchmark zones", "model": "-", "note": "docs/benchmark_zones.geojson not provided"}]
    z = gpd.read_file(p)
    kind = z["expected"] if "expected" in z else z["type"]
    z["anomaly_c"], z["pixels"] = zone_stats(z, lst.load()["rec_anom30"])
    z["anomaly_c"] = z["anomaly_c"].round(2)
    # as expected: hot zones warmer than the city median (anomaly > 0), cool zones cooler
    z["as_expected"] = np.where(kind == "hot", z["anomaly_c"] > 0, z["anomaly_c"] < 0).astype(int)
    z.drop(columns="geometry").to_csv(C.OUT_DIR / "benchmark_zones.csv", index=False)
    hot, cool = z.loc[kind == "hot", "anomaly_c"].dropna(), z.loc[kind == "cool", "anomaly_c"].dropna()
    pairs = float((hot.to_numpy()[:, None] > cool.to_numpy()[None, :]).mean()) if len(hot) and len(cool) else np.nan
    miss = z[z["as_expected"] == 0]
    note = "; ".join(f"{r.zone_id} {r['name']} ({r.anomaly_c:+.1f})" for _, r in miss.iterrows()) or "none"
    return [{"test": "benchmark zones: OSM hot vs cool places, mean 2022-2026 anomaly", "model": "map",
             "hot_mean_c": round(float(hot.mean()), 2), "cool_mean_c": round(float(cool.mean()), 2),
             "pairs_ordered_pct": round(100 * pairs, 1), "as_expected_pct": round(100 * float(z["as_expected"].mean()), 1),
             "passed": int(hot.min() > cool.max()), "note": f"not as expected: {note}", "n": len(z)}]


def run() -> dict:
    rng = np.random.default_rng(C.SEED)
    D = E.Data()
    S, bt = backtest(D, rng)
    S.to_csv(C.OUT_DIR / "validation_sites.csv", index=False)
    rows = bt + placebos(D, rng) + greenery_consistency(D, rng) + held_out() + benchmarks()
    val = pd.DataFrame(rows)
    val.to_csv(C.OUT_DIR / "validation.csv", index=False)
    print(val.to_string(index=False))
    hp = val[(val["test"] == "back-test, all sites") & (val["model"].str.startswith("HeatPrint"))].iloc[0]
    sn = val[(val["test"] == "back-test, all sites") & (val["model"].str.startswith("Snapshot model, land cover + NDVI"))].iloc[0]
    out = {"backtest_sites": int(hp["n"]), "backtest_rmse_c": hp["rmse_c"], "backtest_r": hp["r"],
           "snapshot_rmse_c": sn["rmse_c"], "snapshot_r": sn["r"]}
    bz = val[val["test"].str.startswith("benchmark zones:")]
    if len(bz):
        b = bz.iloc[0]
        out.update({"benchmark_zones": int(b["n"]), "benchmark_hot_mean_c": b["hot_mean_c"],
                    "benchmark_cool_mean_c": b["cool_mean_c"], "benchmark_as_expected_pct": b["as_expected_pct"],
                    "benchmark_pairs_ordered_pct": b["pairs_ordered_pct"]})
    return out
