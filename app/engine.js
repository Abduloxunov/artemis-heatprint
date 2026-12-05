/* HeatPrint engine: UTM 42N conversion, grid decoding and the Heat Receipt arithmetic.
   Mirrors src/receipt.py; checked against tests/receipt_cases.json by app/check_engine.js.
   Works in the browser (window.HPEngine) and in node (module.exports). */
(function (root) {
  "use strict";

  // ---- UTM zone 42N (WGS84), Krueger series --------------------------------------------
  const a = 6378137.0, f = 1 / 298.257223563, k0 = 0.9996, E0 = 500000, lon0 = 69 * Math.PI / 180;
  const n = f / (2 - f);
  const A = a / (1 + n) * (1 + n * n / 4 + n ** 4 / 64);
  const al = [n / 2 - 2 * n * n / 3 + 5 * n ** 3 / 16, 13 * n * n / 48 - 3 * n ** 3 / 5, 61 * n ** 3 / 240];
  const be = [n / 2 - 2 * n * n / 3 + 37 * n ** 3 / 96, n * n / 48 + n ** 3 / 15, 17 * n ** 3 / 480];
  const de = [2 * n - 2 * n * n / 3 - 2 * n ** 3, 7 * n * n / 3 - 8 * n ** 3 / 5, 56 * n ** 3 / 15];
  const c2 = 2 * Math.sqrt(n) / (1 + n);

  function toUTM(lat, lon) {
    const phi = lat * Math.PI / 180, dl = lon * Math.PI / 180 - lon0;
    const t = Math.sinh(Math.atanh(Math.sin(phi)) - c2 * Math.atanh(c2 * Math.sin(phi)));
    const xi = Math.atan(t / Math.cos(dl)), eta = Math.atanh(Math.sin(dl) / Math.sqrt(1 + t * t));
    let x = eta, y = xi;
    for (let j = 1; j <= 3; j++) {
      x += al[j - 1] * Math.cos(2 * j * xi) * Math.sinh(2 * j * eta);
      y += al[j - 1] * Math.sin(2 * j * xi) * Math.cosh(2 * j * eta);
    }
    return [E0 + k0 * A * x, k0 * A * y];
  }

  function fromUTM(x, y) {
    const xi = y / (k0 * A), eta = (x - E0) / (k0 * A);
    let xp = xi, ep = eta;
    for (let j = 1; j <= 3; j++) {
      xp -= be[j - 1] * Math.sin(2 * j * xi) * Math.cosh(2 * j * eta);
      ep -= be[j - 1] * Math.cos(2 * j * xi) * Math.sinh(2 * j * eta);
    }
    const chi = Math.asin(Math.sin(xp) / Math.cosh(ep));
    let phi = chi;
    for (let j = 1; j <= 3; j++) phi += de[j - 1] * Math.sin(2 * j * chi);
    const lon = lon0 + Math.atan(Math.sinh(ep) / Math.cos(xp));
    return [phi * 180 / Math.PI, lon * 180 / Math.PI];
  }

  // ---- grid decoding --------------------------------------------------------------------
  function decode(b64, Type) {
    const bin = typeof atob === "function" ? atob(b64) : Buffer.from(b64, "base64").toString("binary");
    const buf = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) buf[i] = bin.charCodeAt(i);
    return new Type(buf.buffer);
  }

  // ---- receipt (see docs/specs/receipt-engine.md) ------------------------------------------
  const RC = ["built", "trees", "irrigated", "dry", "water"];
  const NEAR_BANDS = [[0, 135], [135, 225], [225, 315]];
  const AFFECTED_C = 0.1, CROWN_M2 = 50;

  function spillAt(d, edges, c) {
    for (let b = 0; b < c.length; b++) if (d > edges[b] && d <= edges[b + 1]) return c[b];
    return 0;
  }

  function percentile(arr, q) {
    const s = Float64Array.from(arr).sort();
    const pos = (s.length - 1) * q, lo = Math.floor(pos), hi = Math.ceil(pos);
    return s[lo] + (s[hi] - s[lo]) * (pos - lo);
  }

  /* cells: indices (row*nx+col) of project cells; fracAt(i) -> [5 shares]; popAt(i) -> residents;
     g: {class: share}; model: {price, priceDraws, spill:{edges_m, c, ref_c}}; nx, ny, dx. */
  function receipt(cells, fracAt, popAt, g, model, nx, ny, dx) {
    if (!cells.length) throw new Error("the project covers no cell");
    const gv = RC.map(k => g[k] || 0);
    if (Math.abs(gv.reduce((s, v) => s + v, 0) - 1) > 1e-6) throw new Error("scenario shares must sum to 1");
    const p = RC.map(k => model.price[k]);
    const change = cells.map(i => { const f = fracAt(i); return gv.map((v, k) => v - f[k]); });
    const cellDelta = change.map(ch => ch.reduce((s, v, k) => s + p[k] * v, 0));
    const onsite = cellDelta.reduce((s, v) => s + v, 0) / cells.length;
    const out = { cells: cells.length, area_ha: +(cells.length * dx * dx / 1e4).toFixed(2), onsite_c: onsite, cellDelta };
    if (model.priceDraws && model.priceDraws.length) {
      const dm = model.priceDraws.map(pd => change.reduce((s, ch) => s + ch.reduce((t, v, k) => t + pd[k] * v, 0), 0) / cells.length);
      out.onsite_lo_c = percentile(dm, 0.05);
      out.onsite_hi_c = percentile(dm, 0.95);
    }
    // neighbours within the last spill band
    const inP = new Set(cells), maxD = model.spill.edges_m[model.spill.edges_m.length - 1];
    const rad = Math.ceil(maxD / dx);
    let r0 = ny, r1 = -1, c0 = nx, c1 = -1;
    for (const i of cells) { const r = Math.floor(i / nx), c = i % nx; r0 = Math.min(r0, r); r1 = Math.max(r1, r); c0 = Math.min(c0, c); c1 = Math.max(c1, c); }
    const pr = cells.map(i => [Math.floor(i / nx), i % nx]);
    const neigh = [];
    for (let r = Math.max(0, r0 - rad); r <= Math.min(ny - 1, r1 + rad); r++) {
      for (let c = Math.max(0, c0 - rad); c <= Math.min(nx - 1, c1 + rad); c++) {
        const i = r * nx + c;
        if (inP.has(i)) continue;
        let best = Infinity;
        for (const [rr, cc] of pr) { const d2 = (rr - r) ** 2 + (cc - c) ** 2; if (d2 < best) best = d2; }
        const d = Math.sqrt(best) * dx;
        if (d > maxD) continue;
        neigh.push({ i, d, delta: spillAt(d, model.spill.edges_m, model.spill.c) * onsite / model.spill.ref_c });
      }
    }
    out.near_c = NEAR_BANDS.map(([lo, hi]) => {
      const v = neigh.filter(nb => nb.d > lo && nb.d <= hi);
      return v.length ? v.reduce((s, nb) => s + nb.delta, 0) / v.length : 0;
    });
    const affected = neigh.filter(nb => Math.abs(nb.delta) >= AFFECTED_C);
    out.affected_ha = +(affected.length * dx * dx / 1e4).toFixed(2);
    const popP = cells.reduce((s, i) => s + popAt(i), 0);
    out.residents_onsite = popP;
    out.residents_affected = popP + affected.reduce((s, nb) => s + popAt(nb.i), 0);
    const pg = p.reduce((s, v, k) => s + v * gv[k], 0);
    const slope = model.price.trees - pg;
    let t;
    if (onsite <= 0) t = 0;
    else if (slope < 0 && -onsite / slope <= 1) t = -onsite / slope;
    else t = null;
    out.neutral_canopy_share = t;
    out.neutral_trees = t === null ? null : Math.round(t * cells.length * dx * dx / CROWN_M2);
    out.neighbours = neigh;
    return out;
  }

  function pointInPolygon(x, y, poly) {
    let inside = false;
    for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
      const [xi, yi] = poly[i], [xj, yj] = poly[j];
      if ((yi > y) !== (yj > y) && x < (xj - xi) * (y - yi) / (yj - yi) + xi) inside = !inside;
    }
    return inside;
  }

  /* Cells whose centre is inside a lat/lon polygon. grid: {x0, y1, dx, nx, ny}. */
  function cellsInPolygon(latlngs, grid) {
    const poly = latlngs.map(([lat, lon]) => toUTM(lat, lon));
    const xs = poly.map(p => p[0]), ys = poly.map(p => p[1]);
    const c0 = Math.max(0, Math.floor((Math.min(...xs) - grid.x0) / grid.dx));
    const c1 = Math.min(grid.nx - 1, Math.floor((Math.max(...xs) - grid.x0) / grid.dx));
    const r0 = Math.max(0, Math.floor((grid.y1 - Math.max(...ys)) / grid.dx));
    const r1 = Math.min(grid.ny - 1, Math.floor((grid.y1 - Math.min(...ys)) / grid.dx));
    const out = [];
    for (let r = r0; r <= r1; r++) for (let c = c0; c <= c1; c++) {
      const x = grid.x0 + (c + 0.5) * grid.dx, y = grid.y1 - (r + 0.5) * grid.dx;
      if (pointInPolygon(x, y, poly)) out.push(r * grid.nx + c);
    }
    return out;
  }

  /* Lat/lon corners of a cell, for drawing it on the map. */
  function cellCorners(i, grid) {
    const r = Math.floor(i / grid.nx), c = i % grid.nx;
    const x = grid.x0 + c * grid.dx, y = grid.y1 - r * grid.dx;
    return [[x, y], [x + grid.dx, y], [x + grid.dx, y - grid.dx], [x, y - grid.dx]].map(([X, Y]) => fromUTM(X, Y));
  }

  function cellAt(lat, lon, grid) {
    const [x, y] = toUTM(lat, lon);
    const c = Math.floor((x - grid.x0) / grid.dx), r = Math.floor((grid.y1 - y) / grid.dx);
    if (r < 0 || c < 0 || r >= grid.ny || c >= grid.nx) return -1;
    return r * grid.nx + c;
  }

  const api = { toUTM, fromUTM, decode, receipt, cellsInPolygon, cellCorners, cellAt, RC, NEAR_BANDS };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.HPEngine = api;
})(typeof window !== "undefined" ? window : globalThis);
