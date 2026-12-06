/* HeatPrint web app: four screens over one map (MapLibre 3D via hp-gl.js, or Leaflet as the fallback).
   Data: window.HP (data/*.js written by src/export_web.py, see docs/specs/web-data-contract.md),
   receipt arithmetic: HPEngine (engine.js), charts: HPCharts (charts.js), prose: HP_COPY (copy.js). */
(function () {
  "use strict";
  const HP = window.HP;
  const loading = document.getElementById("loading");
  if (!HP || !HP.meta || !HP.grid || !HP.model || !HP.layers || !HP.vectors) {
    loading.innerHTML = "No data found. Run <code>python -m src.run</code>, then open <code>outputs/app/index.html</code>.";
    return;
  }
  const E = window.HPEngine, CH = window.HPCharts, T = window.HP_COPY || {};
  const M = HP.meta, G = M.grid, N = G.nx * G.ny, MODEL = HP.model, RC = M.classes;

  // ------------------------------------------------------------------ helpers
  const $ = (s, r) => (r || document).querySelector(s);
  const $$ = (s, r) => Array.from((r || document).querySelectorAll(s));
  const MINUS = "−";
  const ok = v => v !== null && v !== undefined && isFinite(v);
  const num = (v, d = 1) => {
    if (!ok(v)) return "–";
    const s = Math.abs(v).toFixed(d);
    return (v < 0 && +s !== 0 ? MINUS : "") + s;
  };
  const sgn = (v, d = 1) => {
    if (!ok(v)) return "–";
    const s = Math.abs(v).toFixed(d);
    return (+s === 0 ? "" : v > 0 ? "+" : MINUS) + s;
  };
  const int = v => (ok(v) ? Math.round(v).toLocaleString("en-US") : "–");
  const ordinal = n => n + (n % 100 >= 11 && n % 100 <= 13 ? "th" : ["th", "st", "nd", "rd"][n % 10] || "th");
  const pct = (v, d = 0) => (ok(v) ? (v * 100).toFixed(d) + "%" : "–");
  const esc = s => String(s === null || s === undefined ? "" : s)
    .replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const copy = (path, fallback) => {
    const v = path.split(".").reduce((o, k) => (o && o[k] !== undefined ? o[k] : null), T);
    return v === null ? fallback || "" : v;
  };
  const SUM = {};
  for (const r of M.summary || []) SUM[r.section + "." + r.metric] = r.value;
  const S = k => (SUM[k] === undefined ? null : SUM[k]);
  const VAL = MODEL.validation || [];
  const valRow = (test, model) =>
    VAL.find(r => r.test.startsWith(test) && (!model || String(r.model).startsWith(model))) || {};
  const SHORT = { built: "Built-up", trees: "Tree canopy", irrigated: "Irrigated green", dry: "Dry open land", water: "Water" };
  const TR = { crops: "fields", built: "built-up", grass: "dry grassland", water: "water", trees: "trees", bare: "bare land" };
  const trLabel = t => {
    const [a, b] = String(t).split("->");
    const s = (TR[a] || a) + " → " + (TR[b] || b);
    return s[0].toUpperCase() + s.slice(1);
  };
  const prettySource = t => String(t || "").replace(/(\w+)->(\w+)/g, m => trLabel(m).toLowerCase() + " (DiD)")
    .replace(/eta x/g, "η ×").replace(/ - /g, " − ").replace(/^NDVI model/, "vegetation model");
  const DEST_CLASS = { built: "built", grass: "dry", bare: "dry", water: "water", crops: "irrigated", trees: "trees" };
  const LULC = {};
  for (const c of (M.legends.lulc || {}).categories || []) LULC[c.code] = c;

  function ramp(colors, lo, hi) {
    const rgb = colors.map(c => [1, 3, 5].map(j => parseInt(c.slice(j, j + 2), 16)));
    return v => {
      const t = Math.max(0, Math.min(1, (v - lo) / (hi - lo))) * (rgb.length - 1);
      const k = Math.min(rgb.length - 2, Math.floor(t)), f = t - k;
      return "rgb(" + rgb[k].map((a, j) => Math.round(a + (rgb[k + 1][j] - a) * f)).join(",") + ")";
    };
  }
  const DIV = M.legends.anomaly.colors;
  const deltaColor = ramp(DIV, -4, 4), receiptColor = ramp(DIV, -2, 2);
  const deltaLegend = (title, note, lim = 4) => `<b>${esc(title)}</b><div class="legend"><div class="bar" style="background:linear-gradient(90deg,${DIV.join(",")})"></div>
    <div class="ends"><span>${MINUS}${lim} °C</span><span class="muted">${esc(note || "cooler · warmer")}</span><span>+${lim} °C</span></div></div>`;

  // ------------------------------------------------------------------ 90 m grids
  const D = {
    frac: E.decode(HP.grid.frac, Uint8Array), pop: E.decode(HP.grid.pop, Uint16Array),
    anom: E.decode(HP.grid.anom, Int16Array), ndvi: E.decode(HP.grid.ndvi, Int8Array),
    anomYears: E.decode(HP.grid.anomYears, Int8Array), lulcYears: E.decode(HP.grid.lulcYears, Uint8Array),
    district: E.decode(HP.grid.district, Uint8Array),
  };
  const fracAt = i => RC.map((_, k) => D.frac[k * N + i] / 200);
  const popAt = i => D.pop[i];
  const anomAt = i => (D.anom[i] === -32768 ? null : D.anom[i] / 100);
  const ndviAt = i => (D.ndvi[i] === -128 ? null : D.ndvi[i] / 100);
  const yearsAt = i => M.years.map((_, k) => { const v = D.anomYears[k * N + i]; return v === -128 ? null : v / 10; });
  const lulcAt = i => M.lulcYears.map((_, k) => D.lulcYears[k * N + i]);
  const hasLand = i => RC.reduce((s, _, k) => s + D.frac[k * N + i], 0) > 100;  // > 50 % of the cell mapped
  const DISTRICT = {};
  HP.vectors.districts.features.forEach((f, k) => { DISTRICT[f.properties.code || k + 1] = f; });
  const districtAt = i => (DISTRICT[D.district[i]] ? DISTRICT[D.district[i]].properties.district : null);
  const mixBar = f => `<div class="mix">${RC.map((c, k) => (f[k] > 0.004
    ? `<i style="flex:${f[k]};background:${M.classColors[c]}" title="${esc(SHORT[c])} ${pct(f[k])}"></i>` : "")).join("")}</div>`;
  const mixText = f => RC.map((c, k) => [c, f[k]]).filter(([, v]) => v >= 0.05).sort((a, b) => b[1] - a[1])
    .map(([c, v]) => `${SHORT[c].toLowerCase()} ${pct(v)}`).join(", ");

  // point-in-polygon on GeoJSON (lon/lat), for map clicks
  function ringHas(ring, x, y) {
    let inside = false;
    for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
      const [xi, yi] = ring[i], [xj, yj] = ring[j];
      if ((yi > y) !== (yj > y) && x < (xj - xi) * (y - yi) / (yj - yi) + xi) inside = !inside;
    }
    return inside;
  }
  function featureAt(fc, lat, lon) {
    if (!fc) return null;
    for (const f of fc.features) {
      const g = f.geometry;
      const polys = !g ? [] : g.type === "Polygon" ? [g.coordinates] : g.type === "MultiPolygon" ? g.coordinates : [];
      if (polys.some(p => ringHas(p[0], lon, lat) && !p.slice(1).some(h => ringHas(h, lon, lat)))) return f;
    }
    return null;
  }

  // ------------------------------------------------------------------ map
  const map = L.map("map", { zoomControl: false, minZoom: 9, maxZoom: 18, preferCanvas: true, keyboard: false, zoomSnap: 0.25 });
  L.control.zoom({ position: "bottomright" }).addTo(map);
  // The panel card floats over the right side of the map (bottom on narrow screens): every fit and fly
  // aims at the part of the map the card leaves visible.
  // Phones: narrow screen or touch-only. The card is a bottom sheet there (its collapsed peek strip still covers the bottom).
  const NARROW = () => matchMedia("(max-width: 760px)").matches;
  const TOUCH = matchMedia("(hover: none) and (pointer: coarse)").matches;
  const PHONE = NARROW() || TOUCH;
  const cover = () => {
    const d = $("#dock");
    if (!d) return [0, 0];
    const r = d.getBoundingClientRect(), m = map.getContainer().getBoundingClientRect();
    if (NARROW()) return r.height ? [0, Math.min(m.height * 0.6, Math.max(0, m.bottom - r.top))] : [0, 0];
    if (document.body.classList.contains("panel-off")) return [0, 0];
    return [Math.max(0, m.right - r.left), 0];
  };
  const fitBounds0 = map.fitBounds.bind(map), flyTo0 = map.flyTo.bind(map);
  map.fitBounds = (b, o = {}) => {
    const p = L.point(o.padding || [0, 0]);
    return fitBounds0(b, Object.assign({}, o, { paddingTopLeft: p, paddingBottomRight: p.add(cover()) }));
  };
  map.flyTo = (ll, z, o) => {
    const zz = z === undefined ? map.getZoom() : z, [cx, cy] = cover();
    return flyTo0(map.unproject(map.project(L.latLng(ll), zz).add([cx / 2, cy / 2]), zz), zz, o);
  };
  for (const [name, z] of [["rasters", 300], ["shapes", 410], ["cells", 420], ["labels", 640]]) map.createPane(name).style.zIndex = z;
  map.getPane("labels").style.pointerEvents = "none";
  const [lon0, lat0, lon1, lat1] = M.bbox4326;
  // the 13 districts (the bbox adds a 1 km buffer and a distant exclave)
  const CITY = (() => { try { const b = L.geoJSON(HP.vectors.districts).getBounds(); if (b.isValid()) return b; } catch (e) {} return L.latLngBounds([[lat0, lon0], [lat1, lon1]]); })();
  // `moved`: the view was changed by the user (pan, zoom, district or story zoom), not by fitCity.
  // Until then the overview screens keep the whole city in view (screen change, panel width, resize).
  let moved = false, fitting = false;
  const fitCity = () => {
    fitting = true;
    try { map.fitBounds(CITY, { padding: [16, 16], animate: false }); } finally { fitting = false; }
    moved = false;
  };
  map.on("movestart", () => { if (!fitting) moved = true; });
  fitCity();
  // MapLibre: fit again once the map has its style and final size
  // ...then a drone-in: the flat city tilts into 3D (columns rise) and starts a slow orbit.
  // These camera moves are the map's own, so they do not count as the user moving the map.
  if (L.isGL) {
    map.coverFn = cover;
    map.on("glload", () => {
      if (!moved && current !== "receipt") fitCity();
      setTimeout(() => {
        if (map._3d) return;
        map.set3D(true, false, 2600);
        if (!PHONE) setTimeout(() => { if (map.orbitOn === undefined) map.setOrbit(true); }, 2700);  // phones: no auto-orbit (battery, fights touch)
      }, 450);
    });
  }
  // Esri basemaps: no API key needed (CARTO now requires one). Labels sit above the heat layers.
  const ESRI = "https://server.arcgisonline.com/ArcGIS/rest/services/{svc}/MapServer/tile/{z}/{y}/{x}";
  const base = {
    Streets: L.tileLayer(ESRI, { svc: "Canvas/World_Light_Gray_Base", maxNativeZoom: 16, maxZoom: 19,
      attribution: "Basemap &copy; Esri, HERE, Garmin, &copy; OpenStreetMap contributors" }),
    Satellite: L.tileLayer(ESRI, { svc: "World_Imagery", maxNativeZoom: 18, maxZoom: 19,
      attribution: "Imagery &copy; Esri, Maxar, Earthstar Geographics" }),
  };
  const LABELS = { Streets: "Canvas/World_Light_Gray_Reference", Satellite: "Reference/World_Boundaries_and_Places" };
  const labels = L.tileLayer(ESRI, { svc: LABELS.Streets, maxNativeZoom: 16, maxZoom: 19, pane: "labels" });
  let baseName = "Streets";
  base.Streets.addTo(map);
  labels.addTo(map);
  L.control.layers(base, null, { position: "topright" }).addTo(map);
  L.control.scale({ imperial: false }).addTo(map);
  map.attributionControl.addAttribution("Landsat 8/9 (USGS) via Planetary Computer · IO LULC · WorldPop 2025");
  function setBase(name) {
    if (name !== baseName) { map.removeLayer(base[baseName]); base[name].addTo(map); }
    onBase(name);
  }
  function onBase(name) {
    baseName = name;
    labels.options.svc = LABELS[name];
    labels.redraw();
  }
  map.on("baselayerchange", e => onBase(e.name));

  const LAYER = {};
  for (const l of HP.layers) LAYER[l.id] = l;
  const overlays = {};
  let raster = null;
  function showRaster(id) {
    id = id && LAYER[id] ? id : null;
    if (raster === id) return;
    if (raster) map.removeLayer(overlays[raster]);
    raster = id;
    if (!id) return;
    const l = LAYER[id];
    if (!overlays[id]) {
      overlays[id] = L.imageOverlay("data/" + l.file, l.bounds,
        { pane: "rasters", interactive: false, className: /^(anom|lulc)\d{4}$|^priority$/.test(id) ? "px" : undefined });
    }
    overlays[id].addTo(map);
  }
  for (const l of HP.layers) if (l.group === "Time") new Image().src = "data/" + l.file;  // preload frames: no flicker

  const shapes = {
    districts: L.geoJSON(HP.vectors.districts, { pane: "shapes", interactive: false,
      style: { color: "#1f2328", weight: 1.2, opacity: 0.6, fill: false } }),
    hotspots: L.geoJSON(HP.vectors.hotspots, { pane: "shapes", interactive: false,
      style: { color: "#67000d", weight: 1.1, opacity: 0.9, fillColor: "#b2182b", fillOpacity: 0.06 } }),
    priority: L.geoJSON(HP.vectors.priority, { pane: "shapes", interactive: false,
      style: { color: "#54278f", weight: 1.8, opacity: 1, fillColor: "#6a51a3", fillOpacity: 0.15 } }),
  };
  function setShapes(on) {
    for (const k in shapes) {
      const want = !!on[k];
      if (want !== map.hasLayer(shapes[k])) { if (want) shapes[k].addTo(map); else map.removeLayer(shapes[k]); }
    }
  }
  // 3D heat columns (MapLibre map only, with the 3D switch): 270 m blocks inside the 13 districts, raised and
  // coloured by the heat anomaly; the time machine shows the selected summer, the other screens hide them.
  const Heat3D = (() => {
    if (!L.isGL) return { sync() {} };
    const K = 3, ID = "hp-heat3d", blocks = [];
    for (let r = 0; r + K <= G.ny; r += K) for (let c = 0; c + K <= G.nx; c += K) {
      const cells = [];
      for (let dr = 0; dr < K; dr++) for (let dc = 0; dc < K; dc++) cells.push((r + dr) * G.nx + c + dc);
      if (!cells.some(i => D.district[i])) continue;
      const x = G.x0 + c * G.dx, y = G.y1 - r * G.dx, s = K * G.dx;
      const ring = [[x, y], [x + s, y], [x + s, y - s], [x, y - s], [x, y]].map(([X, Y]) => { const q = E.fromUTM(X, Y); return [q[1], q[0]]; });
      blocks.push({ ring, cells, d: districtAt(cells[4]) || districtAt(cells[0]) });
    }
    let shown = "", visible = false, riseRaf = 0;
    // columns grow out of the ground when they appear
    function rise() {
      const gl = map.gl, t0 = performance.now(), T = 1500;
      cancelAnimationFrame(riseRaf);
      const step = now => {
        const t = Math.min(1, (now - t0) / T), k = 1 - Math.pow(1 - t, 3);
        if (gl.getLayer(ID)) gl.setPaintProperty(ID, "fill-extrusion-height", ["*", ["get", "h"], k]);
        if (t < 1) riseRaf = requestAnimationFrame(step);
      };
      riseRaf = requestAnimationFrame(step);
    }
    // hover readout: heat of the block under the mouse
    map.hoverFn = e => {
      const gl = map.gl;
      if (!visible || !gl.getLayer(ID)) return null;
      const f = gl.queryRenderedFeatures(e.point, { layers: [ID] })[0];
      if (!f) return null;
      const p = f.properties, cls = p.a > 0.05 ? "hot" : p.a < -0.05 ? "cool" : "";
      const when = current === "time" ? "Summer " + TimeScreen.year : "Summers " + RECENT;
      return `<div class="hov"><b class="${cls}">${sgn(p.a)} °C</b> <span>vs city median</span><div class="muted">${esc(p.d || "Tashkent")} · 270 m block · ${esc(when)}</div></div>`;
    };
    function data(k) {  // k: index into M.years, or null for the recent anomaly
      const at = k === null ? anomAt : i => { const v = D.anomYears[k * N + i]; return v === -128 ? null : v / 10; };
      const features = [];
      for (const b of blocks) {
        let s = 0, n = 0;
        for (const i of b.cells) { const v = at(i); if (v !== null) { s += v; n++; } }
        if (n < 3) continue;
        const a = s / n;
        features.push({ type: "Feature", geometry: { type: "Polygon", coordinates: [b.ring] },
          properties: { h: Math.max(12, (a + 3) * 110), c: deltaColor(a), a: Math.round(a * 10) / 10, d: b.d || "" } });
      }
      return { type: "FeatureCollection", features };
    }
    return {
      sync() {
        const gl = map.gl;
        const want = map._3d && (current === "map" || (current === "time" && TimeScreen.mode === "heat"));
        const key = !want ? "" : current === "time" ? "y" + TimeScreen.year : "recent";
        map._ready(() => {
          if (!gl.getSource(ID)) {
            gl.addSource(ID, { type: "geojson", data: { type: "FeatureCollection", features: [] } });
            gl.addLayer({ id: ID, type: "fill-extrusion", source: ID, layout: { visibility: "none" },
              paint: { "fill-extrusion-color": ["get", "c"], "fill-extrusion-height": ["*", ["get", "h"], 0], "fill-extrusion-opacity": 0.92,
                "fill-extrusion-vertical-gradient": true } }, map._before);
          }
          if (key && key !== shown) {
            const k = current === "time" ? M.years.indexOf(TimeScreen.year) : null;
            gl.getSource(ID).setData(data(k >= 0 ? k : null));
          }
          shown = key || shown;
          gl.setLayoutProperty(ID, "visibility", want ? "visible" : "none");
          if (want && !visible) rise();
          visible = want;
        });
      },
    };
  })();
  map.on("3d", () => Heat3D.sync());

  function legendHTML(key, title) {
    const lg = M.legends[key];
    if (!lg) return "";
    const head = title ? `<b>${esc(title)}</b>` : "";
    if (lg.categories) {
      return head + `<div class="legend cats">${lg.categories.map(c => `<span><i style="background:${c.color}"></i>${esc(c.label)}</span>`).join("")}</div>`;
    }
    const f = v => (lg.min < 0 ? sgn(v, 0) : lg.max <= 1 ? num(v, 1) : num(v, 0));
    return head + `<div class="legend"><div class="bar" style="background:linear-gradient(90deg,${lg.colors.join(",")})"></div>
      <div class="ends"><span>${f(lg.min)}</span><span class="muted">${esc(lg.unit)}</span><span>${f(lg.max)}</span></div></div>`;
  }
  function mapLegend(html) {
    const el = $("#maplegend");
    el.hidden = !html;
    el.innerHTML = html || "";
  }
  const RECENT = (((LAYER.anomaly || {}).label || "").match(/\d{4}–\d{4}/) || ["recent years"])[0];

  // ------------------------------------------------------------------ screen 1: map
  const MapScreen = {
    layer: "anomaly", show: { districts: true, hotspots: true, priority: false }, sortKey: "lst_mean_c", sortDir: -1, hl: null,

    init() {
      const groups = {};
      for (const l of HP.layers) if (["Heat", "Factors", "Action"].includes(l.group)) (groups[l.group] = groups[l.group] || []).push(l);
      const facts = [
        [S("lst.scenes_used") || "–", "clear Landsat summer scenes, 2014–2026", ""],
        [int(+S("hotspots.hotspot_ha")) + " ha", `persistent hotspots, ${num(+S("hotspots.hotspot_share_city_pct"))}% of the city`, "hot"],
        [int(+S("priority.priority_residents")), `residents in ${S("priority.priority_areas")} cooling priority areas`, ""],
        [sgn(+S("experiments.crops_to_built_c")) + " °C", "measured when a field becomes built-up", "hot"],
      ];
      const p = $("#p-map");
      p.innerHTML = `
        <h2>${esc(copy("map.title", "Where Tashkent is hot"))}</h2>
        <p class="lead small">${esc(copy("map.intro"))}</p>
        <div class="facts">${facts.map(([v, t, c]) => `<div class="fact ${c}"><b>${v}</b><span>${esc(t)}</span></div>`).join("")}</div>
        <details open><summary>Map layers</summary><div class="body">
          ${Object.entries(groups).map(([g, ls]) => `<div class="lgroup"><div class="lgroup-name">${esc(g)}</div>${ls.map(l =>
            `<label class="opt"><input type="radio" name="mlayer" value="${l.id}"${l.id === this.layer ? " checked" : ""}>${esc(l.label)}</label>`).join("")}</div>`).join("")}
          <div class="lgroup"><div class="lgroup-name">Outlines</div>
            <label class="opt"><input type="checkbox" data-shape="districts" checked>District boundaries (${HP.vectors.districts.features.length})</label>
            <label class="opt"><input type="checkbox" data-shape="hotspots" checked>Persistent hotspots (${int(HP.vectors.hotspots.features.length)} patches)</label>
            <label class="opt"><input type="checkbox" data-shape="priority">Cooling priority areas (${int(HP.vectors.priority.features.length)})</label>
          </div>
          <p class="small muted">${esc(copy("map.hotspotRule"))}</p>
          <p class="small muted">Click anywhere on the map for that place's numbers.</p>
        </div></details>
        <details open><summary>Districts</summary><div class="body"><div id="m-districts"></div>
          <p class="small muted">Heat debt: estimated on-site warming caused by the land changes of 2017–2023, summed over area (°C × ha). Click a row to zoom.</p></div></details>
        <details data-chart="factors"><summary>What drives the heat</summary><div class="body"><div id="m-factors" class="chartbox"></div><div id="m-factors-note" class="caption"></div></div></details>
        <details><summary>Where to cool first</summary><div class="body"><p class="small muted">${esc(copy("map.priorityRule"))}</p><div id="m-priority"></div></div></details>
        <details data-chart="stability"><summary>Do hotspots stay put?</summary><div class="body"><div id="m-stability" class="chartbox"></div><div id="m-stability-note" class="caption"></div></div></details>`;
      p.addEventListener("change", e => {
        const t = e.target;
        if (t.name === "mlayer") { this.layer = t.value; this.enter(); }
        if (t.dataset.shape) { this.show[t.dataset.shape] = t.checked; setShapes(this.show); }
      });
      $$("details[data-chart]", p).forEach(d => d.addEventListener("toggle", () => { if (d.open) this.chart(d.dataset.chart); }));
      this.renderDistricts();
      this.renderPriority();
    },

    renderDistricts() {
      const cols = [
        { k: "district", label: "District" },
        { k: "lst_mean_c", label: "LST °C", f: v => num(v, 1), title: "Mean summer land surface temperature, 2024–2026" },
        { k: "hotspot_share_pct", label: "Hot %", f: v => num(v, 0), title: "Share of the district in persistent hotspots" },
        { k: "residents_in_hotspots", label: "In hotspots", f: int, title: "Residents living in persistent hotspots (WorldPop 2025)" },
        { k: "heat_debt_c_ha", label: "Heat debt", f: v => num(v, 0), title: "°C × ha of warming from the 2017–2023 land changes" },
      ];
      const k = this.sortKey, d = this.sortDir;
      const rows = HP.vectors.districts.features.map(f => f.properties).slice().sort((a, b) =>
        (k === "district" ? String(a[k]).localeCompare(String(b[k])) : (ok(a[k]) ? a[k] : -1e9) - (ok(b[k]) ? b[k] : -1e9)) * d);
      const box = $("#m-districts");
      box.innerHTML = `<table class="tbl"><thead><tr>${cols.map(c => `<th class="sort${c.f ? " num" : ""}${c.k === k ? " sorted" + (d > 0 ? " asc" : "") : ""}" data-k="${c.k}" title="${esc(c.title || "")}">${c.label}</th>`).join("")}</tr></thead>
        <tbody>${rows.map(r => `<tr class="click" data-d="${esc(r.district)}">${cols.map(c => `<td class="${c.f ? "num" : ""}">${c.f ? c.f(r[c.k]) : esc(r[c.k])}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
      $$("th", box).forEach(th => { th.onclick = () => {
        const kk = th.dataset.k;
        this.sortDir = this.sortKey === kk ? -this.sortDir : kk === "district" ? 1 : -1;
        this.sortKey = kk;
        this.renderDistricts();
      }; });
      $$("tr.click", box).forEach(tr => { tr.onclick = () => this.zoomDistrict(tr.dataset.d); });
    },

    zoomDistrict(name) {
      const f = HP.vectors.districts.features.find(x => x.properties.district === name);
      if (!f) return;
      const b = L.geoJSON(f).getBounds();
      map.fitBounds(b, { padding: [30, 30] });
      if (this.hl) map.removeLayer(this.hl);
      this.hl = L.geoJSON(f, { pane: "shapes", interactive: false, style: { color: "#111", weight: 3, fill: false } }).addTo(map);
      L.popup({ maxWidth: 340 }).setLatLng(b.getCenter()).setContent(this.districtPopup(f.properties)).openOn(map);
    },

    districtPopup(p) {
      return `<div class="pop"><h4>${esc(p.district)}</h4><table>
        <tr><td>Area</td><td>${int(p.area_ha)} ha</td></tr>
        <tr><td>Summer LST, mean / 90th pct</td><td>${num(p.lst_mean_c)} / ${num(p.lst_p90_c)} °C</td></tr>
        <tr><td>Anomaly vs city</td><td>${sgn(p.anomaly_mean_c)} °C</td></tr>
        <tr><td>Persistent hotspots</td><td>${int(p.hotspot_ha)} ha (${num(p.hotspot_share_pct)}%)</td></tr>
        <tr><td>Residents / in hotspots</td><td>${int(p.residents_2025)} / ${int(p.residents_in_hotspots)}</td></tr>
        <tr><td>Vegetation (NDVI)</td><td>${num(p.ndvi_mean, 2)}</td></tr>
        <tr><td>Built-up share 2023</td><td>${num(p.built_share_2023_pct, 0)}%</td></tr>
        <tr><td>Built-up added 2017–23</td><td>${int(p.built_added_2017_2023_ha)} ha</td></tr>
        <tr><td>Heat debt 2017–23</td><td>${num(p.heat_debt_c_ha, 0)} °C·ha</td></tr></table></div>`;
    },

    renderPriority() {
      const rows = HP.vectors.priority.features.map(f => f.properties).sort((a, b) => a.rank - b.rank).slice(0, 10);
      const box = $("#m-priority");
      box.innerHTML = `<table class="tbl"><thead><tr><th>#</th><th>District</th><th class="num">ha</th><th class="num">Residents</th><th class="num">Anomaly</th><th class="num">NDVI</th></tr></thead>
        <tbody>${rows.map(r => `<tr class="click" data-rank="${r.rank}"><td>${r.rank}</td><td>${esc(r.district)}</td><td class="num">${int(r.area_ha)}</td>
          <td class="num">${int(r.residents)}</td><td class="num">${sgn(r.anomaly_c)} °C</td><td class="num">${num(r.ndvi, 2)}</td></tr>`).join("")}</tbody></table>`;
      $$("tr.click", box).forEach(tr => { tr.onclick = () => {
        const f = HP.vectors.priority.features.find(x => String(x.properties.rank) === tr.dataset.rank);
        this.show.priority = true;
        $('#p-map [data-shape="priority"]').checked = true;
        setShapes(this.show);
        if (f) map.fitBounds(L.geoJSON(f).getBounds(), { padding: [40, 40], maxZoom: 15 });
      }; });
    },

    chart(name) {
      if (name === "factors" && MODEL.factors) {
        const F = MODEL.factors.slice().sort((a, b) => Math.abs(b.ols_c_per_sd) - Math.abs(a.ols_c_per_sd));
        const label = { ndvi: "Vegetation (NDVI)", dist_center_km: "Distance to centre", water_dist_km: "Distance to water", albedo: "Albedo",
          elevation_m: "Elevation", pop_density: "Population density", built_pct: "Built-up share" };
        const lo = Math.min(...F.map(f => f.ols_ci_low)), hi = Math.max(...F.map(f => f.ols_ci_high));
        CH.bars($("#m-factors"), {
          x: [Math.floor(lo * 2) / 2, Math.max(0.5, Math.ceil(hi * 2) / 2)], labelWidth: 132, xFmt: v => sgn(v, 1),
          xLabel: "°C per 1 standard deviation, all 7 together (95% CI)",
          items: F.map(f => ({ label: label[f.factor] || f.factor, v: f.ols_c_per_sd, lo: f.ols_ci_low, hi: f.ols_ci_high,
            color: f.ols_c_per_sd > 0 ? "#d6604d" : "#4393c3",
            html: `<b>${esc(f.label)}</b><br>${sgn(f.ols_c_per_sd, 2)} °C per SD (${sgn(f.ols_ci_low, 2)} … ${sgn(f.ols_ci_high, 2)})<br>
              ${sgn(f.ols_c_per_unit, 2)} °C ${esc(f.unit)}<br>Spearman ρ ${sgn(f.spearman_rho, 2)} · SHAP ${num(f.shap_mean_abs_c, 2)} °C` })),
        });
        const fm = MODEL.factorModels || [];
        $("#m-factors-note").innerHTML = `${int((fm[0] || {}).n_cells)} cells of 90 m. ${fm.map(m => `${esc(m.model)}: cross-validated R² ${num(m.cv_r2, 2)}`).join("; ")}
          (${esc((fm[0] || {}).cv || "")}). Once vegetation is known, built-up share adds little: its effect runs mostly through the greenery it replaces.`;
      }
      if (name === "stability" && MODEL.stability && MODEL.stability.length) {
        const st = MODEL.stability;
        CH.line($("#m-stability"), {
          x: [st[0].year, st[st.length - 1].year], y: [0, 1], yTicks: [0, 0.25, 0.5, 0.75, 1], yFmt: v => pct(v), height: 200,
          xTicks: st.map(r => r.year).filter(y => y % 2 === 0),
          series: [
            { name: "Overlap with the previous year (Jaccard)", color: "#3d3d3d",
              pts: st.filter(r => ok(r.jaccard_vs_previous_year)).map(r => [r.year, r.jaccard_vs_previous_year, `${r.year}: <b>${num(r.jaccard_vs_previous_year, 2)}</b> overlap with ${r.year - 1}`]) },
            { name: "Share of today's persistent hotspots already hot", color: "#0d9488",
              pts: st.map(r => [r.year, r.share_of_persistent_hot_this_year, `${r.year}: <b>${pct(r.share_of_persistent_hot_this_year)}</b> of today's hotspot area was hot`]) },
          ],
        });
        $("#m-stability-note").textContent = `Yearly hotspots: 90 m cells at least 1 SD above that summer's city mean. Median year-to-year overlap ${num(+S("hotspots.jaccard_years_median"), 2)}; the hotspots of today were already forming a decade ago and keep growing.`;
      }
    },

    enter() {
      showRaster(this.layer || null);
      setShapes(this.show);
      const l = LAYER[this.layer];
      mapLegend(l ? legendHTML(l.legend, l.label) : "");
    },
    leave() {
      if (this.hl) { map.removeLayer(this.hl); this.hl = null; }
      map.closePopup();
    },
    click(e) {
      const i = E.cellAt(e.latlng.lat, e.latlng.lng, G);
      if (i < 0) return;
      const a = anomAt(i), nd = ndviAt(i), f = fracAt(i);
      const hs = featureAt(HP.vectors.hotspots, e.latlng.lat, e.latlng.lng), pr = featureAt(HP.vectors.priority, e.latlng.lat, e.latlng.lng);
      L.popup({ maxWidth: 330 }).setLatLng(e.latlng).setContent(`<div class="pop"><h4>${esc(districtAt(i) || "Outside the 13 districts")}</h4>
        <table>
          <tr><td>Heat anomaly ${RECENT}</td><td><b>${a === null ? "–" : sgn(a) + " °C"}</b> vs city median</td></tr>
          <tr><td>Vegetation (NDVI)</td><td>${nd === null ? "–" : nd.toFixed(2)}</td></tr>
          <tr><td>Residents in this 90 m cell</td><td>${int(popAt(i))}</td></tr>
          <tr><td>Land cover 2023</td><td>${esc(mixText(f) || "–")}</td></tr>
        </table>${mixBar(f)}
        ${hs ? `<span class="tag hot">Persistent hotspot · ${int(hs.properties.area_ha)} ha · hot on ${pct(hs.properties.persistence)} of clear days</span>` : ""}
        ${pr ? `<span class="tag prio">Cooling priority area #${pr.properties.rank} · ${int(pr.properties.residents)} residents</span>` : ""}
        <br><a href="#receipt" class="go-receipt" data-cell="${i}">Make a Heat Receipt here →</a></div>`).openOn(map);
    },
  };

  // ------------------------------------------------------------------ screen 2: time machine
  const HEAT_YEARS = HP.layers.filter(l => /^anom\d{4}$/.test(l.id)).map(l => l.year);
  const TimeScreen = {
    year: HEAT_YEARS[HEAT_YEARS.length - 1], mode: "heat", cell: -1, timer: null, box: null, stories: [], drawn: false,

    init() {
      const sites = HP.vectors.sites ? HP.vectors.sites.features.map(f => f.properties) : [];
      const inCity = s => !!districtAt(E.cellAt(s.lat, s.lon, G));  // stories inside the 13 districts
      const pick = (tr, n) => sites.filter(s => s.transition === tr && inCity(s)).sort((a, b) => b.area_ha - a.area_ha).slice(0, n);
      this.stories = [...pick("crops->built", 3), ...pick("crops->water", 1), ...pick("crops->grass", 1)];
      const ev = (MODEL.eventStudy || []).filter(r => r.transition === "crops->built");
      $("#p-time").innerHTML = `
        <h2>${esc(copy("time.title", "Time machine"))}</h2>
        <p class="lead small">${esc(copy("time.intro"))}</p>
        <h3>This place</h3>
        <div id="t-info" class="small"></div>
        <div id="t-chart" class="chartbox"></div>
        <div id="t-strip" class="strip"></div>
        <div class="caption">Line: summer heat anomaly of the selected 90 m cell (°C vs the city median). Blocks: its land cover each year (IO LULC).</div>
        <h3>Real changes, 2017–2023</h3>
        <div id="t-stories">${this.stories.map((s, k) => {
          const i = E.cellAt(s.lat, s.lon, G);
          const dn = districtAt(i);
          return `<button class="story" data-k="${k}"><b>${esc(trLabel(s.transition))} · ${int(s.area_ha)} ha${dn ? " · " + esc(dn) : ""}</b>
            <span>measured ${sgn(s.observed_c)} °C · HeatPrint predicted ${sgn(s.predicted_c)} °C</span>${s.story ? `<br><span>${esc(s.story)}</span>` : ""}</button>`;
        }).join("") || `<p class="small muted">Run the validation stage to list real sites.</p>`}</div>
        <h3>What building on fields does, on average</h3>
        <div id="t-event" class="chartbox"></div>
        <div class="caption">${esc(copy("time.eventStudy"))}${ev.length ? ` ${int(Math.max(...ev.map(r => r.n)))} cells.` : ""}</div>`;
      $$("#t-stories .story").forEach(b => { b.onclick = () => this.pickStory(+b.dataset.k, true); });
      $("#t-year").addEventListener("input", e => this.setYear(+e.target.value));
      $("#t-play").onclick = () => this.play();
      $$("#t-mode button").forEach(b => { b.onclick = () => this.setMode(b.dataset.mode); });
    },

    years() { return this.mode === "heat" ? HEAT_YEARS : M.lulcYears; },

    setYear(y) {
      const ys = this.years();
      y = Math.max(ys[0], Math.min(ys[ys.length - 1], y));
      this.year = y;
      const r = $("#t-year");
      r.min = ys[0]; r.max = ys[ys.length - 1]; r.value = y;
      showRaster((this.mode === "heat" ? "anom" : "lulc") + y);
      const big = $("#year-big");
      big.hidden = false;
      big.innerHTML = `${y}<small>${this.mode === "heat" ? "Summer heat anomaly" : "Land cover"}</small>`;
      mapLegend(this.mode === "heat" ? legendHTML("anomaly", "Heat anomaly, °C vs city median") : legendHTML("lulc", "Land cover (IO LULC, 90 m majority)"));
      if (this.cell >= 0) this.renderCell();
      Heat3D.sync();
    },

    setMode(m) {
      this.mode = m;
      $$("#t-mode button").forEach(b => b.classList.toggle("on", b.dataset.mode === m));
      this.setYear(this.year);
    },

    play() {
      if (this.timer) { this.stop(); return; }
      $("#t-play").textContent = "❚❚";
      const ys = this.years();
      if (this.year >= ys[ys.length - 1]) this.setYear(ys[0]);
      this.timer = setInterval(() => {
        const ys2 = this.years(), k = ys2.indexOf(this.year);
        if (k < 0 || k >= ys2.length - 1) { this.stop(); return; }
        this.setYear(ys2[k + 1]);
      }, 900);
    },
    stop() {
      clearInterval(this.timer);
      this.timer = null;
      $("#t-play").textContent = "▶";
    },

    pickStory(k, fly) {
      const s = this.stories[k];
      if (!s) return;
      $$("#t-stories .story").forEach(b => b.classList.toggle("on", +b.dataset.k === k));
      const i = E.cellAt(s.lat, s.lon, G);
      if (i >= 0) this.select(i, fly);
    },

    select(i, fly) {
      this.cell = i;
      if (this.box) map.removeLayer(this.box);
      this.box = L.polygon(E.cellCorners(i, G), { pane: "cells", color: "#111", weight: 3, fill: false, interactive: false }).addTo(map);
      if (fly) map.flyTo(this.box.getBounds().getCenter(), 15, { duration: 0.8 });
      this.renderCell();
    },

    renderCell() {
      const i = this.cell;
      const ys = yearsAt(i), vals = ys.filter(ok);
      const x0 = M.years[0], x1 = M.years[M.years.length - 1];
      const box = $("#t-chart");
      CH.line(box, {
        x: [x0 - 0.5, x1 + 0.5], y: [Math.floor(Math.min(-1, ...vals)), Math.ceil(Math.max(1, ...vals))], height: 170,
        xTicks: M.years.filter(y => y % 2 === 0), yFmt: v => sgn(v, 0), yLabel: "°C vs city",
        series: [{ name: "This place", color: "#0d9488",
          pts: M.years.map((y, k) => [y, ys[k], `${y}: <b>${sgn(ys[k])} °C</b> vs city median`]).filter(p => ok(p[1])) }],
        vline: this.year,
      });
      const W = box.clientWidth || 380, ml = 44, mr = 12, span = x1 - x0 + 1;
      const xs = y => ml + (y - (x0 - 0.5)) / span * (W - ml - mr), bw = (W - ml - mr) / span - 3;
      const codes = lulcAt(i);
      $("#t-strip").innerHTML = M.lulcYears.map((y, k) => {
        const c = LULC[codes[k]];
        return `<div style="left:${xs(y) - bw / 2}px;width:${bw}px" title="${y}: ${esc(c ? c.label : "no data")}"><i style="background:${c ? c.color : "#eee"}"></i>’${String(y).slice(2)}</div>`;
      }).join("");
      const a = anomAt(i);
      $("#t-info").innerHTML = `<b>${esc(districtAt(i) || "Outside the 13 districts")}</b> · now ${a === null ? "–" : sgn(a) + " °C"} vs city · ${int(popAt(i))} residents
        <br><span class="muted">Land 2023: ${esc(mixText(fracAt(i)) || "–")}</span>`;
    },

    renderEvent() {
      const ev = (MODEL.eventStudy || []).filter(r => r.transition === "crops->built");
      if (!ev.length) return;
      const xs = ev.map(r => r.event_year), ys = ev.map(r => r.diff_c);
      CH.line($("#t-event"), {
        x: [Math.min(...xs), Math.max(...xs)], y: [Math.floor(Math.min(-1, ...ys)), Math.ceil(Math.max(...ys) + 0.3)], height: 200, vline: 0,
        xTicks: xs.filter(v => v % 2 === 0),
        xFmt: v => (v > 0 ? "+" : v < 0 ? MINUS : "") + Math.abs(v), yFmt: v => sgn(v, 0),
        xLabel: "years since buildings first appear in the land-cover map", yLabel: "°C vs matched fields",
        series: [{ name: "Fields → built-up", color: "#b2182b",
          pts: ev.map(r => [r.event_year, r.diff_c, `${r.event_year > 0 ? "+" : ""}${r.event_year} years: <b>${sgn(r.diff_c, 2)} °C</b><br>${int(r.n)} cells`]) }],
      });
    },

    enter() {
      $("#timebar").hidden = false;
      setShapes({ districts: true });
      if (!this.drawn) { this.renderEvent(); this.drawn = true; }
      this.setYear(this.year);
      if (this.cell >= 0) this.select(this.cell, false);
      else if (this.stories.length) this.pickStory(0, false);
    },
    leave() {
      this.stop();
      $("#timebar").hidden = true;
      $("#year-big").hidden = true;
      if (this.box) { map.removeLayer(this.box); this.box = null; }
    },
    click(e) {
      const i = E.cellAt(e.latlng.lat, e.latlng.lng, G);
      if (i < 0) return;
      $$("#t-stories .story").forEach(b => b.classList.remove("on"));
      this.select(i, false);
    },
    key(e) {
      if (e.key === " ") { e.preventDefault(); this.play(); }
      const ys = this.years(), k = ys.indexOf(this.year);
      if (e.key === "ArrowRight" && k < ys.length - 1) this.setYear(ys[k + 1]);
      if (e.key === "ArrowLeft" && k > 0) this.setYear(ys[k - 1]);
    },
  };

  // ------------------------------------------------------------------ screen 3: heat receipt
  const ENGINE_MODEL = { price: MODEL.price, priceDraws: MODEL.priceDraws, spill: MODEL.spill };
  const MAX_CELLS = 4000;
  const ReceiptScreen = {
    pts: [], closed: false, cells: [], R: null, meanF: null, preset: null, share: {}, sat: true, pending: -1, visited: false,
    polys: new Map(), sketch: L.layerGroup(), cellLayer: L.layerGroup(),
    band: L.polyline([], { pane: "cells", color: "#111", weight: 1.5, dashArray: "4 4", interactive: false }),

    init() {
      const presets = MODEL.presets || [];
      this.setShares(presets[0] ? presets[0].shares : { built: 1 });
      this.preset = presets[0] ? presets[0].id : "custom";
      $("#p-receipt").innerHTML = `
        <h2>${esc(copy("receipt.title", "Heat Receipt"))}</h2>
        <p class="lead small">${esc(copy("receipt.intro"))}</p>
        <h3>1 · The site</h3>
        <div class="btns">
          <button class="btn primary" id="r-new">✎ Draw a new site</button>
          <button class="btn" id="r-example">Example: fields in New Tashkent</button>
        </div>
        <div class="btns">
          <button class="btn" id="r-finish">Finish shape</button>
          <button class="btn" id="r-undo">Undo corner</button>
          <button class="btn" id="r-clear">Clear</button>
          <label class="opt small" style="margin-left:auto"><input type="checkbox" id="r-sat" checked>Satellite</label>
        </div>
        <p class="small muted" id="r-help"></p>
        <h3>2 · What it becomes</h3>
        <select class="sel" id="r-preset">${presets.map(pr => `<option value="${pr.id}">${esc(pr.label)}</option>`).join("")}<option value="custom">Custom mix (use the sliders)</option></select>
        <div id="r-sliders" style="margin-top:8px">${RC.map(k => `<div class="slider-row"><i style="background:${M.classColors[k]}"></i><span>${esc(SHORT[k])}</span>
          <input type="range" min="0" max="100" step="1" data-k="${k}"><b data-v="${k}"></b></div>`).join("")}</div>
        <h3>3 · The receipt</h3>
        <div id="r-card" class="receipt"></div>
        <div id="r-server" hidden></div>`;
      $("#r-new").onclick = () => this.clear();
      $("#r-clear").onclick = () => this.clear();
      $("#r-example").onclick = () => this.example();
      $("#r-finish").onclick = () => this.finish();
      $("#r-undo").onclick = () => { if (!this.closed) { this.pts.pop(); this.drawSketch(); } };
      $("#r-sat").onchange = e => { this.sat = e.target.checked; setBase(this.sat ? "Satellite" : "Streets"); };
      $("#r-preset").onchange = e => this.setPreset(e.target.value);
      $("#r-sliders").addEventListener("input", e => {
        const k = e.target.dataset.k;
        if (!k) return;
        this.moveShare(k, +e.target.value / 100);
        this.preset = "custom";
        $("#r-preset").value = "custom";
        this.syncSliders(k);
        this.schedule();
      });
      $("#r-preset").value = this.preset;
      this.syncSliders();
      this.help(copy("receipt.drawHelp"));
      this.card();
    },

    setShares(sh) {
      const tot = RC.reduce((s, k) => s + (sh[k] || 0), 0);
      for (const k of RC) this.share[k] = tot > 0 ? (sh[k] || 0) / tot : k === "built" ? 1 : 0;
    },
    moveShare(k, v) {  // set one class, rescale the others so the plan still sums to 100 %
      const others = RC.filter(c => c !== k);
      const rest = others.reduce((s, c) => s + this.share[c], 0);
      this.share[k] = v;
      for (const c of others) this.share[c] = rest > 1e-9 ? this.share[c] / rest * (1 - v) : (1 - v) / others.length;
    },
    syncSliders(active) {
      for (const k of RC) {
        const v = Math.round(this.share[k] * 100);
        if (k !== active) $(`#r-sliders input[data-k="${k}"]`).value = v;
        $(`#r-sliders b[data-v="${k}"]`).textContent = v + "%";
      }
    },
    setPreset(id) {
      const pr = (MODEL.presets || []).find(x => x.id === id);
      this.preset = id;
      if (pr) this.setShares(pr.shares);
      $("#r-preset").value = id;
      this.syncSliders();
      this.schedule();
    },
    help(msg) { $("#r-help").textContent = msg; },
    hint() {
      const h = $("#maphint");
      h.classList.remove("hot", "cool");
      if (current !== "receipt" || (this.closed && !this.R)) { h.hidden = true; return; }
      h.hidden = false;
      if (this.closed) {  // the bottom line on the map: on a projector the receipt total is below the fold
        const R = this.R, t = R.neutral_canopy_share;
        h.classList.add(R.onsite_c > 0.05 ? "hot" : R.onsite_c < -0.05 ? "cool" : "x");
        h.textContent = `${num(R.area_ha, 1)} ha · on site ${sgn(R.onsite_c)} °C · `
          + (R.onsite_c <= 0 ? "no canopy needed" : t === null ? "trees alone cannot offset it" : `${pct(t)} tree canopy keeps it heat-neutral`);
        return;
      }
      h.textContent = TOUCH ? (!this.pts.length ? "Tap the map to start drawing a site"
          : this.pts.length < 3 ? "Keep tapping to add corners" : "Tap the yellow corner or Finish shape")
        : !this.pts.length ? "Click on the map to start drawing a site"
        : this.pts.length < 3 ? "Keep clicking to add corners" : "Click the yellow corner or double-click to finish";
    },

    // drawing
    click(e) {
      if (this.closed) return;
      const pt = map.latLngToContainerPoint(e.latlng);
      const last = this.pts[this.pts.length - 1];
      if (last && map.latLngToContainerPoint(last).distanceTo(pt) < 6) return;
      if (this.pts.length >= 3 && map.latLngToContainerPoint(this.pts[0]).distanceTo(pt) < (TOUCH ? 24 : 12)) { this.finish(); return; }
      this.pts.push(e.latlng);
      this.drawSketch();
    },
    move(e) {
      if (!this.closed && this.pts.length) this.band.setLatLngs([this.pts[this.pts.length - 1], e.latlng]);
    },
    drawSketch() {
      this.sketch.clearLayers();
      this.band.setLatLngs([]);
      if (this.pts.length) {
        L.polyline(this.pts, { pane: "cells", color: "#111", weight: 2, interactive: false }).addTo(this.sketch);
        this.pts.forEach((p, k) => L.circleMarker(p, { pane: "cells", radius: k ? 4 : 7, color: "#111", weight: 2,
          fillColor: k ? "#fff" : "#ffd166", fillOpacity: 1, interactive: false }).addTo(this.sketch));
      }
      this.hint();
    },
    finish() {
      if (this.closed) return;
      if (this.pts.length < 3) { this.help("Add at least three corners first."); return; }
      const ll = this.pts.map(p => [p.lat, p.lng]);
      const cells = E.cellsInPolygon(ll, G).filter(hasLand);
      if (!cells.length) {
        const inside = ll.some(([la, lo]) => E.cellAt(la, lo, G) >= 0);
        this.help(inside ? "The site is smaller than one 90 m cell. Draw a larger one."
          : "That site is outside the study area (Tashkent + 1 km). Draw it inside the city.");
        return;
      }
      if (cells.length > MAX_CELLS) {
        this.help(`That covers ${int(cells.length * G.dx * G.dx / 1e4)} ha. The receipt is for projects up to ${int(MAX_CELLS * G.dx * G.dx / 1e4)} ha; draw a smaller site.`);
        return;
      }
      this.setSite(ll, cells);
    },
    clear() {
      this.pts = []; this.closed = false; this.cells = []; this.R = null; this.polys = new Map();
      this.sketch.clearLayers(); this.cellLayer.clearLayers(); this.band.setLatLngs([]);
      this.help(copy("receipt.drawHelp"));
      this.hint();
      this.card();
    },
    rectSite(r, c, w) {  // a w x w block of cells with top-left cell (r, c)
      r = Math.max(0, Math.min(G.ny - w, r));
      c = Math.max(0, Math.min(G.nx - w, c));
      const x0 = G.x0 + c * G.dx, y0 = G.y1 - r * G.dx, s = w * G.dx;
      const ll = [[x0, y0], [x0 + s, y0], [x0 + s, y0 - s], [x0, y0 - s]].map(([x, y]) => E.fromUTM(x, y));
      this.clear();
      const cells = E.cellsInPolygon(ll, G).filter(hasLand);
      if (!cells.length) { this.help("No mapped land around that point. Draw a site on the map instead."); return; }
      this.setSite(ll, cells);
      map.fitBounds(L.latLngBounds(ll).pad(2.2));
    },
    example() {  // the 7 x 7 block (about 40 ha) with the most irrigated land in New Tashkent
      const code = +Object.keys(DISTRICT).find(c => DISTRICT[c].properties.district === "New Tashkent") || 0;
      const k = RC.indexOf("irrigated"), w = 7, nx = G.nx, ny = G.ny;
      const sat = new Float64Array((nx + 1) * (ny + 1));
      for (let r = 0; r < ny; r++) {
        let row = 0;
        for (let c = 0; c < nx; c++) {
          row += D.frac[k * N + r * nx + c];
          sat[(r + 1) * (nx + 1) + c + 1] = sat[r * (nx + 1) + c + 1] + row;
        }
      }
      let best = -1, br = 0, bc = 0;
      for (let r = 0; r + w <= ny; r++) for (let c = 0; c + w <= nx; c++) {
        if (code && [[0, 0], [0, w - 1], [w - 1, 0], [w - 1, w - 1], [w >> 1, w >> 1]]
          .some(([dr, dc]) => D.district[(r + dr) * nx + c + dc] !== code)) continue;  // whole block inside the district
        const s = sat[(r + w) * (nx + 1) + c + w] - sat[r * (nx + 1) + c + w] - sat[(r + w) * (nx + 1) + c] + sat[r * (nx + 1) + c];
        if (s > best) { best = s; br = r; bc = c; }
      }
      this.setPreset("housing");
      this.rectSite(br, bc, w);
    },
    setSite(ll, cells) {
      this.closed = true;
      this.siteLL = ll;  // read by server.js (optional server mode)
      this.siteBounds = L.latLngBounds(ll);
      this.sketch.clearLayers();
      this.band.setLatLngs([]);
      this.cellLayer.clearLayers();
      this.polys = new Map();
      this.cells = cells;
      this.meanF = RC.map((_, k) => cells.reduce((s, i) => s + D.frac[k * N + i], 0) / cells.length / 200);
      this.R = this.compute();
      if (!this.R) { this.cells = []; this.closed = false; return; }
      const style = { pane: "cells", stroke: false, fillOpacity: 0, interactive: false };
      for (const nb of this.R.neighbours) this.polys.set(nb.i, L.polygon(E.cellCorners(nb.i, G), style).addTo(this.cellLayer));
      for (const i of cells) this.polys.set(i, L.polygon(E.cellCorners(i, G), style).addTo(this.cellLayer));
      L.polygon(ll, { pane: "cells", color: "#111", weight: 2.5, dashArray: "6 4", fill: false, interactive: false }).addTo(this.cellLayer);
      this.help(`Site: ${int(cells.length)} cells of 90 m. Change the plan below; press “Draw a new site” to start over.`);
      this.hint();
      this.update();
    },

    // receipt
    compute() {
      try {
        return E.receipt(this.cells, fracAt, popAt, this.share, ENGINE_MODEL, G.nx, G.ny, G.dx);
      } catch (err) {
        this.help("Could not compute the receipt: " + err.message);
        return null;
      }
    },
    schedule() {
      if (this.raf) return;
      this.raf = requestAnimationFrame(() => { this.raf = 0; this.update(); });
    },
    update() {
      if (!this.cells.length) { this.card(); return; }
      const R = this.compute();
      if (!R) return;
      this.R = R;
      this.cells.forEach((i, j) => { const pl = this.polys.get(i); if (pl) pl.setStyle({ fillColor: receiptColor(R.cellDelta[j]), fillOpacity: 0.85 }); });
      for (const nb of R.neighbours) {
        const pl = this.polys.get(nb.i);
        if (!pl) continue;
        const a = Math.abs(nb.delta);
        pl.setStyle({ fillColor: receiptColor(nb.delta), fillOpacity: a < 0.05 ? 0 : Math.min(0.8, a / 1.2) });
      }
      this.card();
      this.hint();
    },
    evidence() {
      const pl = MODEL.priceList || [];
      const cb = pl.find(r => r.transition === "crops->built"), cw = pl.find(r => r.transition === "crops->water");
      const bt = valRow("back-test, all sites", "HeatPrint");
      return [
        cb ? `Built-up: measured on ${int(cb.area_ha)} ha of fields built over in 2017–2023 against matched fields that stayed fields, ${sgn(cb.effect_c, 2)} °C (95% CI ${sgn(cb.ci_low, 2)} … ${sgn(cb.ci_high, 2)}), ${sgn(cb.per_full_cell_c, 2)} °C for a fully converted cell.` : "",
        `Trees and dry land: ${num(MODEL.eta, 1)} °C per +1 NDVI, fitted where land cover did not change.`,
        cw ? `Water: measured on ${int(cw.area_ha)} ha of new water.` : "",
        "Neighbour lines follow the measured spill-over around new built-up land.",
        bt.rmse_c ? `Back-tested on ${int(bt.n)} real sites the model never saw: typical error ±${num(bt.rmse_c, 1)} °C, bias ${sgn(bt.bias_c, 1)} °C.` : "",
        copy("receipt.footer"),
      ].filter(Boolean).map(esc).join(" ");
    },
    card() {
      const el = $("#r-card"), R = this.R;
      if (!R || !this.cells.length) {
        el.innerHTML = `<div class="r-empty">Draw a site on the map, or try the example,<br>to print its heat receipt.</div>`;
        return;
      }
      const P = MODEL.price, F = this.meanF, plan = RC.map(k => this.share[k]);
      const items = RC.map((k, j) => ({ k, d: plan[j] - F[j], p: P[k] })).filter(it => Math.abs(it.d) >= 0.005);
      const counts = {};
      for (const i of this.cells) { const d = districtAt(i) || "outside city limits"; counts[d] = (counts[d] || 0) + 1; }
      const dname = Object.entries(counts).sort((a, b) => b[1] - a[1]).map(x => x[0]).slice(0, 2).join(", ");
      const t = R.neutral_canopy_share;
      const neutral = R.onsite_c <= 0
        ? `<div class="r-row"><span>This plan does not warm the site.</span><span>no canopy needed</span></div>`
        : t === null ? `<div class="r-row"><span>Trees alone cannot offset this plan.</span><span>—</span></div>`
        : `<div class="r-total green"><span>TO STAY HEAT-NEUTRAL</span><span class="big">${pct(t)} canopy</span></div>
           <div class="r-row"><span>≈ trees (50 m² crown each)</span><span>${int(R.neutral_trees)}</span></div>
           <div class="r-note">tree cover on ${pct(t)} of the site, taken evenly from the plan</div>`;
      const alts = (MODEL.presets || []).map(pr => ({ id: pr.id, label: pr.label,
        v: RC.reduce((s, k, j) => s + P[k] * ((pr.shares[k] || 0) - F[j]), 0) }));
      const cls = R.onsite_c > 0.05 ? "hot" : R.onsite_c < -0.05 ? "cool" : "";
      el.innerHTML = `
        <div class="r-head">HEAT RECEIPT</div>
        <div class="r-sub">HeatPrint · Tashkent · summer surface temperature</div>
        <div class="r-row"><span>Site</span><span>${num(R.area_ha, 1)} ha · ${int(R.cells)} cells</span></div>
        <div class="r-row"><span>District</span><span>${esc(dname)}</span></div>
        <div class="r-row"><span>Residents on site</span><span>${int(R.residents_onsite)}</span></div>
        <div class="r-sep"></div>
        <div class="mixrow"><span>Today</span>${mixBar(F)}</div>
        <div class="mixrow"><span>Plan</span>${mixBar(plan)}</div>
        <div class="r-sep"></div>
        <div class="r-sec">CHANGE × PRICE</div>
        ${items.map(it => `<div class="r-row"><span>${esc(SHORT[it.k])} ${sgn(it.d * 100, 0)}% × ${sgn(it.p, 2)}</span><span>${sgn(it.d * it.p, 2)} °C</span></div>`).join("")
          || `<div class="r-row"><span>No change in land cover</span><span>0.00 °C</span></div>`}
        <div class="r-sep"></div>
        <div class="r-total ${cls}"><span>ON-SITE CHANGE</span><span class="big">${sgn(R.onsite_c)} °C</span></div>
        ${ok(R.onsite_lo_c) ? `<div class="r-note">90% range ${sgn(R.onsite_lo_c)} … ${sgn(R.onsite_hi_c)} °C (price uncertainty)</div>` : ""}
        <div class="r-sep"></div>
        <div class="r-sec">AROUND THE SITE</div>
        ${E.NEAR_BANDS.map(([a, b], j) => `<div class="r-row"><span>${a}–${b} m away</span><span>${sgn(R.near_c[j], 2)} °C</span></div>`).join("")}
        <div class="r-row"><span>Neighbourhood changed ≥ 0.1 °C</span><span>${num(R.affected_ha, 0)} ha</span></div>
        <div class="r-row"><span>Residents on site and there</span><span>${int(R.residents_affected)}</span></div>
        <div class="r-sep"></div>
        ${neutral}
        <div class="r-sep"></div>
        <div class="r-sec">SAME SITE, OTHER PLANS</div>
        ${alts.map(a => `<div class="r-row r-alt${a.id === this.preset ? " on" : ""}" data-p="${a.id}"><span>${esc(a.label)}</span><span>${sgn(a.v)} °C</span></div>`).join("")}
        <div class="r-sep"></div>
        <div class="r-foot">${this.evidence()}</div>
        <div class="barcode"></div><div class="r-id">THANK YOU FOR PLANNING COOLER</div>`;
      $$(".r-alt", el).forEach(r => { r.onclick = () => this.setPreset(r.dataset.p); });
      document.dispatchEvent(new CustomEvent("hp:receipt"));  // server.js listens (optional server mode)
    },

    enter() {
      showRaster(null);
      setShapes({ districts: true });
      this.sketch.addTo(map);
      this.cellLayer.addTo(map);
      this.band.addTo(map);
      map.doubleClickZoom.disable();
      this.prevBase = baseName;
      if (this.sat) setBase("Satellite");
      mapLegend(deltaLegend("Change in summer surface temperature", "on site and around", 2));
      if (this.pending >= 0) {
        const i = this.pending;
        this.pending = -1;
        this.rectSite(Math.floor(i / G.nx) - 2, (i % G.nx) - 2, 5);
      } else if (!this.visited) this.example();
      else if (this.closed && this.siteBounds) map.fitBounds(this.siteBounds.pad(1.2), { animate: false });  // back to the site
      this.visited = true;
      this.hint();
    },
    leave() {
      map.removeLayer(this.sketch);
      map.removeLayer(this.cellLayer);
      map.removeLayer(this.band);
      map.doubleClickZoom.enable();
      $("#maphint").hidden = true;
      setBase(this.prevBase || "Streets");
    },
    key(e) {
      if (e.key === "Enter") this.finish();
      if (e.key === "Escape" && !this.closed) this.clear();  // cancels a drawing; a finished site stays (Clear removes it)
    },
  };

  // ------------------------------------------------------------------ screen 4: proof
  const SCATTER = [
    { id: "predicted_c", label: "HeatPrint", model: "HeatPrint (natural", color: "#0d9488" },
    { id: "snapshot_c", label: "Snapshot: land cover", model: "Snapshot model, land cover (", color: "#4b5563" },
    { id: "snapshot_ndvi_c", label: "Snapshot: + NDVI", model: "Snapshot model, land cover +", color: "#4b5563" },
    { id: "price_only_c", label: "Prices only", model: "HeatPrint, class prices", color: "#4b5563" },
  ];
  const ProofScreen = {
    model: "predicted_c", drawn: false, view: "sites", siteLayer: null, zoneLayer: null, zoneById: {},

    init() {
      const bt = valRow("back-test, all sites", "HeatPrint (natural"), sn = valRow("back-test, all sites", "Snapshot model, land cover (");
      const sn2 = valRow("back-test, all sites", "Snapshot model, land cover +");
      const fake = valRow("placebo: random stable crops"), ho = valRow("held-out scene", "map"), hh = valRow("held-out scene", "hotspots");
      const eta = valRow("consistency");
      const sites = HP.vectors.sites ? HP.vectors.sites.features : [];
      this.siteLayer = L.layerGroup(sites.map(f => {
        const s = f.properties;
        return L.circleMarker([s.lat, s.lon], { pane: "cells", radius: Math.min(10, 3 + Math.sqrt(s.area_ha) * 0.6), color: "#fff", weight: 1,
          fillColor: deltaColor(s.observed_c), fillOpacity: 0.92 })
          .bindPopup(`<div class="pop"><h4>${esc(trLabel(s.transition))}</h4><table>
            <tr><td>Area</td><td>${num(s.area_ha, 1)} ha</td></tr>
            <tr><td>Measured change</td><td><b>${sgn(s.observed_c)} °C</b></td></tr>
            <tr><td>HeatPrint predicted</td><td>${sgn(s.predicted_c)} °C</td></tr>
            <tr><td>Snapshot, land cover</td><td>${sgn(s.snapshot_c)} °C</td></tr>
            <tr><td>Snapshot + NDVI</td><td>${sgn(s.snapshot_ndvi_c)} °C</td></tr></table></div>`);
      }));
      const BZ = HP.vectors.benchmarks && HP.vectors.benchmarks.features && HP.vectors.benchmarks.features.length ? HP.vectors.benchmarks : null;
      if (BZ) {
        this.zoneLayer = L.geoJSON(BZ, { pane: "shapes",
          style: f => { const p = f.properties, c = p.expected === "hot" ? "#b2182b" : "#2166ac";
            return { color: c, weight: 2.2, opacity: 1, fillColor: c, fillOpacity: 0.18, dashArray: p.as_expected ? null : "6 4" }; },
          onEachFeature: (f, lyr) => {
            this.zoneById[f.properties.zone_id] = lyr;
            lyr.bindTooltip(this.zoneHTML(f.properties), { sticky: true });
          } });
      }
      const rp = MODEL.receiptPrices || [];
      $("#p-proof").innerHTML = `
        <h2>${esc(copy("proof.title", "Why trust the receipt"))}</h2>
        <p class="lead small">${esc(copy("proof.intro"))}</p>
        <div class="facts">
          <div class="fact"><b>±${num(bt.rmse_c, 1)} °C</b><span>typical error on ${int(bt.n)} unseen real sites (land-cover snapshot models: ±${num(sn.rmse_c, 1)} °C)</span></div>
          <div class="fact"><b>${sgn(fake.effect_c, 2)} °C</b><span>effect of a fake treatment on unchanged fields (should be 0)</span></div>
          <div class="fact"><b>r = ${num(ho.r, 2)}</b><span>our heat map vs a hot day kept out of all calculations</span></div>
        </div>

        <h3>1 · Back-test on places that really changed</h3>
        <p class="small">Each of ${int(bt.n)} patches that changed land cover in 2017–2023 was predicted with prices re-estimated <b>without</b> it
          (5 spatial folds, 600 m buffer), from its land-cover change and its greenness afterwards. Measured: its warming against matched unchanged cells.
          Hover a point; the map shows every site, coloured by measured change.</p>
        <div class="seg" id="pf-model">${SCATTER.map(s => `<button data-m="${s.id}"${s.id === this.model ? ' class="on"' : ""}>${esc(s.label)}</button>`).join("")}</div>
        <div class="two" style="margin-top:8px">
          <div id="pf-scatter" class="chartbox"></div>
          <div id="pf-metrics"></div>
        </div>
        <p class="caption">The land-cover snapshot model, the way most heat simulators work, under-predicts warming by ${num(-sn.bias_c, 1)} °C.
          A snapshot model that also sees NDVI is a strong machine-learning baseline with error ±${num(sn2.rmse_c, 1)} °C, but it still under-predicts
          (bias ${sgn(sn2.bias_c, 1)} °C) and gives no causal price, uncertainty or spill-over. HeatPrint is unbiased (${sgn(bt.bias_c, 1)} °C).</p>

        <h3>2 · Placebo tests: fake changes show nothing</h3>
        <div id="pf-placebo" class="chartbox"></div>
        <p class="caption">Same difference-in-differences, applied where nothing happened. Bars: estimate; whiskers: 95% block-bootstrap interval.
          The pre-trend test looks at sites built in 2021–23 before any building.</p>

        <h3>3 · The price list (measured, not assumed)</h3>
        <div id="pf-prices" class="chartbox"></div>
        <p class="caption">Difference-in-differences: summer anomaly change 2014–17 → 2024–26 of cells where ≥ 50% of the land changed,
          minus 5 matched cells ≥ 600 m from any change; 95% CI from a 2 km block bootstrap.</p>
        <table class="tbl"><thead><tr><th>Receipt class</th><th class="num">°C per full cell</th><th class="num">90% range</th><th>Source</th></tr></thead>
          <tbody>${rp.map(r => `<tr><td><span class="sw" style="background:${M.classColors[r.receipt_class]}"></span>${esc(SHORT[r.receipt_class] || r.receipt_class)}</td>
            <td class="num">${sgn(r.price_c_per_cell, 2)}</td><td class="num">${sgn(r.ci_low, 2)} … ${sgn(r.ci_high, 2)}</td><td class="small">${esc(prettySource(r.source))}</td></tr>`).join("")}</tbody></table>
        <p class="caption">Relative to irrigated green (fields, lawns). A receipt line = change in a class's share × its price.</p>

        <h3>4 · How far the heat spreads</h3>
        <div id="pf-spill" class="chartbox"></div>
        <p class="caption">Warming of unchanged cells by distance from fields that were built over, against unchanged cells more than 1 km from any change.</p>

        <h3>5 · A hot day the model never saw</h3>
        <p class="small">${esc(M.scenes.heldOut)}${ok(M.scenes.heldOutMedianC) ? ` (city median ${num(M.scenes.heldOutMedianC)} °C, the ${ordinal(M.scenes.heldOutRank)} hottest of ${M.scenes.total} clear scenes)` : ""} was kept out of every calculation. Our ${esc(RECENT)} anomaly map matches that day's pattern with r = ${num(ho.r, 2)}.
          ${pct(hh.precision)} of our persistent hotspot area was hot that day (city-wide: ${pct(hh.base_rate)}), and our hotspots hold ${pct(hh.recall)} of that day's hot area.</p>
        <div class="btns"><button class="btn" id="pf-day">Show that day on the map</button></div>

        <h3>6 · Two ways to price greenery agree</h3>
        <p class="small">${num(eta.effect_c, 1)} °C per +1 NDVI (95% CI ${num(eta.ci_low, 1)} … ${num(eta.ci_high, 1)}) where land cover did not change;
          ${esc((eta.note || "").replace("converted cells:", "on converted cells:").replace(/-/g, MINUS))} °C. Trees and dry land on the receipt use this number.</p>
        ${BZ ? this.benchHTML(BZ) : ""}`;
      $$("#pf-model button").forEach(b => { b.onclick = () => {
        this.model = b.dataset.m;
        $$("#pf-model button").forEach(x => x.classList.toggle("on", x === b));
        this.scatter();
      }; });
      $("#pf-day").onclick = () => this.setView(this.view === "day" ? "sites" : "day");
      if (BZ) {
        $("#pf-zones").onclick = () => this.setView(this.view === "zones" ? "sites" : "zones");
        $$("#pf-bench-x [data-z]").forEach(a => { a.onclick = () => this.showZone(a.dataset.z); });
      }
    },

    zoneHTML(p) {
      return `<b>${esc(p.name)}</b> · ${esc(p.zone_id)}<br>${esc(p.source)} · ${num(p.area_ha, 1)} ha · ${esc(p.district || "")}<br>
        expected ${esc(p.expected)} · anomaly <b>${sgn(p.anomaly_c)} °C</b>${p.as_expected ? "" : " · <b>not as expected</b>"}`;
    },
    benchHTML(BZ) {
      const Z = BZ.features.map(f => f.properties), bv = valRow("benchmark zones");
      const good = Z.filter(z => z.as_expected).length, bad = Z.filter(z => !z.as_expected);
      const avg = xs => (xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : null);
      const mean = (e, k) => (ok(bv[k]) ? bv[k] : avg(Z.filter(z => z.expected === e && ok(z.anomaly_c)).map(z => z.anomaly_c)));
      const nOf = e => Z.filter(z => z.expected === e).length;
      return `<h3>${esc(copy("proof.benchTitle", "7 · Places everyone knows"))}</h3>
        <div class="facts three">
          <div class="fact"><b>${good} of ${Z.length}</b><span>OSM zones as expected (hot zones above the city median, cool zones below)</span></div>
          <div class="fact hot"><b>${sgn(mean("hot", "hot_mean_c"))} °C</b><span>mean of the ${nOf("hot")} hot zones</span></div>
          <div class="fact cool"><b>${sgn(mean("cool", "cool_mean_c"))} °C</b><span>mean of the ${nOf("cool")} cool zones</span></div>
        </div>
        <p class="small">${esc(copy("proof.benchIntro"))}</p>
        <div id="pf-bench" class="chartbox"></div>
        <div id="pf-bench-x" class="small">${ok(bv.pairs_ordered_pct) ? `In ${num(bv.pairs_ordered_pct, 0)}% of hot–cool pairs the hot zone is the hotter one. ` : ""}${bad.length
          ? `${esc(copy("proof.benchStrict"))} ${bad.map(z => `<a class="zlink" data-z="${esc(z.zone_id)}">${esc(z.name)} (${esc(z.zone_id)}, ${esc(z.district || "")}): ${sgn(z.anomaly_c)} °C, expected ${esc(z.expected)}</a>`).join("; ")}.`
          : "Every hot zone is hotter than every cool zone."}</div>
        <div class="btns"><button class="btn" id="pf-zones">Show the zones on the map</button></div>
        <p class="caption">${esc(copy("proof.benchCredit"))}</p>`;
    },
    benchChart() {
      const BZ = HP.vectors.benchmarks;
      if (!BZ || !this.zoneLayer || !$("#pf-bench")) return;
      const Z = BZ.features.map(f => f.properties).filter(z => ok(z.anomaly_c));
      if (!Z.length) return;
      const xs = Z.map(z => z.anomaly_c), lo = Math.floor(Math.min(-1, ...xs)) - 0.5, hi = Math.ceil(Math.max(1, ...xs)) + 0.5;
      const ticks = [];
      for (let v = Math.ceil(lo / 2) * 2; v <= hi; v += 2) ticks.push(v);
      CH.scatter($("#pf-bench"), {
        x: [lo, hi], y: [-0.6, 1.6], height: 150, xTicks: ticks, yTicks: [0, 1], vline: 0,
        xFmt: v => sgn(v, 0), yFmt: v => (v === 1 ? "Hot" : v === 0 ? "Cool" : ""), xLabel: "mean 2022–2026 anomaly of the zone, °C vs city median",
        pts: Z.map((z, k) => {
          const c = z.expected === "hot" ? "#b2182b" : "#2166ac";
          return { x: z.anomaly_c, y: (z.expected === "hot" ? 1 : 0) + ((k * 37) % 11 / 10 - 0.5) * 0.5,
            size: Math.min(9, 3 + Math.sqrt(z.area_ha) * 0.45), color: z.as_expected ? c : "#fff", stroke: z.as_expected ? null : c,
            fillOpacity: z.as_expected ? 0.7 : 1, html: this.zoneHTML(z), onClick: () => this.showZone(z.zone_id) };
        }),
      });
    },
    showZone(id) {
      const lyr = this.zoneById[id];
      if (!lyr) return;
      CH.hideTip();
      this.zoneLayer.eachLayer(l => l.closeTooltip());
      if (this.view !== "zones") this.setView("zones");
      map.fitBounds(lyr.getBounds(), { padding: [60, 60], maxZoom: 15 });
      lyr.openTooltip(lyr.getBounds().getCenter());
    },

    scatter() {
      const s = SCATTER.find(x => x.id === this.model);
      const sites = (HP.vectors.sites ? HP.vectors.sites.features : []).map(f => f.properties).filter(p => ok(p[s.id]) && ok(p.observed_c));
      const all = sites.flatMap(p => [p.observed_c, p.predicted_c, p.snapshot_c, p.snapshot_ndvi_c]).filter(ok).sort((a, b) => a - b);
      const q = f => all[Math.min(all.length - 1, Math.max(0, Math.round(f * (all.length - 1))))];
      const lo = Math.floor(q(0.005)), hi = Math.ceil(q(0.995));
      const inR = v => v >= lo && v <= hi;
      const step = hi - lo > 10 ? 3 : 2, ticks = [];
      for (let v = Math.ceil(lo / step) * step; v <= hi; v += step) ticks.push(v);
      CH.scatter($("#pf-scatter"), {
        x: [lo, hi], y: [lo, hi], diag: true, height: 280, xFmt: v => sgn(v, 0), yFmt: v => sgn(v, 0), xTicks: ticks, yTicks: ticks,
        xLabel: `predicted by ${s.label}, °C`, yLabel: "measured, °C",
        pts: sites.filter(p => inR(p[s.id]) && inR(p.observed_c)).map(p => ({ x: p[s.id], y: p.observed_c, color: s.color,
          size: Math.min(8, 2.5 + Math.sqrt(p.area_ha) * 0.45),
          html: `<b>${esc(trLabel(p.transition))}</b> · ${num(p.area_ha, 1)} ha<br>measured ${sgn(p.observed_c)} °C · predicted ${sgn(p[s.id])} °C` })),
      });
      const rows = VAL.filter(r => r.test.startsWith("back-test"));
      const get = (m, t) => rows.find(r => r.model.startsWith(m.model) && r.test.startsWith(t)) || {};
      $("#pf-metrics").innerHTML = `<table class="tbl"><thead><tr><th>Model</th><th class="num">RMSE</th><th class="num">Bias</th><th class="num">r</th></tr></thead><tbody>
        ${SCATTER.map(m => { const a = get(m, "back-test, all sites"); return `<tr class="${m.id === this.model ? "best" : ""}"><td>${esc(m.label)}</td>
          <td class="num">${num(a.rmse_c, 2)}</td><td class="num">${sgn(a.bias_c, 2)}</td><td class="num">${num(a.r, 2)}</td></tr>`; }).join("")}
        ${(() => { const z = rows.find(r => r.model === "Zero change" && r.test.startsWith("back-test, all")) || {};
          return `<tr><td>No change</td><td class="num">${num(z.rmse_c, 2)}</td><td class="num">${sgn(z.bias_c, 2)}</td><td class="num">–</td></tr>`; })()}
        </tbody></table>
        <p class="caption">All ${int((rows[0] || {}).n)} sites, °C. Sites ≥ 4 ha (${int((get(SCATTER[0], "back-test, sites") || {}).n)}): HeatPrint RMSE
          ${num(get(SCATTER[0], "back-test, sites").rmse_c, 2)}, r ${num(get(SCATTER[0], "back-test, sites").r, 2)}.</p>`;
    },

    charts() {
      this.scatter();
      const cb = (MODEL.priceList || []).find(r => r.transition === "crops->built") || {};
      const pls = VAL.filter(r => r.test.startsWith("placebo"));
      const plLabel = t => (t.includes("pre-trend") ? "Before building (pre-trend)" : t.includes("crops") ? "Fake: unchanged fields"
        : t.includes("built") ? "Fake: unchanged built-up" : t);
      CH.bars($("#pf-placebo"), {
        x: [-0.5, Math.ceil((cb.ci_high || 4) + 0.5)], labelWidth: 170, xFmt: v => sgn(v, 1), xLabel: "°C",
        items: [{ label: "Real: fields → built-up", v: cb.effect_c, lo: cb.ci_low, hi: cb.ci_high, color: "#b2182b",
          html: `<b>Real effect</b><br>${sgn(cb.effect_c, 2)} °C (${sgn(cb.ci_low, 2)} … ${sgn(cb.ci_high, 2)})` }]
          .concat(pls.map(r => ({ label: plLabel(r.test), v: r.effect_c, lo: r.ci_low, hi: r.ci_high, color: "#9ca3af",
            html: `<b>${esc(r.test)}</b><br>${sgn(r.effect_c, 2)} °C (${sgn(r.ci_low, 2)} … ${sgn(r.ci_high, 2)}), n ${int(r.n)}` }))),
      });
      const pl = MODEL.priceList || [];
      const lo = Math.min(0, ...pl.map(r => r.ci_low)), hi = Math.max(...pl.map(r => r.ci_high));
      CH.bars($("#pf-prices"), {
        x: [Math.floor(lo), Math.ceil(hi)], labelWidth: 170, xFmt: v => sgn(v, 0), xLabel: "°C, measured effect of the change (95% CI)",
        items: pl.map(r => ({ label: trLabel(r.transition), v: r.effect_c, lo: r.ci_low, hi: r.ci_high,
          color: M.classColors[DEST_CLASS[r.to] || "built"],
          html: `<b>${esc(trLabel(r.transition))}</b><br>${sgn(r.effect_c, 2)} °C (${sgn(r.ci_low, 2)} … ${sgn(r.ci_high, 2)})<br>
            ${int(r.area_ha)} ha · ${int(r.n_cells)} cells · ${int(r.n_blocks)} blocks<br>naive before/after: ${sgn(r.naive_c, 2)} °C` })),
      });
      const sp = MODEL.spillover || [];
      if (sp.length) {
        CH.line($("#pf-spill"), {
          x: [0, Math.max(...sp.map(r => r.distance_mid_m)) + 45], y: [Math.min(0, ...sp.map(r => r.ci_low)), Math.ceil(Math.max(...sp.map(r => r.ci_high)) * 2) / 2],
          height: 210, xLabel: "distance from new built-up land, m", yLabel: "°C", yFmt: v => sgn(v, 1),
          series: [{ name: "Spill-over", color: "#b2182b", band: sp.map(r => [r.distance_mid_m, r.ci_low, r.ci_high]),
            pts: sp.map(r => [r.distance_mid_m, r.effect_c, `${esc(r.distance_m)} m: <b>${sgn(r.effect_c, 2)} °C</b> (${sgn(r.ci_low, 2)} … ${sgn(r.ci_high, 2)})<br>${int(r.n_cells)} cells`]) }],
        });
      }
    },

    setView(v) {
      this.view = v;
      $("#pf-day").textContent = v === "day" ? "Show the back-test sites" : "Show that day on the map";
      if ($("#pf-zones")) $("#pf-zones").textContent = v === "zones" ? "Show the back-test sites" : "Show the zones on the map";
      this.enter();
    },

    enter() {
      const v = this.view;
      setShapes({ districts: true, hotspots: v === "day" });
      if (this.zoneLayer) { if (v === "zones") this.zoneLayer.addTo(map); else map.removeLayer(this.zoneLayer); }
      if (v === "zones") {
        showRaster("anomaly");
        map.removeLayer(this.siteLayer);
        mapLegend(`<b>Benchmark zones (OpenStreetMap)</b><div class="legend cats"><span><i style="background:#b2182b"></i>expected hot</span>
          <span><i style="background:#2166ac"></i>expected cool</span><span><i class="dash"></i>not as expected</span></div>
          ${legendHTML(LAYER.anomaly ? LAYER.anomaly.legend : "anomaly", "Under them: heat anomaly " + RECENT)}`);
      } else if (v === "day") {
        showRaster("heldout");
        map.removeLayer(this.siteLayer);
        mapLegend(legendHTML(LAYER.heldout ? LAYER.heldout.legend : "anomaly", `Unseen day ${M.scenes.heldOut}: heat anomaly`) + `<div class="small muted">Outlines: our persistent hotspots</div>`);
      } else {
        showRaster(null);
        this.siteLayer.addTo(map);
        mapLegend(deltaLegend("Back-test sites: measured change", "size = area"));
      }
      if (!this.drawn) { this.charts(); this.benchChart(); this.drawn = true; }
    },
    leave() {
      map.removeLayer(this.siteLayer);
      if (this.zoneLayer) map.removeLayer(this.zoneLayer);
      map.closePopup();
    },
  };

  // ------------------------------------------------------------------ navigation
  const SCREENS = { map: MapScreen, time: TimeScreen, receipt: ReceiptScreen, proof: ProofScreen };
  let current = null;
  function go(name) {
    if (!SCREENS[name]) name = "map";
    if (current === name) { setPanel(true); return; }  // tapping the open tab shows a collapsed sheet again
    if (current) SCREENS[current].leave();
    CH.hideTip();
    const prev = current;
    current = name;
    $$("#tabs button[data-screen]").forEach(b => b.classList.toggle("active", b.dataset.screen === name));
    $$("#panel > section").forEach(s => { s.hidden = s.dataset.screen !== name; });
    document.body.className = document.body.className.replace(/\bs-\w+/g, "").trim() + " s-" + name;
    setPanel(true);  // choosing a screen always shows its card
    $("#panel").scrollTop = 0;
    map.invalidateSize();
    // overview screens show the city: after a receipt site zoom, or when the panel width changed and the user has not moved
    if (name !== "receipt" && (prev === "receipt" || !moved)) fitCity();
    SCREENS[name].enter();
    Heat3D.sync();
    map.orbitScreen = name === "map" || name === "time";  // the receipt and the proof stay still
    if (location.hash !== "#" + name) history.replaceState(null, "", "#" + name);
  }
  $$("#tabs button[data-screen]").forEach(b => { b.onclick = () => go(b.dataset.screen); });
  // hide / show the card; until the user moves the map, the city is refitted to the space it leaves
  const dockBtn = $("#panel-toggle");
  function setPanel(open) {
    if (!dockBtn || open === !document.body.classList.contains("panel-off")) return;
    document.body.classList.toggle("panel-off", !open);
    const t = open ? "Hide panel" : "Show panel";
    dockBtn.title = t;
    dockBtn.setAttribute("aria-label", t);
    dockBtn.setAttribute("aria-expanded", String(open));
    setTimeout(() => { if (!moved && current !== "receipt") fitCity(); }, 280);
  }
  if (dockBtn) dockBtn.onclick = () => setPanel(document.body.classList.contains("panel-off"));
  // the phone sheet animates its height: refit once it has its final size
  const dockEl = $("#dock");
  let dockT = 0;
  const refitDock = () => {
    clearTimeout(dockT);
    dockT = setTimeout(() => {
      if (!NARROW() || moved || current === "receipt") return;
      if (map.gl && (map.gl.isEasing() || map.gl.isMoving())) { refitDock(); return; }  // let the 3D tilt finish
      fitCity();
    }, 200);
  };
  if (dockEl && window.ResizeObserver) new ResizeObserver(refitDock).observe(dockEl);
  map.on("click", e => { const s = SCREENS[current]; if (s.click) s.click(e); });
  map.on("mousemove", e => { if (current === "receipt") ReceiptScreen.move(e); });
  map.on("dblclick", () => { if (current === "receipt") ReceiptScreen.finish(); });
  document.addEventListener("click", e => {
    const a = e.target.closest && e.target.closest(".go-receipt");
    if (!a) return;
    e.preventDefault();
    map.closePopup();
    ReceiptScreen.pending = +a.dataset.cell;
    go("receipt");
  });
  document.addEventListener("keydown", e => {
    const t = e.target;
    if (About.isOpen()) { if (e.key === "Escape" || e.key === "?") { e.preventDefault(); About.close(); } return; }
    if (t.closest && t.closest("input, select, textarea")) return;
    if (e.key === "?") { About.open(); return; }
    if (t.closest && t.closest("button") && (e.key === " " || e.key === "Enter")) {
      if (!(current === "time" && e.key === " " && t.id !== "t-play")) return;  // Space = play on the time machine
      t.blur();
    }
    const k = { 1: "map", 2: "time", 3: "receipt", 4: "proof" }[e.key];
    if (k) { go(k); return; }
    const s = SCREENS[current];
    if (s.key) s.key(e);
  });
  window.addEventListener("hashchange", () => go(location.hash.slice(1)));

  // ------------------------------------------------------------------ about window
  const About = {
    el: $("#about"),
    isOpen() { return !!this.el && !this.el.hidden; },
    init() {
      const A = (window.HP_COPY || {}).about, btn = $("#about-open");
      if (!A || !this.el) { if (btn) btn.hidden = true; return; }
      $("#about-box").innerHTML = `
        <button class="modal-close" id="about-close" aria-label="Close">×</button>
        <h2 id="about-title">${esc(A.title)}</h2>
        <p class="lead">${esc(A.lead)}</p>
        <div class="steps">${(A.steps || []).map(([id, t, d], j) =>
          `<button class="step" data-go="${esc(id)}"><b><i>${j + 1}</i>${esc(t)}</b><span>${esc(d)}</span></button>`).join("")}</div>
        <h3>Challenge 3 items in this project</h3>
        <table class="tbl"><thead><tr><th>#</th><th>Item</th><th>Where to see it</th></tr></thead><tbody>${(A.items || []).map(([n, t, w, id]) =>
          `<tr><td>${esc(n)}</td><td>${esc(t)}</td><td>${id ? `<a data-go="${esc(id)}">${esc(w)}</a>` : esc(w)}</td></tr>`).join("")}</tbody></table>
        <h3>Data</h3>
        <table class="tbl"><tbody>${(A.data || []).map(([d, src]) => `<tr><td>${esc(d)}</td><td class="muted">${esc(src)}</td></tr>`).join("")}</tbody></table>
        <p class="modal-foot">${esc(A.keys || "")}</p>`;
      if (btn) btn.onclick = () => this.open();
      this.el.addEventListener("click", e => {
        if (e.target === this.el || e.target.closest("#about-close")) { this.close(); return; }
        const g = e.target.closest("[data-go]");
        if (g) { this.close(); go(g.dataset.go); }
      });
    },
    open() { if (!this.el || !$("#about-box").innerHTML) return; CH.hideTip(); this.el.hidden = false; $("#about-close").focus(); },
    close() {
      if (!this.el) return;
      this.el.hidden = true;
      try { localStorage.setItem("heatprint-about-seen", "1"); } catch (e) {}
    },
  };

  $("#tagline").textContent = copy("tagline");
  MapScreen.init();
  TimeScreen.init();
  ReceiptScreen.init();
  ProofScreen.init();
  const startHash = location.hash;  // before go() writes #map
  go(location.hash.slice(1) || "map");
  if (PHONE) setPanel(false);  // phones open on the map; a tab (or the peek strip) opens the sheet
  // Until the user pans or zooms, keep the whole city in view when the window changes size
  // (projector, full screen, dev tools).
  let resizeT = 0;
  window.addEventListener("resize", () => {
    clearTimeout(resizeT);
    resizeT = setTimeout(() => {
      map.invalidateSize();
      if (!moved && current !== "receipt") fitCity();
    }, 150);
  });
  About.init();
  let seen = false;
  try { seen = !!localStorage.getItem("heatprint-about-seen"); } catch (e) {}
  if (!seen && !startHash) About.open();  // first visit without a deep link: show how it works
  loading.classList.add("done");
  window.HeatPrint = { go, map, screens: SCREENS };  // for the browser console
  window.HPReceiptScreen = ReceiptScreen;  // for server.js (optional server mode)
})();
