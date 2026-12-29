import { carTable, carInput, carReport } from "./hk-cars.mjs";
const node = (id) => document.getElementById(id);
const make = node("make"),
  fuel = node("fuel"),
  latest = Object.values(carTable.series).at(-1);
const names = [
  ...new Set(Object.values(carTable.series).flatMap(Object.keys)),
].sort();
for (const name of names)
  make.add(new Option(name === "ALL" ? "全部品牌" : name, name));
make.value = "BYD";
const number = (v, unit = "") =>
  v === null
    ? "—"
    : v.toLocaleString("zh-CN", { maximumFractionDigits: 2 }) + unit;
function put(parent, tag, text) {
  const child = document.createElement(tag);
  child.textContent = text;
  parent.append(child);
  return child;
}
function draw() {
  const r = carReport(carInput(carTable, make.value, fuel.value));
  const current = r.months.at(-1);
  node("edition").textContent =
    "HONG KONG　 /　 数据截至 " + r.through + "　 ·　 月度快照";
  for (const id of ["totals", "bars", "leaders", "rows"])
    node(id).replaceChildren();
  for (const [key, value] of [
    ["首次登记 · 辆", number(current.registrations)],
    ["同比", number(current.yoy_pct, "%")],
    ["市场份额", number(current.share_pct, "%")],
    ["份额同比", number(current.share_yoy_pp, " 个百分点")],
  ]) {
    put(put(node("totals"), "div", key), "strong", value);
  }
  const max = Math.max(
    1,
    ...r.months.flatMap((x) => [x.registrations, x.previous_year]),
  );
  function highlight(x, b) {
    for (const btn of node("bars").children)
      btn.setAttribute("aria-pressed", String(b === btn));
    node("readout").textContent = [
      x.month,
      number(x.registrations, " 辆"),
      "去年同期 " + number(x.previous_year, " 辆"),
      "市场总量 " + number(x.market, " 辆"),
    ].join("　");
  }
  for (const x of r.months) {
    const b = put(node("bars"), "button", "");
    b.setAttribute(
      "aria-label",
      x.month +
        " 首次登记 " +
        number(x.registrations, " 辆") +
        "，去年同期 " +
        number(x.previous_year, " 辆"),
    );
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 100 100");
    svg.setAttribute("preserveAspectRatio", "none");
    [x.registrations, x.previous_year].forEach((v, i) => {
      if (v === null) return;
      const rect = document.createElementNS(svg.namespaceURI, "rect"),
        h = (96 * v) / max;
      for (const [k, val] of Object.entries({
        x: i ? 52 : 8,
        y: 100 - h,
        width: 38,
        height: h,
        fill: i ? "#536672" : "#61edcf",
      }))
        rect.setAttribute(k, val);
      svg.append(rect);
    });
    b.append(svg);
    b.onmouseenter = b.onfocus = b.onclick = () => highlight(x, b);
    const tr = document.createElement("tr");
    node("rows").prepend(tr);
    for (const v of [
      x.month,
      number(x.registrations),
      number(x.previous_year),
      number(x.yoy_pct, "%"),
      number(x.mom_pct, "%"),
      number(x.market),
      number(x.share_pct, "%"),
      number(x.share_yoy_pp, " pp"),
    ])
      put(tr, "td", v);
  }
  node("first").textContent = r.months[0].month;
  node("last").textContent = r.through;
  highlight(current, node("bars").lastElementChild);
  const idx = r.fuel === "electric" ? 1 : 0;
  for (const [name, values] of Object.entries(latest)
    .filter(([n]) => n !== "ALL")
    .sort((a, b) => b[1][idx] - a[1][idx])
    .slice(0, 5)) {
    const b = put(node("leaders"), "button", name);
    b.setAttribute("aria-pressed", String(name === r.make));
    put(b, "span", number((values[idx] * 100) / current.market, "%"));
    b.onclick = () => {
      make.value = name;
      draw();
    };
  }
  node("instruction").textContent =
    "hk_car_registrations " + JSON.stringify({ make: r.make, fuel: r.fuel });
  node("source").href = r.source_urls[0];
  node("terms").href = r.source_urls[2];
  node("download").onclick = () => {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(
      new Blob([JSON.stringify(r, null, 2)], { type: "application/json" }),
    );
    a.download = "hk-registrations-" + r.through + ".json";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 5000);
  };
}
make.onchange = fuel.onchange = draw;
draw();
