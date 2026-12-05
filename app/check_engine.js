// node app/check_engine.js : the JS receipt must match tests/receipt_cases.json (Python results).
const fs = require("fs");
const path = require("path");
const E = require("./engine.js");

const data = JSON.parse(fs.readFileSync(path.join(__dirname, "..", "tests", "receipt_cases.json"), "utf8"));
const model = {
  price: data.model.price,
  priceDraws: null,
  spill: { edges_m: data.model.spill_edges_m, c: data.model.spill_c, ref_c: data.model.spill_ref_c },
};
let fail = 0;
for (const cs of data.cases) {
  const { nx, ny, dx } = cs;
  const cells = [];
  cs.mask.forEach((row, r) => row.forEach((v, c) => { if (v) cells.push(r * nx + c); }));
  const fracAt = i => [0, 1, 2, 3, 4].map(k => cs.frac[k][Math.floor(i / nx)][i % nx]);
  const popAt = i => cs.pop[Math.floor(i / nx)][i % nx];
  const got = E.receipt(cells, fracAt, popAt, cs.scenario, model, nx, ny, dx);
  for (const [k, want] of Object.entries(cs.expected)) {
    const g = got[k];
    const ok = Array.isArray(want) ? want.every((w, j) => Math.abs(w - g[j]) < 1e-9)
      : want === null ? g === null : Math.abs(want - g) < 1e-9;
    if (!ok) { fail++; console.log(`FAIL ${cs.name} ${k}: python ${JSON.stringify(want)} js ${JSON.stringify(g)}`); }
  }
}
// UTM round trip and a known point (Amir Temur Square)
const [x, y] = E.toUTM(41.3111, 69.2797);
const [lat, lon] = E.fromUTM(x, y);
if (Math.abs(lat - 41.3111) > 1e-7 || Math.abs(lon - 69.2797) > 1e-7) { fail++; console.log("FAIL utm round trip"); }
console.log(fail ? `${fail} failures` : `OK: ${data.cases.length} receipt cases match Python; UTM ${x.toFixed(2)} ${y.toFixed(2)}`);
process.exit(fail ? 1 : 0);
