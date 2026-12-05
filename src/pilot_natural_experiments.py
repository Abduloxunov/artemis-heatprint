"""Pilot: does Tashkent's own land-cover change leave a measurable heat signal?

Before = Landsat 8 summers 2014-2017, after = Landsat 8/9 summers 2024-2026 (WRS-2 154/031).
Per-scene anomaly (LST minus scene median) removes weather and sensor differences.
Land-cover change = IO LULC v02 2017 -> 2023 (stable before: 2017 == 2018, stable after: 2022 == 2023).
Analysis on a 90 m grid (close to the ~100 m native TIRS resolution).
"""
import io
import sys
import time
import warnings

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
warnings.filterwarnings("ignore")

import numpy as np
import odc.stac
import planetary_computer
import pystac_client
from odc.geo.geobox import GeoBox
from pyproj import Transformer
from scipy import ndimage

t0 = time.time()
odc.stac.configure_rio(cloud_defaults=True)
cat = pystac_client.Client.open(
    "https://planetarycomputer.microsoft.com/api/stac/v1", modifier=planetary_computer.sign_inplace
)

LON0, LAT0, LON1, LAT1 = 69.10, 41.18, 69.50, 41.42  # Tashkent city core + south/east growth areas
tr = Transformer.from_crs("EPSG:4326", "EPSG:32642", always_xy=True)
xs, ys = zip(*[tr.transform(x, y) for x, y in [(LON0, LAT0), (LON0, LAT1), (LON1, LAT0), (LON1, LAT1)]])
R = 90
bbox = (np.floor(min(xs) / R) * R, np.floor(min(ys) / R) * R, np.ceil(max(xs) / R) * R, np.ceil(max(ys) / R) * R)
gb30 = GeoBox.from_bbox(bbox, crs="EPSG:32642", resolution=30)
gb10 = GeoBox.from_bbox(bbox, crs="EPSG:32642", resolution=10)
print("grid 30m", gb30.shape, "| grid 10m", gb10.shape)


def landsat_items(start, end, n):
    its = list(
        cat.search(
            collections=["landsat-c2-l2"],
            bbox=[LON0, LAT0, LON1, LAT1],
            datetime=f"{start}/{end}",
            query={"eo:cloud_cover": {"lt": 10}},
            max_items=500,
        ).items()
    )
    its = [
        i
        for i in its
        if i.properties.get("landsat:wrs_path") == "154"
        and i.properties.get("landsat:wrs_row") == "031"
        and i.datetime.month in (6, 7, 8)
        and "lwir11" in i.assets
    ]
    its.sort(key=lambda i: i.properties["eo:cloud_cover"])
    return its[:n]


def mean_anomaly(items):
    ds = odc.stac.load(items, bands=["lwir11", "qa_pixel"], geobox=gb30, groupby="solar_day", pool=16, resampling="nearest")
    st = ds["lwir11"].values.astype("float32")
    qa = ds["qa_pixel"].values.astype("uint16")
    bad = (st == 0) | ((qa & 0b111111) != 0)  # fill, dilated cloud, cirrus, cloud, cloud shadow, snow
    lst = st * 0.00341802 + 149.0 - 273.15
    lst[bad] = np.nan
    med = np.nanmedian(lst.reshape(lst.shape[0], -1), axis=1)
    anom = lst - med[:, None, None]
    cnt = np.sum(~np.isnan(anom), axis=0)
    mean = np.nanmean(anom, axis=0)
    mean[cnt < 3] = np.nan
    return mean, med, [str(t)[:10] for t in ds.time.values]


