/* Small SVG charts: line (with bands), scatter, horizontal bars with intervals. No dependencies. */
(function (root) {
  "use strict";
  const NS = "http://www.w3.org/2000/svg";
  const INK = "#3d3d3d", MUTED = "#8a8a8a", GRID = "#e6e6e6";

  function el(tag, attrs, parent) {
    const e = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs || {})) e.setAttribute(k, v);
    if (parent) parent.appendChild(e);
    return e;
  }

  function niceTicks(lo, hi, n) {
    const span = hi - lo || 1, step0 = span / n, mag = 10 ** Math.floor(Math.log10(step0));
    const step = [1, 2, 2.5, 5, 10].map(m => m * mag).find(s => span / s <= n) || mag * 10;
    const out = [];
    for (let v = Math.ceil(lo / step) * step; v <= hi + 1e-9; v += step) out.push(+v.toFixed(6));
    return out;
  }

  let tip;
  function tooltip() {
    if (!tip) { tip = document.createElement("div"); tip.className = "chart-tip"; document.body.appendChild(tip); }
    return tip;
  }
  function hover(node, html) {
    node.addEventListener("mousemove", ev => {
      const t = tooltip(); t.innerHTML = html; t.style.display = "block";
      t.style.left = ev.clientX + 12 + "px"; t.style.top = ev.clientY + 12 + "px";
    });
    node.addEventListener("mouseleave", () => { tooltip().style.display = "none"; });
  }

  function hideTip() { if (tip) tip.style.display = "none"; }

  function frame(container, opt) {
    hideTip();  // a redraw under the pointer would otherwise leave the tooltip stuck
    container.innerHTML = "";
    const W = opt.width || container.clientWidth || 380, H = opt.height || 220;
    const m = Object.assign({ l: 44, r: 12, t: 10, b: 34 }, opt.margin || {});
    const svg = el("svg", { width: W, height: H, viewBox: `0 0 ${W} ${H}`, class: "chart" }, container);
    const x = v => m.l + (v - opt.x[0]) / (opt.x[1] - opt.x[0]) * (W - m.l - m.r);
    const y = v => H - m.b - (v - opt.y[0]) / (opt.y[1] - opt.y[0]) * (H - m.t - m.b);
    for (const v of opt.yTicks || niceTicks(opt.y[0], opt.y[1], 5)) {
      el("line", { x1: m.l, x2: W - m.r, y1: y(v), y2: y(v), stroke: v === 0 ? MUTED : GRID, "stroke-width": 1 }, svg);
      el("text", { x: m.l - 6, y: y(v) + 4, "text-anchor": "end", class: "tick" }, svg).textContent = opt.yFmt ? opt.yFmt(v) : v;
    }
    for (const v of opt.xTicks || niceTicks(opt.x[0], opt.x[1], 6)) {
      el("text", { x: x(v), y: H - m.b + 16, "text-anchor": "middle", class: "tick" }, svg).textContent = opt.xFmt ? opt.xFmt(v) : v;
    }
    if (opt.xLabel) el("text", { x: (m.l + W - m.r) / 2, y: H - 4, "text-anchor": "middle", class: "axis-label" }, svg).textContent = opt.xLabel;
    if (opt.yLabel) el("text", { x: 12, y: (m.t + H - m.b) / 2, transform: `rotate(-90 12 ${(m.t + H - m.b) / 2})`, "text-anchor": "middle", class: "axis-label" }, svg).textContent = opt.yLabel;
    return { svg, x, y, W, H, m };
  }

  /* series: [{name, color, pts: [[x, y]], band: [[x, lo, hi]], dash}] */
  function line(container, opt) {
    const f = frame(container, opt);
    for (const s of opt.series) {
      if (s.band && s.band.length) {
        const top = s.band.map(([x, , hi]) => `${f.x(x)},${f.y(hi)}`), bot = s.band.slice().reverse().map(([x, lo]) => `${f.x(x)},${f.y(lo)}`);
        el("polygon", { points: top.concat(bot).join(" "), fill: s.color, opacity: 0.15 }, f.svg);
      }
      el("polyline", { points: s.pts.map(([x, y]) => `${f.x(x)},${f.y(y)}`).join(" "), fill: "none", stroke: s.color,
        "stroke-width": 2, "stroke-dasharray": s.dash || "" }, f.svg);
      for (const [x, y, label] of s.pts) {
        const c = el("circle", { cx: f.x(x), cy: f.y(y), r: 4, fill: s.color, stroke: "#fff", "stroke-width": 2 }, f.svg);
        const hit = el("circle", { cx: f.x(x), cy: f.y(y), r: 10, fill: "transparent" }, f.svg);
        hover(hit, label || `${s.name}<br>${opt.xFmt ? opt.xFmt(x) : x}: <b>${opt.yFmt ? opt.yFmt(y) : y.toFixed(2)}</b>`);
        void c;
      }
    }
    if (opt.vline !== undefined) el("line", { x1: f.x(opt.vline), x2: f.x(opt.vline), y1: f.m.t, y2: f.H - f.m.b, stroke: MUTED, "stroke-dasharray": "4 3" }, f.svg);
    legend(container, opt.series);
  }

  /* pts: [{x, y, size, color, html, stroke, fillOpacity, onClick}] */
  function scatter(container, opt) {
    const f = frame(container, opt);
    if (opt.vline !== undefined) el("line", { x1: f.x(opt.vline), x2: f.x(opt.vline), y1: f.m.t, y2: f.H - f.m.b, stroke: MUTED, "stroke-dasharray": "4 3" }, f.svg);
    if (opt.diag) {
      const lo = Math.max(opt.x[0], opt.y[0]), hi = Math.min(opt.x[1], opt.y[1]);
      el("line", { x1: f.x(lo), y1: f.y(lo), x2: f.x(hi), y2: f.y(hi), stroke: MUTED, "stroke-dasharray": "4 3" }, f.svg);
    }
    for (const p of opt.pts) {
      const c = el("circle", { cx: f.x(p.x), cy: f.y(p.y), r: p.size || 4, fill: p.color, "fill-opacity": p.fillOpacity === undefined ? 0.6 : p.fillOpacity,
        stroke: p.stroke || "#fff", "stroke-width": p.stroke ? 2 : 1 }, f.svg);
      if (p.html) hover(c, p.html);
      if (p.onClick) { c.style.cursor = "pointer"; c.addEventListener("click", p.onClick); }
    }
    if (opt.series) legend(container, opt.series);
  }

  /* items: [{label, v, lo, hi, color, html}] horizontal bars from 0 */
  function bars(container, opt) {
    const rowH = 26, H = opt.items.length * rowH + 40;
    const f = frame(container, Object.assign({}, opt, { height: H, x: opt.x, y: [0, opt.items.length], yTicks: [], margin: { l: opt.labelWidth || 120, r: 16, t: 8, b: 30 } }));
    opt.items.forEach((it, k) => {
      const yc = f.m.t + (k + 0.5) * (H - f.m.t - f.m.b) / opt.items.length;
      el("text", { x: f.m.l - 8, y: yc + 4, "text-anchor": "end", class: "tick" }, f.svg).textContent = it.label;
      const x0 = f.x(0), x1 = f.x(it.v);
      const r = el("rect", { x: Math.min(x0, x1), y: yc - 8, width: Math.max(2, Math.abs(x1 - x0)), height: 16, rx: 3, fill: it.color }, f.svg);
      if (it.lo !== undefined && it.lo !== null) {
        el("line", { x1: f.x(it.lo), x2: f.x(it.hi), y1: yc, y2: yc, stroke: INK, "stroke-width": 1.5 }, f.svg);
        for (const e of [it.lo, it.hi]) el("line", { x1: f.x(e), x2: f.x(e), y1: yc - 5, y2: yc + 5, stroke: INK, "stroke-width": 1.5 }, f.svg);
      }
      if (it.html) hover(r, it.html);
    });
    el("line", { x1: f.x(0), x2: f.x(0), y1: f.m.t, y2: H - f.m.b, stroke: MUTED }, f.svg);
  }

  function legend(container, series) {
    if (!series || series.length < 2) return;
    const d = document.createElement("div");
    d.className = "chart-legend";
    d.innerHTML = series.map(s => `<span><i style="background:${s.color}"></i>${s.name}</span>`).join("");
    container.appendChild(d);
  }

  root.HPCharts = { line, scatter, bars, niceTicks, hideTip };
})(window);
