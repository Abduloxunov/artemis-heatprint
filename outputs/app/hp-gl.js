/* HeatPrint 3D map: a small Leaflet-shaped layer over MapLibre GL, so app.js runs on a vector, tiltable
   3D map without rewriting its screens. Only the parts of Leaflet that app.js uses are here.
   Runs only when served over http(s) with WebGL; otherwise (file://, no WebGL, ?map=2d) the page keeps
   real Leaflet. Zooms are given and returned in Leaflet units (MapLibre zoom + 1). */
(function () {
  "use strict";
  const LF = window.L, ml = window.maplibregl;
  if (!LF || !ml || !/^https?:$/.test(location.protocol) || /[?&]map=2d\b/.test(location.search)) return;
  try { const c = document.createElement("canvas"); if (!(c.getContext("webgl2") || c.getContext("webgl"))) return; } catch (e) { return; }

  const STYLE = "https://tiles.openfreemap.org/styles/positron";  // light vector style
  const SAT = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}";
  const FALLBACK = { version: 8, sources: { esri: { type: "raster", tileSize: 256, maxzoom: 16,
    tiles: ["https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}"],
    attribution: "Basemap &copy; Esri" } }, layers: [{ id: "bg", type: "background", paint: { "background-color": "#eef1f4" } },
    { id: "esri", type: "raster", source: "esri" }] };
  // app.js draws in dark ink, made for a light basemap (kept: the basemap is light); a dark style would remap it here
  const INK = {};
  const ink = c => (c && INK[String(c).toLowerCase()]) || c;

  // ---------------------------------------------------------------- geometry helpers
  class LatLng { constructor(lat, lng) { this.lat = +lat; this.lng = +lng; } }
  const latLng = (a, b) => (a instanceof LatLng ? a : Array.isArray(a) ? new LatLng(a[0], a[1])
    : a && a.lat !== undefined ? new LatLng(a.lat, a.lng !== undefined ? a.lng : a.lon) : new LatLng(a, b));
  const lngLat = p => { const q = latLng(p); return [q.lng, q.lat]; };
  class Point {
    constructor(x, y) { this.x = x; this.y = y; }
    add(p) { const q = point(p); return new Point(this.x + q.x, this.y + q.y); }
    distanceTo(p) { const q = point(p); return Math.hypot(this.x - q.x, this.y - q.y); }
  }
  const point = (a, b) => (a instanceof Point ? a : Array.isArray(a) ? new Point(a[0], a[1]) : a && a.x !== undefined ? new Point(a.x, a.y) : new Point(a, b));
  class Bounds {
    constructor() { this.s = Infinity; this.w = Infinity; this.n = -Infinity; this.e = -Infinity; }
    extend(p) {
      if (p instanceof Bounds) { if (p.isValid()) { this.extend([p.s, p.w]); this.extend([p.n, p.e]); } return this; }
      const q = latLng(p);
      this.s = Math.min(this.s, q.lat); this.n = Math.max(this.n, q.lat); this.w = Math.min(this.w, q.lng); this.e = Math.max(this.e, q.lng);
      return this;
    }
    isValid() { return isFinite(this.s) && isFinite(this.n); }
    getCenter() { return new LatLng((this.s + this.n) / 2, (this.w + this.e) / 2); }
    pad(r) {
      const h = (this.n - this.s) * r, w = (this.e - this.w) * r, b = new Bounds();
      return b.extend([this.s - h, this.w - w]).extend([this.n + h, this.e + w]);
    }
    gl() { return [[this.w, this.s], [this.e, this.n]]; }
  }
  const latLngBounds = (a, b) => {
    const B = new Bounds();
    if (a instanceof Bounds) return B.extend(a);
    if (b !== undefined) return B.extend(a).extend(b);
    (a || []).forEach(p => B.extend(p));
    return B;
  };
  function eachCoord(g, fn) {
    if (!g) return;
    if (g.type === "GeometryCollection") return g.geometries.forEach(x => eachCoord(x, fn));
    const walk = c => (typeof c[0] === "number" ? fn(c) : c.forEach(walk));
    walk(g.coordinates);
  }

  // ---------------------------------------------------------------- shapes (vector overlays)
  let nextId = 1;
  const REG = new Map();
  const DEF = { stroke: true, color: "#3388ff", weight: 3, opacity: 1, fill: true, fillOpacity: 0.2 };
  class Layer {
    addTo(t) { if (t instanceof Group) t.addLayer(this); else t.addLayer(this); return this; }
    remove() { if (this._map) this._map.removeLayer(this); return this; }
  }
  class Shape extends Layer {
    constructor(kind, geom, opts, props) {
      super();
      this.id = nextId++; this.kind = kind; this.geom = geom; this.props = props || {};
      this.options = Object.assign({}, DEF, kind === "line" ? { fill: false } : {}, kind === "circle" ? { radius: 10 } : {}, opts || {});
      this.pane = this.options.pane || "shapes";
      REG.set(this.id, this);
    }
    setStyle(s) { Object.assign(this.options, s); this._touch(); return this; }
    setLatLngs(ll) { this.geom = this.kind === "line" ? lineGeom(ll) : polyGeom(ll); this._touch(); return this; }
    bindPopup(html) { this.popup = html; this._touch(); return this; }
    bindTooltip(html) { this.tooltip = html; this._touch(); return this; }
    openTooltip(ll) { if (this._map) this._map._tip(this.tooltip, ll || this.getBounds().getCenter(), true); return this; }
    closeTooltip() { if (this._map) this._map._tipOff(true); return this; }
    getBounds() { const B = new Bounds(); eachCoord(this.geom, c => B.extend([c[1], c[0]])); return B; }
    getLatLng() { const c = this.geom.coordinates; return new LatLng(c[1], c[0]); }
    _touch() { if (this._map) this._map._dirty(this.pane); }
    onAdd(m) { this._map = m; m._panes[this.pane].add(this); m._dirty(this.pane); }
    onRemove(m) { m._panes[this.pane].delete(this); m._dirty(this.pane); this._map = null; }
    feature() {
      const o = this.options, dash = !!o.dashArray;
      return { type: "Feature", id: this.id, geometry: this.geom, properties: {
        _id: this.id, _k: this.kind, _s: o.stroke !== false && o.weight > 0, _f: !!o.fill, _d: dash,
        _c: ink(o.color), _w: o.weight, _o: o.opacity, _fc: ink(o.fillColor || o.color), _fo: o.fillOpacity, _r: o.radius || 0,
        _i: !!(this.popup || this.tooltip) } };
    }
  }
  const ring = ll => { const r = ll.map(lngLat); if (r.length && (r[0][0] !== r[r.length - 1][0] || r[0][1] !== r[r.length - 1][1])) r.push(r[0]); return r; };
  const polyGeom = ll => ({ type: "Polygon", coordinates: [ring(ll)] });
  const lineGeom = ll => ({ type: "LineString", coordinates: ll.map(lngLat) });
  class Group extends Layer {
    constructor(layers) { super(); this.layers = new Set(); (layers || []).forEach(l => this.addLayer(l)); }
    addLayer(l) { this.layers.add(l); if (this._map) this._map.addLayer(l); return this; }
    clearLayers() { for (const l of this.layers) if (this._map) this._map.removeLayer(l); this.layers.clear(); return this; }
    eachLayer(fn) { this.layers.forEach(fn); return this; }
    getBounds() { const B = new Bounds(); this.layers.forEach(l => l.getBounds && B.extend(l.getBounds())); return B; }
    onAdd(m) { this._map = m; this.layers.forEach(l => m.addLayer(l)); }
    onRemove(m) { this.layers.forEach(l => m.removeLayer(l)); this._map = null; }
  }
  function geoJSON(data, opts = {}) {
    const g = new Group(), feats = !data ? [] : data.type === "FeatureCollection" ? data.features : data.type === "Feature" ? [data] : [{ type: "Feature", geometry: data, properties: {} }];
    for (const f of feats) {
      if (!f || !f.geometry) continue;
      const st = typeof opts.style === "function" ? opts.style(f) : opts.style;
      const s = new Shape("poly", f.geometry, Object.assign({ pane: opts.pane }, st || {}), f.properties);
      s.feature = Object.assign(s.feature.bind(s), { properties: f.properties });
      if (opts.onEachFeature) opts.onEachFeature(f, s);
      g.addLayer(s);
    }
    return g;
  }

  // ---------------------------------------------------------------- rasters
  let rid = 0;
  class Image extends Layer {
    constructor(url, bounds, opts) { super(); this.id = "hp-img-" + rid++; this.url = url; this.b = latLngBounds(bounds); this.opts = opts || {}; }
    onAdd(m) {
      this._map = m;
      m._ready(() => {
        const g = m.gl;
        if (!g.getSource(this.id)) {
          const b = this.b;
          g.addSource(this.id, { type: "image", url: new URL(this.url, location.href).href, coordinates: [[b.w, b.n], [b.e, b.n], [b.e, b.s], [b.w, b.s]] });
          g.addLayer({ id: this.id, type: "raster", source: this.id, paint: { "raster-fade-duration": 0, "raster-opacity": this.opts.opacity === undefined ? 1 : this.opts.opacity,
            "raster-resampling": this.opts.className === "px" ? "nearest" : "linear" } }, "hp-rasters-top");
        }
        g.setLayoutProperty(this.id, "visibility", this._map ? "visible" : "none");
      });
    }
    onRemove(m) { this._map = null; m._ready(() => { if (m.gl.getLayer(this.id)) m.gl.setLayoutProperty(this.id, "visibility", "none"); }); }
  }
  class Basemap extends Layer {  // "Streets" = the vector style, "Satellite" = imagery under the labels
    constructor(name) { super(); this.name = name; this.options = {}; }
    onAdd(m) { this._map = m; if (this.name === "Satellite") m._sat(true); m._emit("basechange", {}); }
    onRemove(m) { this._map = null; if (this.name === "Satellite") m._sat(false); m._emit("basechange", {}); }
    redraw() {}
  }

  // ---------------------------------------------------------------- popups
  class Popup {
    constructor(o) { this.o = o || {}; }
    setLatLng(ll) { this.ll = latLng(ll); return this; }
    setContent(h) { this.html = h; return this; }
    openOn(m) { m._popup(this.html, this.ll, this.o.maxWidth); return this; }
  }

  // ---------------------------------------------------------------- the map
  const PANES = ["shapes", "cells"];
  class GLMap {
    constructor(id, opts = {}) {
      this.opts = opts; this._handlers = {}; this._queue = []; this._loaded = false; this._attr = [];
      this._panes = { shapes: new Set(), cells: new Set(), overlayPane: new Set() };
      this._panes.overlayPane = this._panes.shapes;
      this.gl = new ml.Map({ container: id, style: STYLE, attributionControl: false, dragRotate: true, pitchWithRotate: true,
        minZoom: (opts.minZoom || 0) - 1, maxZoom: (opts.maxZoom || 19) - 1, maxPitch: 70, fadeDuration: 0, center: [69.28, 41.31], zoom: 10 });
      this.gl.keyboard.disable();
      let styled = false;
      const failT = setTimeout(() => { if (!styled) this.gl.setStyle(FALLBACK); }, 8000);
      this.gl.on("error", e => { if (!styled && e && e.error && /style|Failed to fetch/i.test(String(e.error.message || e.error))) { styled = true; clearTimeout(failT); this.gl.setStyle(FALLBACK); } });
      this.gl.once("style.load", () => { styled = true; clearTimeout(failT); });
      this.gl.on("load", () => this._init());
      this.attributionControl = { addAttribution: t => { this._attr.push(t); this._attrCtl(); } };
      this.doubleClickZoom = { disable: () => this.gl.doubleClickZoom.disable(), enable: () => this.gl.doubleClickZoom.enable() };
      this._attrCtl();
      this._wire();
    }
    _attrCtl() {
      if (this._ac) this.gl.removeControl(this._ac);
      this._ac = new ml.AttributionControl({ compact: true, customAttribution: ["OpenFreeMap &copy; OpenMapTiles &copy; OpenStreetMap contributors"].concat(this._attr) });
      this.gl.addControl(this._ac, "bottom-right");
      // compact credits start folded into the (i) button; a click opens them
      requestAnimationFrame(() => { const el = this.gl.getContainer().querySelector(".maplibregl-ctrl-attrib"); if (el) el.classList.remove("maplibregl-compact-show"); });
    }
    _ready(fn) { if (this._loaded) fn(); else this._queue.push(fn); }
    _init() {
      const g = this.gl, layers = g.getStyle().layers;
      // our layers go above every fill and line of the basemap (roads too) and below its labels
      let lastGeo = -1;
      layers.forEach((l, k) => { if (l.type !== "symbol") lastGeo = k; });
      const sym = (layers.find((l, k) => k > lastGeo && l.type === "symbol") || {}).id;
      this._before = sym;
      // satellite imagery sits above the vector fills and below the labels
      g.addSource("hp-sat", { type: "raster", tiles: [SAT], tileSize: 256, maxzoom: 18, attribution: "Imagery &copy; Esri, Maxar, Earthstar Geographics" });
      g.addLayer({ id: "hp-sat", type: "raster", source: "hp-sat", layout: { visibility: this._satOn ? "visible" : "none" } }, sym);
      g.addLayer({ id: "hp-rasters-top", type: "background", paint: { "background-opacity": 0 } }, sym);  // rasters go under this marker
      for (const p of PANES) {
        g.addSource("hp-" + p, { type: "geojson", data: { type: "FeatureCollection", features: [] } });
        const S = "hp-" + p;
        g.addLayer({ id: S + "-fill", type: "fill", source: S, filter: ["all", ["==", ["get", "_f"], true], ["!=", ["get", "_k"], "circle"]],
          paint: { "fill-color": ["get", "_fc"], "fill-opacity": ["get", "_fo"] } }, sym);
        g.addLayer({ id: S + "-line", type: "line", source: S, filter: ["all", ["==", ["get", "_s"], true], ["==", ["get", "_d"], false], ["!=", ["get", "_k"], "circle"]],
          layout: { "line-join": "round", "line-cap": "round" }, paint: { "line-color": ["get", "_c"], "line-width": ["get", "_w"], "line-opacity": ["get", "_o"] } }, sym);
        g.addLayer({ id: S + "-dash", type: "line", source: S, filter: ["all", ["==", ["get", "_s"], true], ["==", ["get", "_d"], true], ["!=", ["get", "_k"], "circle"]],
          paint: { "line-color": ["get", "_c"], "line-width": ["get", "_w"], "line-opacity": ["get", "_o"], "line-dasharray": [2, 1.5] } }, sym);
        g.addLayer({ id: S + "-circle", type: "circle", source: S, filter: ["==", ["get", "_k"], "circle"],
          paint: { "circle-radius": ["get", "_r"], "circle-color": ["get", "_fc"], "circle-opacity": ["case", ["get", "_f"], ["get", "_fo"], 0],
            "circle-stroke-color": ["get", "_c"], "circle-stroke-width": ["case", ["get", "_s"], ["get", "_w"], 0], "circle-stroke-opacity": ["get", "_o"] } }, sym);
      }
      // 3D buildings (OpenMapTiles), shown with the 3D switch
      const src = Object.keys(g.getStyle().sources).find(k => g.getStyle().sources[k].type === "vector");
      if (src) {
        g.addLayer({ id: "hp-buildings", type: "fill-extrusion", source: src, "source-layer": "building", minzoom: 13,
          layout: { visibility: "none" },
          paint: { "fill-extrusion-color": "#d5dbe3", "fill-extrusion-opacity": 0.9,
            "fill-extrusion-height": ["coalesce", ["get", "render_height"], 8], "fill-extrusion-base": ["coalesce", ["get", "render_min_height"], 0] } }, sym);
      }
      try {  // soft sky and horizon haze when tilted, light on the 3D shapes
        g.setSky({ "sky-color": "#cfe9f7", "horizon-color": "#eef7f1", "fog-color": "#f4f7f5", "sky-horizon-blend": 0.6,
          "horizon-fog-blend": 0.6, "fog-ground-blend": 0.75, "atmosphere-blend": 0 });
        g.setLight({ anchor: "viewport", color: "#ffffff", intensity: 0.38, position: [1.4, 200, 35] });
      } catch (e) { /* older style spec: keep the flat look */ }
      this._loaded = true;
      PANES.forEach(p => this._flush(p));
      const q = this._queue; this._queue = [];
      q.forEach(fn => fn());
      this._emit("glload", {});
    }
    _dirty(p) {
      if (p === "overlayPane") p = "shapes";
      (this._dirtySet = this._dirtySet || new Set()).add(p);
      if (this._raf) return;
      this._raf = requestAnimationFrame(() => { this._raf = 0; const s = this._dirtySet; this._dirtySet = new Set(); s.forEach(x => this._flush(x)); });
    }
    _flush(p) {
      if (!this._loaded) return;
      const src = this.gl.getSource("hp-" + p);
      if (src) src.setData({ type: "FeatureCollection", features: Array.from(this._panes[p], s => s.feature()) });
    }
    _sat(on) { this._satOn = on; this._ready(() => this.gl.setLayoutProperty("hp-sat", "visibility", on ? "visible" : "none")); }
    _ev(e) { return { latlng: new LatLng(e.lngLat.lat, e.lngLat.lng), originalEvent: e.originalEvent, containerPoint: point(e.point) }; }
    _hit(e) {
      if (!this._loaded) return null;
      const ids = PANES.flatMap(p => ["-circle", "-fill", "-line", "-dash"].map(s => "hp-" + p + s));
      const f = this.gl.queryRenderedFeatures(e.point, { layers: ids, filter: ["==", ["get", "_i"], true] })[0];
      return f ? REG.get(f.properties._id) : null;
    }
    _wire() {
      const g = this.gl;
      // touch: a tap shows the hover readout (there is no hover); it hides itself after a few seconds or on a pan
      g.on("touchstart", () => { this._lastTouch = performance.now(); });
      const touchy = () => performance.now() - (this._lastTouch || -1e9) < 1500;
      const hover = (e, s) => {
        const h = s && s.tooltip ? s.tooltip : !s && this.hoverFn ? this.hoverFn(e) : null;
        if (h) this._tip(h, this._ev(e).latlng, false);
        else this._tipOff(false);
        clearTimeout(this._tipT);
        if (h && touchy()) this._tipT = setTimeout(() => this._tipOff(false), 3500);
      };
      g.on("click", e => {
        const s = this._hit(e);
        if (s && s.popup) this._popup(s.popup, s.kind === "circle" ? s.getLatLng() : this._ev(e).latlng);
        else if (touchy()) hover(e, s);
        this._emit("click", this._ev(e));
      });
      g.on("mousemove", e => {
        const s = this._hit(e);
        g.getCanvas().style.cursor = s ? "pointer" : "";
        hover(e, s);
        this._emit("mousemove", this._ev(e));
      });
      g.on("dragstart", () => { if (touchy()) this._tipOff(false); });
      g.on("dblclick", e => this._emit("dblclick", this._ev(e)));
      g.on("movestart", e => {
        if (e && e.originalEvent) this._userMoved = true;
        if (!this._silent) this._emit("movestart", e);
      });
      const pause = () => { this._orbitHold = performance.now() + 9000; };
      ["mousedown", "touchstart", "wheel", "dragstart"].forEach(n => g.on(n, pause));
    }
    _popup(html, ll, maxWidth) {
      this.closePopup();
      this._pp = new ml.Popup({ maxWidth: (maxWidth || 300) + "px", className: "hp-pop", focusAfterOpen: false })
        .setLngLat(lngLat(ll)).setHTML(html).addTo(this.gl);
    }
    _tip(html, ll, manual) {
      if (!this._tt) this._tt = new ml.Popup({ closeButton: false, closeOnClick: false, className: "hp-tip", offset: 12, maxWidth: "300px" });
      if (this._ttHtml !== html) { this._tt.setHTML(html); this._ttHtml = html; }
      this._tt.setLngLat(lngLat(ll));
      if (!this._tt.isOpen()) this._tt.addTo(this.gl);
      this._ttManual = manual;
    }
    _tipOff(force) { if (this._tt && this._tt.isOpen() && (force || !this._ttManual)) { this._tt.remove(); this._ttHtml = null; } }
    _emit(n, e) { (this._handlers[n] || []).forEach(fn => fn(e)); }

    // Leaflet-shaped API used by app.js
    on(n, fn) { (this._handlers[n] = this._handlers[n] || []).push(fn); return this; }
    addLayer(l) { if (l._map !== this) l.onAdd(this); return this; }
    removeLayer(l) { if (l && l._map === this) l.onRemove(this); return this; }
    hasLayer(l) { return !!l && l._map === this; }
    closePopup() { if (this._pp) { this._pp.remove(); this._pp = null; } return this; }
    createPane() { return { style: {} }; }
    getPane() { return { style: {} }; }
    getContainer() { return this.gl.getContainer(); }
    getZoom() { return this.gl.getZoom() + 1; }
    invalidateSize() { this.gl.resize(); return this; }
    project(ll, z) { const q = latLng(ll), c = ml.MercatorCoordinate.fromLngLat([q.lng, q.lat]), s = 256 * Math.pow(2, z); return new Point(c.x * s, c.y * s); }
    unproject(p, z) { const s = 256 * Math.pow(2, z), q = point(p), c = new ml.MercatorCoordinate(q.x / s, q.y / s).toLngLat(); return new LatLng(c.lat, c.lng); }
    latLngToContainerPoint(ll) { return point(this.gl.project(lngLat(ll))); }
    fitBounds(b, o = {}) {
      const B = latLngBounds(b);
      if (!B.isValid()) return this;
      this._lastFit = { b: B, o }; this._userMoved = false;
      const pad = this._padOf(o);
      // MapLibre merges options over its defaults: an explicit `undefined` would wipe a default (NaN zoom)
      const fo = { padding: pad, animate: o.animate !== false, duration: o.animate === false ? 0 : 700, bearing: this.gl.getBearing(), pitch: this.gl.getPitch() };
      if (o.maxZoom) fo.maxZoom = o.maxZoom - 1;
      this.gl.fitBounds(B.gl(), fo);
      return this;
    }
    _padOf(o) {
      const tl = point(o.paddingTopLeft || o.padding || [0, 0]), br = point(o.paddingBottomRight || o.padding || [0, 0]);
      const W = this.gl.getContainer().clientWidth, H = this.gl.getContainer().clientHeight;
      const pad = { left: tl.x, top: tl.y, right: Math.min(br.x, W - tl.x - 40), bottom: Math.min(br.y, H - tl.y - 40) };
      for (const k in pad) pad[k] = Math.max(0, pad[k]);
      return pad;
    }
    // slow orbit around the middle of the visible map (3D, allowed screens, paused after any touch of the map)
    setOrbit(on) { this.orbitOn = on; this._emit("orbit", { on }); this._orbitLoop(); }
    _orbitLoop() {
      if (this._orbitRaf) return;
      let last = performance.now();
      const step = now => {
        const dt = Math.min(0.1, (now - last) / 1000); last = now;
        const g = this.gl;
        const go = this.orbitOn && this._3d && this.orbitScreen && this._loaded && !document.hidden
          && now > (this._orbitHold || 0) && !g.isMoving() && !g.isEasing();
        if (go) {
          const W = g.getContainer().clientWidth, H = g.getContainer().clientHeight, cv = this.coverFn ? this.coverFn() : [0, 0];
          const pt = [(W - cv[0]) / 2, (H - cv[1]) * 0.58];
          const ll = g.unproject(pt);
          this._quiet(() => {
            g.jumpTo({ bearing: g.getBearing() + dt * 2.4 });  // degrees per second
            const q = g.project(ll), c = g.unproject([W / 2 + (q.x - pt[0]), H / 2 + (q.y - pt[1])]);
            g.jumpTo({ center: c });
          });
        }
        this._orbitRaf = this.orbitOn ? requestAnimationFrame(step) : 0;
      };
      this._orbitRaf = requestAnimationFrame(step);
    }
    flyTo(ll, z, o = {}) {
      const fo = { center: lngLat(ll), duration: (o.duration || 1) * 1000, essential: true };
      if (z !== undefined) fo.zoom = z - 1;
      this.gl.flyTo(fo);
      return this;
    }
    _quiet(fn) { this._silent = (this._silent || 0) + 1; try { fn(); } finally { this._silent--; } }
    set3D(on, instant, duration) {
      this._3d = on;
      this._ready(() => { if (this.gl.getLayer("hp-buildings")) this.gl.setLayoutProperty("hp-buildings", "visibility", on ? "visible" : "none"); });
      let cam = { pitch: on ? 55 : 0, bearing: on ? -18 : 0 };
      if (this._lastFit && !this._userMoved) {  // keep the last framed area (city, district) in view after the tilt
        const L0 = this._lastFit, saved = this.gl.getPitch();
        try {
          const c = this.gl.cameraForBounds(L0.b.gl(), { padding: this._padOf(L0.o), bearing: cam.bearing, pitch: cam.pitch });
          if (c) cam = Object.assign({}, c, cam);
        } catch (e) { /* keep the plain tilt */ }
        void saved;
      }
      this._quiet(() => { if (instant) this.gl.jumpTo(cam); else this.gl.easeTo(Object.assign(cam, { duration: duration || 900, essential: true })); });
      this._emit("3d", { on });
    }
  }

  // ---------------------------------------------------------------- controls
  function ctl(build, pos) {
    return { addTo(m) { const c = { onAdd: () => build(m), onRemove() {} }; m.gl.addControl(c, pos); return this; } };
  }
  const POS = { topleft: "top-left", topright: "top-right", bottomleft: "bottom-left", bottomright: "bottom-right" };
  const control = {
    zoom: o => ctl(m => new ml.NavigationControl({ visualizePitch: true }).onAdd(m.gl), POS[(o || {}).position] || "top-left"),
    scale: () => ctl(m => new ml.ScaleControl({ unit: "metric" }).onAdd(m.gl), "bottom-left"),
    layers: (base, _o, opts) => ctl(m => {
      const box = document.createElement("div");
      box.className = "maplibregl-ctrl hp-switch";
      const names = Object.keys(base);
      const btn = (label, cls) => { const b = document.createElement("button"); b.type = "button"; b.textContent = label; b.className = cls || ""; box.append(b); return b; };
      const bs = names.map(n => {
        const b = btn(n === "Streets" ? "Map" : n);
        b.onclick = () => {
          names.forEach(k => { if (k !== n) m.removeLayer(base[k]); });
          m.addLayer(base[n]);
          m._emit("baselayerchange", { name: n });
        };
        return [n, b];
      });
      const d3 = btn("3D", "d3");
      d3.title = "Tilt the map: 3D buildings and heat columns (right-drag to rotate)";
      d3.onclick = () => m.set3D(!m._3d);
      const orb = btn("", "orbit");
      orb.title = "Slowly circle the city (pauses while you use the map)";
      orb.setAttribute("aria-label", "Orbit");
      orb.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 12a8 8 0 1 1-2.3-5.6"/><path d="M20 4v4h-4"/></svg>';
      orb.onclick = () => m.setOrbit(!m.orbitOn);
      const sync = () => {
        bs.forEach(([n, b]) => b.classList.toggle("on", m.hasLayer(base[n])));
        d3.classList.toggle("on", !!m._3d);
        orb.classList.toggle("on", !!m.orbitOn); orb.disabled = !m._3d;
      };
      m.on("basechange", () => setTimeout(sync)); m.on("3d", sync); m.on("orbit", sync); setTimeout(sync);
      return box;
    }, POS[(opts || {}).position] || "top-right"),
  };

  window.L2D = LF;  // the real Leaflet, kept for reference
  window.L = {
    isGL: true, version: "hp-gl", LatLng, Point,
    map: (id, o) => new GLMap(id, o),
    latLng, latLngBounds, point, geoJSON,
    polygon: (ll, o) => new Shape("poly", polyGeom(ll), o),
    polyline: (ll, o) => new Shape("line", lineGeom(ll), o),
    circleMarker: (ll, o) => new Shape("circle", { type: "Point", coordinates: lngLat(ll) }, o),
    layerGroup: ls => new Group(ls),
    imageOverlay: (u, b, o) => new Image(u, b, o),
    tileLayer: (_u, o) => new Basemap(o && /Imagery/.test(o.svc || "") ? "Satellite" : o && o.pane === "labels" ? "labels" : "Streets"),
    popup: o => new Popup(o),
    control,
  };
})();