bef = landsat_items("2014-06-01", "2017-08-31", 10)
aft = landsat_items("2024-06-01", "2026-08-31", 10)
A0, med0, d0 = mean_anomaly(bef)
A1, med1, d1 = mean_anomaly(aft)
print(f"[{time.time()-t0:.0f}s] before scenes:", list(zip(d0, np.round(med0, 1))))
print(f"[{time.time()-t0:.0f}s] after scenes:", list(zip(d1, np.round(med1, 1))))
dA = A1 - A0
H, W = dA.shape
dA90 = np.nanmean(dA[: H // 3 * 3, : W // 3 * 3].reshape(H // 3, 3, W // 3, 3), axis=(1, 3))

lu = {
    i.properties["start_datetime"][:4]: i
    for i in cat.search(collections=["io-lulc-annual-v02"], bbox=[LON0, LAT0, LON1, LAT1]).items()
}


def lulc(year):
    return odc.stac.load([lu[year]], bands=["data"], geobox=gb10, resampling="nearest", pool=8)["data"].values[0]


L17, L18, L22, L23 = (lulc(y) for y in ("2017", "2018", "2022", "2023"))
print(f"[{time.time()-t0:.0f}s] land cover loaded")


def frac(mask):
    h, w = mask.shape
    h9, w9 = h // 9 * 9, w // 9 * 9
    return mask[:h9, :w9].reshape(h9 // 9, 9, w9 // 9, 9).mean(axis=(1, 3))


names = {1: "water", 2: "trees", 5: "crops", 7: "built", 8: "bare", 11: "rangeland"}
stable = (L17 == L18) & (L22 == L23)
print("\nAREA OF CHANGE 2017->2023 (10 m pixels, stable before & after):")
for c in (2, 5, 8, 11):
    print(f"  {names[c]:>9} -> built : {np.sum(stable & (L17 == c) & (L23 == 7)) * 0.01:8.0f} ha")
for a, b in ((7, 2), (8, 2), (8, 11), (5, 2), (7, 11), (8, 1), (11, 2)):
    print(f"  {names[a]:>9} -> {names[b]:<6}: {np.sum(stable & (L17 == a) & (L23 == b)) * 0.01:8.0f} ha")

conv = {c: frac(stable & (L17 == c) & (L23 == 7)) for c in (2, 5, 8, 11)}
stab = {c: frac((L17 == c) & (L23 == c)) for c in (1, 2, 5, 7, 8, 11)}
hh = min(dA90.shape[0], conv[2].shape[0])
ww = min(dA90.shape[1], conv[2].shape[1])
dA90 = dA90[:hh, :ww]
conv = {k: v[:hh, :ww] for k, v in conv.items()}
stab = {k: v[:hh, :ww] for k, v in stab.items()}
valid = ~np.isnan(dA90)
print(f"\n90 m cells with valid change: {valid.sum()}")

print("\nCHANGE IN SUMMER LST ANOMALY (after - before), degC, 90 m cells:")
for c in (2, 5, 8, 11):
    m = valid & (conv[c] >= 0.5)
    if m.sum():
        print(f"  {names[c]:>9} -> built (>=50% of cell): n={m.sum():5d}  mean={np.mean(dA90[m]):+.2f}  se={np.std(dA90[m]) / np.sqrt(m.sum()):.2f}")
for c in (1, 2, 5, 7, 8, 11):
    m = valid & (stab[c] >= 0.9)
    if m.sum():
        print(f"  stable {names[c]:>9} (placebo)      : n={m.sum():5d}  mean={np.mean(dA90[m]):+.2f}  sd={np.std(dA90[m]):.2f}")

X = np.column_stack([conv[c][valid] for c in (2, 5, 8, 11)] + [np.ones(valid.sum())])
coef, *_ = np.linalg.lstsq(X, dA90[valid], rcond=None)
print("\nOLS degC per 100% of cell converted to built (trees, crops, bare, rangeland), intercept:", np.round(coef, 2))

conv_any = sum(conv.values()) >= 0.5
stable_any = sum(stab.values()) >= 0.9
dist = ndimage.distance_transform_edt(~conv_any)
far = valid & stable_any & (dist > 15)
base = np.mean(dA90[far])
print(f"\nSPILLOVER onto unchanged neighbours (relative to unchanged cells >1.3 km away, mean {base:+.2f}):")
for d0_, d1_ in ((0.5, 1.5), (1.5, 2.5), (2.5, 3.5), (3.5, 5.5), (5.5, 8.5), (8.5, 15)):
    m = valid & stable_any & (dist > d0_) & (dist <= d1_)
    if m.sum():
        print(f"  {d0_*90:5.0f}-{d1_*90:5.0f} m: n={m.sum():5d}  excess={np.mean(dA90[m]) - base:+.2f}")
print(f"\ndone in {time.time()-t0:.0f}s")
