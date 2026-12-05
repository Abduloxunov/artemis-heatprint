"""Natural experiments: what did each land-cover change of 2018-2022 do to summer LST?

Before = mean anomaly of summers 2014-2017, after = 2024-2026 (90 m cells). A cell is treated for
o -> d when >= 50 % of it was class o in 2017 and 2018 and class d in 2022 and 2023. Controls
are >= 90 % stable class o and >= 600 m from any change, matched 5-NN on the before anomaly and
the distance to the centre. Effect = difference-in-differences, 2 km block-bootstrap CI.

Receipt model (docs/specs/receipt-engine.md), five receipt classes, prices per full 90 m cell
relative to irrigated green (cropland, lawns):
- built and water: measured, from the cropland -> built / water experiments;
- trees and dry open land: eta (effect of NDVI inside unchanged cells) x the NDVI gap between
  that cover and irrigated green;
- spillover: measured warming of unchanged cells by distance to new built-up land, relative to
  matched unchanged cells >= 1 km away; the receipt scales it by the project's on-site change.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import ndimage
from sklearn.neighbors import NearestNeighbors

from . import config as C
from . import grid, indices, landcover, lst

NAMES = landcover.NAMES  # IO LULC classes used here
RC = ("built", "trees", "irrigated", "dry", "water")  # receipt classes
TO_RC = {"water": "water", "trees": "trees", "crops": "irrigated", "built": "built", "bare": "dry", "grass": "dry"}
CELL_HA = C.RES_CELL**2 / 1e4
MIN_TREATED = 20  # cells (16 ha) for a transition to enter the price list
CHANGED_MIN = 0.25  # a cell counts as changed (for the control distance rule)
TREE_NDVI_FALLBACK = 0.6


def period_means(L: dict, before=C.BEFORE_YEARS, after=C.AFTER_YEARS) -> tuple[np.ndarray, np.ndarray]:
    A, yrs = L["anom90"], L["years"]

    def mean(sel):
        sub = A[sel]
        n = np.isfinite(sub).sum(axis=0)
        with np.errstate(invalid="ignore"):
            m = np.nanmean(sub, axis=0)
        m[n < 3] = np.nan
        return m.astype("float32")

    return mean(np.isin(yrs, before)), mean(np.isin(yrs, after))


def net_change(T: np.ndarray) -> np.ndarray:
    """dS[k] = share of the cell that became k minus share that stopped being k (stable pixels)."""
    return T.sum(axis=0) - T.sum(axis=1)


def block_boot(values: np.ndarray, blocks: np.ndarray, n: int, rng) -> np.ndarray:
    """Means of n spatial-block bootstrap resamples."""
    ub = np.unique(blocks)
    idx = {b: np.flatnonzero(blocks == b) for b in ub}
    return np.array([values[np.concatenate([idx[b] for b in rng.choice(ub, len(ub))])].mean() for _ in range(n)])


class Data:
    """Everything the experiments need, on the 90 m grid."""

    def __init__(self):
        L, LC, I = lst.load(), landcover.load(), indices.load()
        self.L, self.LC = L, LC
        self.A0, self.A1 = period_means(L)
        self.dA = self.A1 - self.A0
        self.T, self.S, self.stable = LC["trans"], LC["shares"], LC["stable"]
        self.dS = net_change(self.T)
        self.conv = self.T.sum(axis=(0, 1)) - np.trace(self.T)  # share of stable pixels that changed class
        changed = (self.conv >= CHANGED_MIN) | ((1 - self.stable) >= 0.5)
        self.dist_change = ndimage.distance_transform_edt(~changed) * C.RES_CELL
        self.dist_center = grid.dist_to_center(C.RES_CELL) / 1000
        self.block = grid.block_ids(C.RES_CELL)
        self.ok = np.isfinite(self.A0) & np.isfinite(self.A1)
        yi0 = [list(C.YEARS).index(y) for y in C.BEFORE_YEARS]
        yi1 = [list(C.YEARS).index(y) for y in C.AFTER_YEARS]
        with np.errstate(invalid="ignore"):
            self.ndvi0 = np.nanmean(I["ndvi90"][yi0], axis=0)
            self.ndvi1 = np.nanmean(I["ndvi90"][yi1], axis=0)
        self.ndvi_recent = I["ndvi_recent90"]
        self.dS_rc = np.stack([sum(self.dS[NAMES.index(k)] for k in NAMES if TO_RC[k] == r) for r in RC])

    def k(self, name: str) -> int:
        return NAMES.index(name)


def match_controls(D: Data, treated: np.ndarray, pool: np.ndarray, k: int = C.MATCH_K):
    """Flat indices of the k nearest controls of each treated cell, on the before anomaly and the
    distance to the centre (both standardised by the pool)."""
    f = np.column_stack([D.A0.ravel(), D.dist_center.ravel()])
    ti, ci = np.flatnonzero(treated.ravel()), np.flatnonzero(pool.ravel())
    mu, sd = f[ci].mean(axis=0), f[ci].std(axis=0)
    nn = NearestNeighbors(n_neighbors=min(k, len(ci))).fit((f[ci] - mu) / sd)
    _, j = nn.kneighbors((f[ti] - mu) / sd)
    return ti, ci[j]


def control_pool(D: Data, o: str, exclude=None) -> np.ndarray:
    ko = D.k(o)
    pool = D.ok & (D.T[ko, ko] >= C.CONTROL_MIN_STABLE) & (D.dist_change >= C.CONTROL_MIN_DIST_M)
    return pool if exclude is None else pool & ~exclude


def conversion_year(D: Data, d: str, cells: np.ndarray) -> np.ndarray:
    """First land-cover year (2018-2023) in which class d covers >= 50 % of each cell (-1 if none)."""
    lu = list(C.LULC_YEARS)
    Sd = D.S[:, D.k(d)].reshape(len(lu), -1)[:, cells]
    out = np.full(len(cells), -1)
    for t in range(1, len(lu)):
        out[(out < 0) & (Sd[t] >= 0.5) & (Sd[t - 1] < 0.5)] = lu[t]
    return out


def did(D: Data, o: str, d: str, rng, exclude=None, n_boot: int = C.N_BOOT, treated=None) -> dict | None:
    io_, id_ = D.k(o), D.k(d)
    if treated is None:
        treated = D.ok & (D.T[io_, id_] >= C.TREATED_MIN_FRAC)
    if exclude is not None:
        treated &= ~exclude
    pool = control_pool(D, o, exclude)
    if treated.sum() < MIN_TREATED or pool.sum() < 50:
        return None
    ti, cj = match_controls(D, treated, pool)
    dA = D.dA.ravel()
    eff = dA[ti] - dA[cj].mean(axis=1)
    share = float(D.T[io_, id_].ravel()[ti].mean())
    boots = block_boot(eff, D.block.ravel()[ti], n_boot, rng)
    lo, hi = np.percentile(boots, [2.5, 97.5])
    all_stable = np.flatnonzero((D.ok & (D.T[io_, io_] >= C.CONTROL_MIN_STABLE)).ravel())
    return {
        "transition": f"{o}->{d}", "from": o, "to": d,
        "effect_c": round(float(eff.mean()), 3), "ci_low": round(float(lo), 3), "ci_high": round(float(hi), 3),
        "naive_c": round(float(dA[ti].mean() - dA[all_stable].mean()), 3),
        "mean_share_converted": round(share, 3),
        "per_full_cell_c": round(float(eff.mean()) / share, 3),
        "n_cells": int(len(ti)), "area_ha": round(float(D.T[io_, id_].ravel()[ti].sum() * CELL_HA), 1),
        "n_blocks": int(len(np.unique(D.block.ravel()[ti]))), "n_control_pool": int(pool.sum()),
        "_ti": ti, "_cj": cj, "_eff": eff, "_draws": boots[: C.N_DRAWS] / share,
    }


def fit_eta(D: Data, rng, exclude=None, n_draws: int = C.N_DRAWS):
    """Degrees C per +1 NDVI inside an unchanged class (cells >= 90 % stable, < 5 % converted)."""
    dN = D.ndvi1 - D.ndvi0
    sel = D.ok & (D.stable >= 0.9) & (D.conv < 0.05) & np.isfinite(dN)
    if exclude is not None:
        sel &= ~exclude
    r = np.flatnonzero(sel.ravel())
    X = np.column_stack([np.ones(len(r)), dN.ravel()[r], D.A0.ravel()[r], D.dist_center.ravel()[r]])
    y = D.dA.ravel()[r]
    b = np.linalg.lstsq(X, y, rcond=None)[0]
    blocks = D.block.ravel()[r]
    ub = np.unique(blocks)
    by = {k: np.flatnonzero(blocks == k) for k in ub}
    draws = []
    for _ in range(n_draws):
        t = np.concatenate([by[k] for k in rng.choice(ub, len(ub))])
        draws.append(np.linalg.lstsq(X[t], y[t], rcond=None)[0][1])
    return float(b[1]), np.array(draws), int(len(r))


def class_ndvi(D: Data) -> dict:
    """Typical summer NDVI (2022-2026) of cells covered >= 90 % by one receipt class."""
    S23 = D.S[-1]
    out = {}
    for r in RC:
        share = sum(S23[D.k(k)] for k in NAMES if TO_RC[k] == r)
        m = (share >= 0.9) & np.isfinite(D.ndvi_recent)
        out[r] = float(np.nanmedian(D.ndvi_recent[m])) if m.sum() >= 20 else None
    if out["trees"] is None:
        out["trees"] = TREE_NDVI_FALLBACK
    return out


def prices(res: dict, eta: float, eta_draws: np.ndarray, ndvi: dict) -> tuple[dict, np.ndarray, dict]:
    """Price per full cell (degrees C) of each receipt class relative to irrigated green."""
    n = C.N_DRAWS
    p, draws, source = {"irrigated": 0.0}, {"irrigated": np.zeros(n)}, {"irrigated": "reference"}
    for r, tr in (("built", "crops->built"), ("water", "crops->water")):
        if tr in res:
            p[r], draws[r], source[r] = res[tr]["per_full_cell_c"], res[tr]["_draws"][:n], f"measured: {tr}"
    for r in ("trees", "dry"):
        gap = ndvi[r] - ndvi["irrigated"]
        p[r], draws[r], source[r] = eta * gap, eta_draws[:n] * gap, f"NDVI model: eta x (NDVI {r} - NDVI irrigated)"
    for r in RC:  # a class without evidence costs nothing rather than a guess
        if r not in p:
            p[r], draws[r], source[r] = 0.0, np.zeros(n), "no evidence"
    return p, np.column_stack([draws[r] for r in RC]), source


def onsite(D: Data, p: dict) -> np.ndarray:
    """Price-based on-site change implied by each cell's observed net class change."""
    return sum(p[r] * D.dS_rc[i] for i, r in enumerate(RC))


