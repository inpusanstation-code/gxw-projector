const fs = require("fs"), vm = require("vm");
const [root, dump] = process.argv.slice(2);
const { D, P } = JSON.parse(fs.readFileSync(dump, "utf8"));
const noop = () => {};
const ctx = { console, document: { addEventListener: noop }, window: {}, setInterval: noop, setTimeout: noop, clearTimeout: noop, $: () => null, $$: () => [], lsGet: () => null, lsSet: noop, esc: String, toast: noop, SCMAP: {}, FVMAP: {}, LayoutMap: class { render() {} } };
ctx.globalThis = ctx; vm.createContext(ctx);
vm.runInContext(fs.readFileSync(root + "/web/matflow.js", "utf8") + "\n;globalThis.__r = { matRoute, matEditKind };", ctx);
const show = (R) => R.stops.map((s) => s.kind + (s.name ? "(" + String(s.name).split(" | ")[0] + ")" : "") + (s.picked ? "*" : "") + (s.ghost ? "~" : "")).join(" → ");
const stores = D.places.filter((p) => p.kind === "store");
console.log("창고:", stores.map((p) => p.name).join(", "));
for (const em of D.emitters) {
  const items = D.materials.find((m) => (m.emitters || [m.emitter]).includes(em.i) && m.branch_of == null)?.stages?.[0]?.items || [];
  const it = items[0]; if (!it) continue;
  const base = D.cfg?.item_routes?.[em.key]?.[it] || {};
  console.log(`\n${em.name} / ${it}`);
  console.log("  자동     :", show(ctx.__r.matRoute(D, em, it, base, items, P)));
  for (const w of stores) console.log(`  ${w.name.padEnd(11)}:`, show(ctx.__r.matRoute(D, em, it, { ...base, "@store": w.key }, items, P)).replace(/^.*?(load|start)/, "… $1").slice(-150));
  console.log("  적재 안 함:", show(ctx.__r.matRoute(D, em, it, { ...base, "@store": "none" }, items, P)).slice(-110));
}
const a = { item_routes: { e: { x: { k: "main" } } } }, b = { item_routes: { e: { x: { k: "main", "@store": "w2" } } } };
console.log("\n창고를 바꾸면 공정 맞추기 종류:", ctx.__r.matEditKind(a, b), "/ 분류만 바꾸면:", ctx.__r.matEditKind(a, { item_routes: { e: { x: { k: "branch" } } } }));
