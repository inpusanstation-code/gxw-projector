// 모든 Emitter · 재료의 길을 화면과 같은 코드(matflow.js)로 계산해 일(stops)을 찍는다
const fs = require("fs"), vm = require("vm");
const [root, dump] = process.argv.slice(2);
const { D, P } = JSON.parse(fs.readFileSync(dump, "utf8"));
const noop = () => {};
const ctx = { console, document: { addEventListener: noop, querySelector: () => null, querySelectorAll: () => [] }, window: {}, setInterval: noop, setTimeout: noop, clearTimeout: noop,
  $: () => null, $$: () => [], lsGet: () => null, lsSet: noop, esc: (s) => String(s), toast: noop, api: async () => ({}), SCMAP: {}, FVMAP: {}, LayoutMap: class { render() {} }, innerWidth: 1000, innerHeight: 800 };
ctx.globalThis = ctx; vm.createContext(ctx);
vm.runInContext(fs.readFileSync(root + "/web/matflow.js", "utf8") + "\n;globalThis.__r = { matRoute };", ctx);
let bad = 0;
for (const em of D.emitters || []) {
  const main = D.materials.find((m) => (m.emitters || [m.emitter]).includes(em.i) && m.branch_of == null);
  const items = main?.stages?.[0]?.items || [];
  for (const it of items) {
    const R = ctx.__r.matRoute(D, em, it, D.cfg?.item_routes?.[em.key]?.[it], items, P);
    const kinds = R.stops.map((s) => s.kind + (s.kind === "sort" ? ":" + s.ch : "") + (s.name ? "(" + String(s.name).split(" | ")[0] + ")" : ""));
    const end = R.stops[R.stops.length - 1], hasStore = R.stops.some((s) => s.kind === "store" || s.kind === "storeoff");
    const flag = end?.kind === "end" && /WH|Warehouse/i.test(end.name || "") && !hasStore ? "  <<< 창고 없이 출하" : "";
    if (flag) bad++;
    console.log(`${em.name} / ${it}${R.manual ? " [그린 길]" : ""}${flag}\n    ${kinds.join(" → ")}`);
  }
}
console.log("창고 없이 출하:", bad);
