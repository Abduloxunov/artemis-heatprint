"""What explains the recent LST anomaly? Seven factors on the 90 m cells.

Correlation (Spearman), OLS on standardised factors with spatial-block bootstrap CIs, and
gradient boosting (LightGBM) with TreeSHAP contributions. Both models are scored with 5-fold
spatial-block cross-validation (2 km blocks), so neighbouring cells never sit on both sides.
"""
from __future__ import annotations

import lightgbm as lgb
import numpy as np
import pandas as pd
from scipy import stats
from sklearn.model_selection import GroupKFold

from . import config as C
from . import grid, indices, landcover, lst
from .districts import CELL_HA, population

RAW = C.DATA_DIR / "raw"
# name: (label, unit for the per-unit slope, size of that unit)
FEATURES = {
    "ndvi": ("Vegetation, summer NDVI", "per +0.1 NDVI", 0.1),
    "built_pct": ("Built-up share, IO LULC 2023 (%)", "per +10 % built", 10.0),
    "albedo": ("Surface albedo (Liang 2001)", "per +0.05 albedo", 0.05),
    "water_dist_km": ("Distance to open water (km)", "per +1 km", 1.0),
    "elevation_m": ("Elevation, Copernicus DEM (m)", "per +10 m", 10.0),
    "pop_density": ("Residents per ha, WorldPop 2025", "per +100 residents/ha", 100.0),
    "dist_center_km": ("Distance to the city centre (km)", "per +1 km", 1.0),
}
LGB_PARAMS = dict(n_estimators=400, learning_rate=0.05, num_leaves=31, min_child_samples=50,
                  subsample=0.8, subsample_freq=1, colsample_bytree=0.8, random_state=C.SEED, verbose=-1)


def feature_grids() -> dict[str, np.ndarray]:
    I, LC = indices.load(), landcover.load()
    names = list(LC["names"])
    dem = np.load(RAW / "dem.npz")["dem"]
    return {
        "ndvi": I["ndvi_recent90"],
        "built_pct": 100 * LC["shares"][-1][names.index("built")],
        "albedo": I["albedo_recent90"],
        "water_dist_km": LC["water_dist90"] / 1000,
        "elevation_m": grid.block_mean(dem, C.RES_CELL // C.RES_LANDSAT),
        "pop_density": population() / CELL_HA,
        "dist_center_km": grid.dist_to_center(C.RES_CELL) / 1000,
    }


def dataset() -> tuple[pd.DataFrame, np.ndarray]:
    y = grid.block_mean(lst.load()["rec_anom30"], C.RES_CELL // C.RES_LANDSAT, min_valid=5)
    X = feature_grids()
    ok = grid.city_mask(C.RES_CELL) & np.isfinite(y)
    for v in X.values():
        ok &= np.isfinite(v)
    df = pd.DataFrame({k: v[ok] for k, v in X.items()})
    df["anomaly_c"] = y[ok]
    df["block"] = grid.block_ids(C.RES_CELL)[ok]
    return df, ok


def ols(X: np.ndarray, y: np.ndarray) -> np.ndarray:
    A = np.column_stack([np.ones(len(X)), X])
    return np.linalg.lstsq(A, y, rcond=None)[0]


def run() -> dict:
    df, _ = dataset()
    names = list(FEATURES)
    X, y, g = df[names].to_numpy(), df["anomaly_c"].to_numpy(), df["block"].to_numpy()
    mu, sd = X.mean(axis=0), X.std(axis=0)
    Z = (X - mu) / sd
    beta = ols(Z, y)[1:]

    rng = np.random.default_rng(C.SEED)
    blocks = np.unique(g)
    rows_of = {b: np.flatnonzero(g == b) for b in blocks}
    boot = np.empty((C.N_BOOT, len(names)))
    for i in range(C.N_BOOT):
        take = np.concatenate([rows_of[b] for b in rng.choice(blocks, len(blocks))])
        boot[i] = ols(Z[take], y[take])[1:]
    lo, hi = np.percentile(boot, [2.5, 97.5], axis=0)
    vif = np.diag(np.linalg.inv(np.corrcoef(Z, rowvar=False)))

    # spatial-block cross-validation
    pred_ols, pred_gbm = np.empty_like(y), np.empty_like(y)
    for tr, te in GroupKFold(n_splits=5).split(Z, y, g):
        b = ols(Z[tr], y[tr])
        pred_ols[te] = b[0] + Z[te] @ b[1:]
        pred_gbm[te] = lgb.LGBMRegressor(**LGB_PARAMS).fit(X[tr], y[tr]).predict(X[te])

    def score(p):
        return 1 - np.sum((y - p) ** 2) / np.sum((y - y.mean()) ** 2), float(np.sqrt(np.mean((y - p) ** 2)))

    gbm = lgb.LGBMRegressor(**LGB_PARAMS).fit(X, y)
    sample = rng.choice(len(X), min(20000, len(X)), replace=False)
    contrib = gbm.predict(X[sample], pred_contrib=True)[:, :-1]
    shap_abs = np.abs(contrib).mean(axis=0)
    shap_dir = [np.sign(stats.spearmanr(X[sample, j], contrib[:, j])[0]) for j in range(len(names))]

    rows = []
    for j, n in enumerate(names):
        label, unit, size = FEATURES[n]
        rows.append({
            "factor": n, "label": label,
            "spearman_rho": round(float(stats.spearmanr(X[:, j], y)[0]), 3),
            "ols_c_per_sd": round(beta[j], 3), "ols_ci_low": round(lo[j], 3), "ols_ci_high": round(hi[j], 3),
            "ols_c_per_unit": round(beta[j] / sd[j] * size, 3), "unit": unit,
            "vif": round(float(vif[j]), 2),
            "shap_mean_abs_c": round(float(shap_abs[j]), 3),
            "shap_direction": {1.0: "warmer as it rises", -1.0: "cooler as it rises"}.get(float(shap_dir[j]), "mixed"),
        })
    fac = pd.DataFrame(rows).sort_values("shap_mean_abs_c", ascending=False)
    fac.to_csv(C.OUT_DIR / "factors.csv", index=False)
    r2o, rmo = score(pred_ols)
    r2g, rmg = score(pred_gbm)
    pd.DataFrame([
        {"model": "OLS, 7 standardised factors", "cv_r2": round(r2o, 3), "cv_rmse_c": round(rmo, 3)},
        {"model": "LightGBM, same factors", "cv_r2": round(r2g, 3), "cv_rmse_c": round(rmg, 3)},
    ]).assign(n_cells=len(y), cv="5-fold spatial blocks, 2 km").to_csv(C.OUT_DIR / "factor_models.csv", index=False)
    summary = {"cells": len(y), "ols_cv_r2": round(r2o, 3), "gbm_cv_r2": round(r2g, 3),
               "top_factor": fac.iloc[0]["factor"]}
    print("Factors:", summary)
    return summary