def greenery_adjust(D: Data, M: dict) -> np.ndarray:
    """How much greener or greyer each changed cell became than its class change implies, priced
    with eta. In the receipt this is the canopy the user plans; in the back-test it is the
    greenery that was actually built (measured NDVI, independent of the thermal band)."""
    implied = sum(D.dS_rc[i] * M["ndvi"][r] for i, r in enumerate(RC))
    dN = np.nan_to_num(D.ndvi1 - D.ndvi0)
    return np.where(D.conv >= 0.05, M["eta"] * (dN - implied), 0.0)


def spillover(D: Data, rng) -> pd.DataFrame:
    """Unchanged cells by distance to new built-up land vs matched unchanged cells >= 1 km away."""
    kb = D.k("built")
    newbuilt = D.T[:, kb].sum(axis=0) - D.T[kb, kb] >= C.TREATED_MIN_FRAC
    dist = ndimage.distance_transform_edt(~newbuilt) * C.RES_CELL
    dom = np.full(D.dA.shape, -1)
    for k in range(len(NAMES)):
        dom[D.T[k, k] >= C.CONTROL_MIN_STABLE] = k
    unchanged = D.ok & (dom >= 0) & (D.conv < 0.05)
    far = unchanged & (dist >= C.FAR_M) & (D.dist_change >= C.CONTROL_MIN_DIST_M)
    edges = C.SPILL_BANDS_M
    rows = []
    for lo, hi in zip(edges[:-1], edges[1:]):
        band = unchanged & (dist > lo) & (dist <= hi)
        effs, blocks = [], []
        for k in range(len(NAMES)):
            t, p = band & (dom == k), far & (dom == k)
            if t.sum() < 10 or p.sum() < 50:
                continue
            ti, cj = match_controls(D, t, p)
            effs.append(D.dA.ravel()[ti] - D.dA.ravel()[cj].mean(axis=1))
            blocks.append(D.block.ravel()[ti])
        if not effs:
            continue
        e, b = np.concatenate(effs), np.concatenate(blocks)
        lo_ci, hi_ci = np.percentile(block_boot(e, b, 300, rng), [2.5, 97.5])
        rows.append({"distance_m": f"{lo}-{hi}", "distance_mid_m": (lo + hi) / 2, "effect_c": round(float(e.mean()), 3),
                     "ci_low": round(float(lo_ci), 3), "ci_high": round(float(hi_ci), 3), "n_cells": int(len(e))})
    return pd.DataFrame(rows)


