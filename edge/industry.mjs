const $ = (id) => document.getElementById(id);
const add = (el, tag, text = "") => {
  const n = document.createElement(tag);
  n.textContent = text;
  el.append(n);
  return n;
};
function shape(parent, type, attrs) {
  const el = document.createElementNS("http://www.w3.org/2000/svg", type);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
  parent.append(el);
  return el;
}
const fmt = (n, suffix = "", signed = false) =>
  n == null
    ? "—"
    : (signed && n > 0 ? "+" : "") +
      n.toLocaleString("zh-CN", { maximumFractionDigits: 2 }) +
      suffix;
const colors = ["#61edcf", "#74baff", "#edc97a", "#beabff"];
let views,
  common,
  selected = 0,
  windowSize = 12,
  aligned = false,
  compare = false;
const metric = [0, 0, 0, 0];
function toggle(id, active, callback) {
  [...$(id).children].forEach((b, i) => {
    b.setAttribute("aria-pressed", String(active === i));
    b.onclick = () => {
      callback(i);
      render();
    };
  });
}
function displayUnit(v) {
  return v.label;
}
function delta(x, balance) {
  return balance ? x.yoy_change : x.yoy_pct;
}
function change(x, balance) {
  return fmt(delta(x, balance), balance ? "" : "%", true);
}
function available(r) {
  return r.months.filter((x) => !aligned || x.month <= common);
}
function cards() {
  $("icards").replaceChildren();
  views.forEach((v, i) => {
    const r = v.reports[metric[i]],
      points = available(r).slice(-12),
      x = points.at(-1);
    const btn = add($("icards"), "button");
    btn.setAttribute("aria-pressed", String(i === selected));
    btn.onclick = () => {
      selected = i;
      render();
    };
    const title = add(btn, "span", v.title);
    add(title, "small", r.region + " · " + x.month);
    add(btn, "small", v.metrics[r.metric] + " · " + displayUnit(v));
    add(btn, "strong", fmt(x.value));
    const mark = add(btn, "div", "同比 " + change(x, r.metric === "balance"));
    const svg = shape(mark, "svg", {
      viewBox: "0 0 80 30",
      "aria-hidden": "true",
    });
    const values = points.map((p) => p.value),
      low = Math.min(...values),
      span = Math.max(...values) - low || 1;
    const path = values.map((n, j) => [
      2 + (j * 76) / Math.max(1, values.length - 1),
      27 - ((n - low) / span) * 24,
    ]);
    shape(svg, "polyline", {
      points: path.map((p) => p.join(",")).join(" "),
      stroke: colors[i],
      "stroke-width": 2,
    });
    shape(svg, "circle", {
      cx: path.at(-1)[0],
      cy: path.at(-1)[1],
      r: 2.5,
      fill: colors[i],
      stroke: "none",
    });
  });
}
function chart(points, v, balance) {
  const root = $("igraph");
  root.replaceChildren();
  const w = Math.max(root.clientWidth, 255),
    h = 245,
    left = w < 520 ? 58 : 80,
    step = (w - left - 5) / points.length;
  const val = (x) => (compare ? delta(x, balance) : x.value);
  const values = points
    .flatMap((x) => (compare ? [val(x)] : [x.value, x.previous_year]))
    .filter((x) => x !== null);
  const hi = Math.max(...values, 0) || 0,
    lo = Math.min(...values, 0);
  const y = (n) => 202 - (183 * (n - lo)) / (hi - lo || 1);
  const unit = compare && !balance ? "%" : displayUnit(v);
  const svg = shape(root, "svg", {
    viewBox: [0, 0, w, h].join(" "),
    role: "group",
    "aria-label": v.title + "，" + unit,
  });
  const txt = (x, Y, s, align = "middle") => {
    const t = shape(svg, "text", { x, y: Y, "text-anchor": align });
    t.textContent = s;
  };
  for (const n of [...new Set([lo, (hi + lo) / 2, hi, 0])]) {
    shape(svg, "line", {
      x1: left - 4,
      x2: w,
      y1: y(n),
      y2: y(n),
      stroke: n === 0 ? "#60707a" : "#223037",
    });
    txt(left - 11, y(n) + 4, fmt(Math.abs(n) > 100 ? Math.round(n) : n), "end");
  }
  const highlights = [];
  const show = (i) => {
    const x = points[i];
    highlights.forEach((box, j) =>
      box.setAttribute("opacity", i === j ? ".09" : "0"),
    );
    $("point").textContent =
      x.month +
      "　" +
      fmt(x.value) +
      " " +
      displayUnit(v) +
      "　同比 " +
      change(x, balance) +
      (balance ? " " + displayUnit(v) : "") +
      "　去年同期 " +
      fmt(x.previous_year);
  };
  const tick = Math.ceil(58 / step);
  points.forEach((p, i) => {
    const x = left + i * step;
    const g = shape(svg, "g", {
      role: "button",
      tabindex: 0,
      "aria-label": p.month + " " + fmt(val(p)) + " " + unit,
    });
    highlights.push(
      shape(g, "rect", {
        x,
        y: 5,
        width: step,
        height: 201,
        fill: colors[selected],
        opacity: 0,
      }),
    );
    const bar = (offset, size, n, color) => {
      if (n === null) {
        txt(x + step / 2, 190, "·");
        return;
      }
      shape(g, "rect", {
        x: x + step * offset,
        y: Math.min(y(0), y(n)),
        width: step * size,
        height: Math.abs(y(n) - y(0)),
        rx: 1.5,
        fill: color,
      });
    };
    if (compare)
      bar(0.19, 0.62, val(p), val(p) < 0 ? "#f89f88" : colors[selected]);
    else {
      bar(0.12, 0.36, p.value, colors[selected]);
      bar(0.52, 0.36, p.previous_year, "#485965");
    }
    if ((points.length - 1 - i) % tick === 0)
      txt(x + step / 2, 228, p.month.slice(2).replace("-", "/"));
    g.onpointerenter = g.onfocus = g.onclick = () => show(i);
    g.onkeydown = (e) => {
      if (e.key === "Enter" || e.key === " ") show(i);
    };
  });
  show(points.length - 1);
  $("ikey").textContent = compare
    ? (balance ? "同比变化 · " + unit : "同比增速 · %") +
      "　橙色为负值，缺少对比基数时显示圆点"
    : "彩色为当月，灰色为去年同期 · " + unit + "　移动或点选柱形查看明细";
}
function render() {
  const v = views[selected],
    r = v.reports[metric[selected]],
    balance = r.metric === "balance";
  const points = available(r).slice(-windowSize),
    through = points.at(-1).month;
  toggle("align", Number(aligned), (i) => (aligned = Boolean(i)));
  toggle(
    "windows",
    [6, 12, 24].indexOf(windowSize),
    (i) => (windowSize = [6, 12, 24][i]),
  );
  toggle("measure", Number(compare), (i) => (compare = Boolean(i)));
  $("state").textContent =
    (aligned ? "四项统一截至 " + common : "各项按最新发布月份展示") +
    "　·　每天检查官方数据，点击下方指标切换";
  cards();
  $("ititle").textContent = (r.region === "JP" ? "日本" : "香港") + v.title;
  $("segments").replaceChildren();
  for (const text of Object.values(v.metrics))
    add($("segments"), "button", text);
  toggle("segments", metric[selected], (i) => (metric[selected] = i));
  chart(points, v, balance);
  $("verified").textContent =
    "数据截至 " +
    through +
    "　·　来源核验 " +
    r.checked.slice(0, 16).replace("T", " ") +
    " UTC";
  $("iwarn").textContent = v.warnings.length
    ? "当前展示上次核验的数据，请检查统计月份和来源核验时间。"
    : "";
  $("columns").replaceChildren();
  $("ivalues").replaceChildren();
  const chip = r.region === "JP";
  for (const col of [
    "月份",
    v.metrics[r.metric] + " · " + v.label,
    "去年同期",
    balance ? "同比变化" : "同比",
    "环比",
    ...(chip ? ["销售数量", "其他出货"] : []),
  ])
    add($("columns"), "th", col);
  for (const x of [...points].reverse()) {
    const tr = add($("ivalues"), "tr");
    for (const val of [
      x.month,
      fmt(x.value),
      fmt(x.previous_year),
      change(x, balance),
      fmt(x.mom_pct, "%", true),
      ...(chip
        ? [fmt(x.components.sales), fmt(x.components.other_shipments)]
        : []),
    ])
      add(tr, "td", val);
  }
  $("about").textContent = r.methodology.scope;
  add($("about"), "small", r.source);
  $("irefs").replaceChildren();
  r.source_urls.forEach((url, i) => {
    const a = add(
      $("irefs"),
      "a",
      i === 0
        ? "官方数据 ↗"
        : i === 1
          ? "使用条款 ↗"
          : "月报 " + (i - 1) + " ↗",
    );
    a.href = url;
    a.target = "_blank";
    a.rel = "noreferrer";
  });
  $("snippet").textContent =
    v.name +
    " " +
    JSON.stringify({ metric: r.metric, months: points.length, through });
  $("icopy").textContent = "复制调用";
  $("icopy").onclick = async () => {
    try {
      await navigator.clipboard.writeText($("snippet").textContent);
      $("icopy").textContent = "已复制";
    } catch {
      $("icopy").textContent = "请手动复制";
    }
  };
  $("export").onclick = () => {
    const a = document.createElement("a");
    a.download = v.name + "-" + r.metric + "-" + through + ".json";
    a.href = URL.createObjectURL(
      new Blob(
        [
          JSON.stringify(
            { ...r, months: points, through, warnings: v.warnings },
            null,
            2,
          ),
        ],
        { type: "application/json" },
      ),
    );
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 4000);
  };
}
async function init() {
  try {
    const res = await fetch("/api/industry");
    if (!res.ok) throw Error();
    views = await res.json();
    common = views.map((v) => v.reports[0].through).sort()[0];
    const canAlign = views.every((v) =>
      v.reports[0].months.some((x) => x.month === common),
    );
    $("align").hidden = !canAlign;
    if (!canAlign) aligned = false;
    $("iview").hidden = false;
    render();
    let task;
    window.addEventListener("resize", () => {
      clearTimeout(task);
      task = setTimeout(render, 160);
    });
  } catch {
    $("iview").hidden = true;
    $("state").textContent = "数据暂时无法加载。";
    add($("state"), "button", "重新加载").onclick = () => location.reload();
  }
}
init();
