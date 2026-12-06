// node tests/engine_real.js '<json list of {latlngs, shares}>' : receipts from the browser engine on the real
// exported data (outputs/app/data). Used by tests/test_api.py to check the API gives the app's numbers.
const fs = require("fs"), path = require("path"), vm = require("vm");
const root = path.join(__dirname, "..", "outputs", "app");
const ctx = { window: {} }; vm.createContext(ctx);
for (const f of ["meta", "grid", "model"]) vm.runInContext(fs.readFileSync(path.join(root, "data", f + ".js"), "utf8"), ctx);
const HP = ctx.window.HP, E = require(path.join(root, "engine.js"));
const g = HP.meta.grid, N = g.nx * g.ny;
const frac = E.decode(HP.grid.frac, Uint8Array), pop = E.decode(HP.grid.pop, Uint16Array);
const fracAt = i => [0, 1, 2, 3, 4].map(k => frac[k * N + i] / 200), popAt = i => pop[i];
const out = JSON.parse(process.argv[2]).map(c => {
  const cells = E.cellsInPolygon(c.latlngs, g).filter(i => [0, 1, 2, 3, 4].reduce((s, k) => s + frac[k * N + i], 0) > 100);
  const r = E.receipt(cells, fracAt, popAt, c.shares, HP.model, g.nx, g.ny, g.dx);
  delete r.neighbours; r.ncells = cells.length; return r;
});
console.log(JSON.stringify(out));