def event_study(D: Data, res: dict) -> pd.DataFrame:
    """Yearly treated-minus-matched-control anomaly by years since the conversion first appears in
    the annual land cover (2018-2023). Flat before 0 and a step after it supports a causal reading."""
    AY = D.L["anom_years"].reshape(len(C.YEARS), -1)
    rows = []
    for tr in ("crops->built", "crops->water", "crops->grass"):
        if tr not in res:
            continue
        r = res[tr]
        conv_year = conversion_year(D, r["to"], r["_ti"])
        with np.errstate(invalid="ignore"):
            diff = AY[:, r["_ti"]] - np.nanmean(AY[:, r["_cj"]], axis=2)
        for yi, y in enumerate(C.YEARS):
            for ev in np.unique(y - conv_year[conv_year > 0]):
                m = (conv_year > 0) & (y - conv_year == ev) & np.isfinite(diff[yi])
                if m.sum() >= 20:
                    rows.append({"transition": tr, "event_year": int(ev), "diff_c": float(diff[yi][m].mean()), "n": int(m.sum())})
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    out = (df.assign(w=df["diff_c"] * df["n"]).groupby(["transition", "event_year"])[["w", "n"]].sum().reset_index())
    out["diff_c"] = (out["w"] / out["n"]).round(3)
    return out[(out["event_year"] >= -8) & (out["event_year"] <= 8)][["transition", "event_year", "diff_c", "n"]]


