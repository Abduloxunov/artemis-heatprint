/* Optional server mode: a project register under the Heat Receipt (save a site and its receipt to the
   HeatPrint API database, list saved projects, download them as GeoJSON).
   Runs only when config.js sets apiUrl AND the API answers /health within 3 s; otherwise it does nothing
   and the app is exactly the static app. Spec: docs/specs/api.md. */
(function () {
  const cfg = window.HP_CONFIG || {};
  if (!cfg.apiUrl || /[?&]server=off\b/.test(location.search)) return;
  const API = cfg.apiUrl.replace(/\/$/, "");
  let online = false, projects = [], status = "";

  function get(url, opts = {}, ms = 3000) {
    const ctl = new AbortController(), t = setTimeout(() => ctl.abort(), ms);
    return fetch(url, Object.assign({ signal: ctl.signal }, opts)).finally(() => clearTimeout(t));
  }
  function el(tag, attrs = {}, text) {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
    if (text !== undefined) e.textContent = text;
    return e;
  }
  const sgn = v => (v > 0 ? "+" : "") + Number(v).toFixed(1);

  function geometry(S) {
    const ring = (S.siteLL || []).map(p => Array.isArray(p) ? [p[1], p[0]] : [p.lng, p.lat]);
    if (ring.length < 3) return null;
    ring.push(ring[0]);
    return { type: "Polygon", coordinates: [ring] };
  }

  function render() {
    const box = document.getElementById("r-server"), S = window.HPReceiptScreen;
    if (!box) return;
    box.hidden = !online;
    if (!online) return;
    box.replaceChildren();
    box.append(el("h3", {}, "4 · Project register (server)"));
    box.append(el("p", { class: "small muted" }, "Save this site and its receipt to the HeatPrint database. Other systems read the same register through the API."));
    const row = el("div", { class: "btns" });
    const name = el("input", { class: "sel", id: "r-sv-name", type: "text", maxlength: "120", placeholder: "Project name" });
    const save = el("button", { class: "btn primary", id: "r-sv-save" }, "Save project");
    const hasSite = !!(S && S.R && S.cells && S.cells.length && geometry(S));
    save.disabled = !hasSite;
    row.append(name, save);
    box.append(row);
    box.append(el("p", { class: "small muted", id: "r-sv-status" }, status || (hasSite ? "" : "Draw a site first.")));
    save.onclick = async () => {
      const nm = name.value.trim();
      if (!nm) { status = "Give the project a name."; render(); return; }
      status = "Saving…"; render();
      try {
        const r = await get(API + "/projects", { method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ name: nm, geometry: geometry(S), plan: S.share }) }, 10000);
        if (!r.ok) throw new Error((await r.json()).detail || r.status);
        const p = await r.json();
        status = `Saved #${p.id}: ${sgn(p.receipt.onsite_c)} °C on site (server check).`;
        await list();
      } catch (e) { status = "Not saved: " + (e.message || e); }
      render();
    };
    if (projects.length) {
      box.append(el("div", { class: "r-sec" }, "LATEST PROJECTS"));
      for (const p of projects.slice(0, 8)) {
        const r = el("div", { class: "r-row" });
        r.append(el("span", {}, `#${p.id} ${p.name}`), el("span", {}, `${p.receipt.area_ha} ha · ${sgn(p.receipt.onsite_c)} °C`));
        box.append(r);
      }
    }
    const links = el("p", { class: "small" });
    links.append(el("a", { href: API + "/projects.geojson", target: "_blank", rel: "noopener" }, "All projects (GeoJSON)"),
      document.createTextNode(" · "), el("a", { href: "docs", target: "_blank", rel: "noopener" }, "API docs"));
    box.append(links);
  }

  async function list() {
    try { const r = await get(API + "/projects?limit=8"); if (r.ok) projects = await r.json(); } catch (e) { /* keep old list */ }
  }

  document.addEventListener("hp:receipt", () => { status = ""; render(); });
  get(API + "/health").then(r => r.ok ? r.json() : null).then(async h => {
    online = !!(h && h.status === "ok");
    if (online) await list();
    render();
  }).catch(() => { online = false; render(); });
})();