def estimate(D: Data, rng, exclude=None, n_boot: int = C.N_BOOT) -> dict:
    """Price list, receipt prices and eta, optionally without the cells in `exclude` (back-test)."""
    res = {}
    for o in NAMES:
        for d in NAMES:
            if o != d:
                r = did(D, o, d, rng, exclude=exclude, n_boot=n_boot)
                if r:
                    res[r["transition"]] = r
    eta, eta_draws, eta_n = fit_eta(D, rng, exclude=exclude)
    ndvi = class_ndvi(D)
    p, p_draws, source = prices(res, eta, eta_draws, ndvi)
    return {"res": res, "eta": eta, "eta_draws": eta_draws, "eta_n": eta_n, "ndvi": ndvi,
            "p": p, "p_draws": p_draws, "source": source}


def run() -> dict:
    rng = np.random.default_rng(C.SEED)
    D = Data()
    M = estimate(D, rng)
    res, p = M["res"], M["p"]
    price = pd.DataFrame([{k: v for k, v in r.items() if not k.startswith("_")} for r in res.values()])
    price = price.sort_values("n_cells", ascending=False)
    price.to_csv(C.OUT_DIR / "price_list.csv", index=False)
    rp = pd.DataFrame({"receipt_class": RC, "price_c_per_cell": [round(p[r], 3) for r in RC],
                       "ci_low": np.percentile(M["p_draws"], 5, axis=0).round(3),
                       "ci_high": np.percentile(M["p_draws"], 95, axis=0).round(3),
                       "typical_ndvi": [round(M["ndvi"][r], 3) if M["ndvi"][r] is not None else None for r in RC],
                       "source": [M["source"][r] for r in RC]})
    rp.to_csv(C.OUT_DIR / "receipt_prices.csv", index=False)

    H = onsite(D, p)
    sp = spillover(D, rng)
    sp.to_csv(C.OUT_DIR / "spillover.csv", index=False)
    ev = event_study(D, res)
    ev.to_csv(C.OUT_DIR / "event_study.csv", index=False)

    # district heat debt: on-site change implied by the observed 2018-2022 conversions
    code = grid.district_raster(C.RES_CELL)
    debt = []
    for r in grid.districts().itertuples():
        m = (code == r.code) & np.isfinite(H)
        debt.append({"district": r.district, "heat_debt_c_ha": round(float(H[m].sum() * CELL_HA), 1),
                     "warmed_ha": round(float(((H > 0.25) & m).sum() * CELL_HA), 1),
                     "cooled_ha": round(float(((H < -0.25) & m).sum() * CELL_HA), 1)})
    pd.DataFrame(debt).to_csv(C.OUT_DIR / "district_heat_debt.csv", index=False)

    np.savez_compressed(
        C.DERIVED_DIR / "model.npz",
        classes=np.array(RC), price=np.array([p[r] for r in RC]), price_draws=M["p_draws"],
        spill_mid_m=sp["distance_mid_m"].to_numpy(), spill_c=sp["effect_c"].to_numpy(),
        spill_ref_c=res["crops->built"]["effect_c"],
        eta=M["eta"], eta_draws=M["eta_draws"],
        class_ndvi=np.array([M["ndvi"][r] if M["ndvi"][r] is not None else np.nan for r in RC]),
        A0=D.A0, A1=D.A1, H=H,
    )
    cb = res.get("crops->built")
    summary = {
        "transitions_priced": len(res),
        "crops_to_built_c": cb["effect_c"] if cb else None,
        "crops_to_built_ci": f"{cb['ci_low']}..{cb['ci_high']}" if cb else None,
        "crops_to_built_ha": cb["area_ha"] if cb else None,
        "eta_c_per_ndvi": round(M["eta"], 2),
        "price_built": round(p["built"], 2), "price_trees": round(p["trees"], 2),
        "price_dry": round(p["dry"], 2), "price_water": round(p["water"], 2),
        "spill_0_90m_c": float(sp["effect_c"].iloc[0]) if len(sp) else None,
    }
    print("Experiments:", summary)
    print(price[["transition", "effect_c", "ci_low", "ci_high", "naive_c", "per_full_cell_c", "n_cells", "area_ha"]].to_string(index=False))
    print(rp.to_string(index=False))
    print(sp.to_string(index=False))
    print(ev[ev["transition"] == "crops->built"].to_string(index=False))
    return summary
