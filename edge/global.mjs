import { alignWorld } from "./alignment.mjs";
const $ = (id) => document.getElementById(id),
  node = (tag, text = "", cl = "") => {
    const e = document.createElement(tag);
    e.textContent = text;
    e.className = cl;
    return e;
  };
const core = ["CN", "US", "KR", "TW", "JP", "HK"],
  colors = [
    "#58e5c1",
    "#78acff",
    "#ffb769",
    "#df9eff",
    "#ff818c",
    "#d8e684",
    "#7bdeff",
    "#f2efdf",
    "#9c9cff",
    "#ffc2ae",
    "#a2c788",
    "#cea47d",
  ];
const regions = new Intl.DisplayNames(["zh-Hans"], { type: "region" }),
  english = new Intl.DisplayNames(["en"], { type: "region" });
const name = (c) =>
  ({ TW: "台湾地区", CN: "中国大陆", HK: "香港", MO: "澳门" })[c] ||
  raw?.labels?.[c] ||
  (/^[A-Z]{2}$/.test(c) ? regions.of(c) : c);
const button = (text, fn, on) => {
  const b = node("button", text);
  b.onclick = fn;
  if (on !== undefined) b.setAttribute("aria-pressed", on);
  return b;
};
const press = (id, n) =>
  Array.from($(id).children).forEach((b, i) =>
    b.setAttribute("aria-pressed", i === n),
  );
const get = async (path) => {
  const r = await fetch("/api/world" + path);
  if (!r.ok) throw Error("fetch");
  return r.json();
};
let loadedHash = false,
  marketsSaved = core.slice();
function preset() {
  if (key.startsWith("tw_"))
    return ["2330", "2454", "2317", "2303", "3711", "2382"].filter(
      (c) => raw.rows[c],
    );
  if (raw.labels) return Object.keys(raw.rows);
  if (raw.indicator.group === "供需与库存")
    return ["CN", "US", "IN", "BR", "AR", "JP"].filter((c) => raw.rows[c]);
  return core.slice();
}
let list,
  sel = core.slice(),
  raw,
  group,
  key,
  view = 0,
  cut,
  aligned,
  track,
  pos,
  version = 0,
  months = 24;
const item = (k) => list.metrics.find((m) => m.metric === k),
  color = (c) => colors[sel.indexOf(c)],
  hs = () => key.startsWith("hs");
const scaleDisplay = (v, unit) =>
  unit === "千新台币" || unit === "千吨" ? v * 1000 : v;
const prettyUnit = (u) =>
  u === "千新台币" ? "新台币" : u === "千吨" ? "吨" : u;
const val = (v, u = "") => {
  if (v == null) return "—";
  v = scaleDisplay(v, u);
  let scale = 1,
    suffix = "";
  for (const [limit, tag] of [
    [1e12, "万亿"],
    [1e8, "亿"],
    [1e4, "万"],
  ])
    if (Math.abs(v) >= limit) {
      scale = limit;
      suffix = tag;
      break;
    }
  return (
    (v / scale).toLocaleString("zh-CN", {
      maximumFractionDigits: Math.abs(v) < 1 ? 4 : 2,
    }) +
    suffix +
    (u === "%" ? "%" : "")
  );
};
const dot = (c) => {
  const s = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  s.setAttribute("viewBox", "0 0 10 10");
  const d = document.createElementNS(s.namespaceURI, "circle");
  d.setAttribute("r", 4);
  d.setAttribute("cx", 5);
  d.setAttribute("cy", 5);
  d.setAttribute("fill", color(c));
  s.append(d);
  return s;
};
function updateOptions() {
  const q = $("search")
    .value.trim()
    .toLowerCase()
    .replace("台积电", "台積電")
    .replace("tsmc", "2330");
  const entries = (raw?.labels ? Object.keys(raw.rows) : list.markets)
    .filter(
      (c) =>
        !sel.includes(c) &&
        [c, name(c), raw?.labels ? c : english.of(c)].some((x) =>
          x.toLowerCase().includes(q),
        ),
    )
    .sort(
      (a, b) =>
        Number(!!raw?.rows[b]) - Number(!!raw?.rows[a]) || a.localeCompare(b),
    );
  $("options").replaceChildren(
    new Option(
      entries.length ? "+ 添加对比  ·  " + entries.length : "没有匹配的市场",
      "",
    ),
    ...entries.map(
      (c) =>
        new Option(
          c + "  " + name(c) + (raw && !raw.rows[c] ? "（暂无）" : ""),
          c,
        ),
    ),
  );
}
function chips() {
  $("markets").replaceChildren(
    ...sel.map((c) => {
      const b = button(
        name(c) +
          (raw && !raw.rows[c] ? " · 缺数" : "") +
          (sel.length > 1 ? "  ×" : ""),
        () => {
          if (sel.length > 1) {
            sel = sel.filter((x) => x !== c);
            render();
          }
        },
      );
      b.prepend(dot(c));
      b.title = c + " " + name(c);
      return b;
    }),
  );
  updateOptions();
}
function select(k) {
  key = k;
  group = item(k).group;
  const outgoing = key.endsWith("_out");
  const groups = [...new Set(list.metrics.map((m) => m.group))];
  $("sectors").replaceChildren(
    ...groups.map((g) =>
      button(
        g,
        () =>
          select(
            list.metrics.find(
              (m) =>
                m.group === g && !m.metric.endsWith(outgoing ? "_in" : "_out"),
            ).metric,
          ),
        g === group,
      ),
    ),
  );
  $("metric").replaceChildren(
    ...list.metrics
      .filter(
        (m) =>
          m.group === group && !m.metric.endsWith(outgoing ? "_in" : "_out"),
      )
      .map((m) => new Option(m.label, m.metric)),
  );
  $("metric").value = k;
  $("flow").hidden = !hs();
  press("flow", +outgoing);
  const chain = $("chain");
  chain.replaceChildren();
  chain.hidden = group !== "芯片与电子";
  if (!chain.hidden)
    for (const [code, title] of [
      ["381800", "掺杂材料"],
      ["848620", "制造设备"],
      ["8542", "集成电路"],
      ["854231", "处理器"],
      ["854232", "存储器"],
      ["8534", "印刷电路"],
      ["8471", "计算机"],
    ]) {
      const id = "hs" + code + (outgoing ? "_out" : "_in");
      if (chain.children.length) chain.append(node("span", "/"));
      chain.append(button(title, () => select(id), id === key));
    }
  if (group === "供需与库存") {
    chain.hidden = false;
    for (const [part, title] of [
      ["production", "产量"],
      ["use", "国内消费"],
      ["imports", "进口量"],
      ["exports", "出口量"],
      ["stocks", "期末库存"],
    ]) {
      const id = k.split("_")[0] + "_" + part;
      chain.append(button(title, () => select(id), id === k));
    }
  }
  load(k);
}
async function load(k) {
  const stamp = ++version;
  $("data").hidden = true;
  const prior = raw;
  if (prior && !prior.labels) marketsSaved = sel.slice();
  raw = null;
  $("coverage").textContent = "";
  $("state").textContent = "正在核对" + item(k).label + "…";
  chips();
  try {
    const data = await get("/" + k);
    if (stamp !== version) return;
    raw = data;
    if (!loadedHash) {
      const [id, ...refs] = location.hash.slice(1).split(".");
      if (
        id === k &&
        refs.length &&
        refs.length <= 12 &&
        refs.every(
          (c) =>
            Object.hasOwn(raw.rows, c) ||
            (!raw.labels && list.markets.includes(c)),
        )
      )
        sel = [...new Set(refs)];
      else if (raw.labels || raw.indicator.group === "供需与库存")
        sel = preset();
      loadedHash = true;
    } else if (raw.labels) {
      if (!prior?.labels || !sel.every((c) => Object.hasOwn(raw.rows, c)))
        sel = preset();
    } else if (
      raw.indicator.group === "供需与库存" &&
      prior?.indicator.group !== raw.indicator.group
    )
      sel = preset();
    else if (
      !prior ||
      prior.labels ||
      (prior.indicator.group === "供需与库存" &&
        raw.indicator.group !== "供需与库存")
    )
      sel =
        prior?.indicator.group === "供需与库存"
          ? core.slice()
          : marketsSaved.slice();
    $("search").value = "";
    $("search").placeholder = k.startsWith("tw_")
      ? "输入公司代码或简称"
      : raw.labels
        ? k.startsWith("us_")
          ? "搜索制造业行业"
          : "搜索价格基准"
        : "输入名称或两位代码";
    $("reset").textContent = "恢复默认";
    $("leaders").hidden = !!raw.labels && !k.startsWith("tw_");
    const annual = data.indicator.frequency === "Y";
    const periods = data.periods;
    cut = periods.at(-1);
    $("coverage").textContent =
      Object.keys(raw.rows).length +
      (k.startsWith("tw_")
        ? " 家公司  ·  "
        : raw.labels
          ? k.startsWith("us_")
            ? " 个行业  ·  "
            : " 项基准  ·  "
          : " 地有记录  ·  ") +
      (annual ? "年度" : "月度") +
      "  /  " +
      data.indicator.unit;
    $("end").replaceChildren(
      ...periods
        .slice()
        .reverse()
        .map((t) => new Option("截至 " + t, t)),
    );
    const options = annual
      ? [5, 10, periods.length]
      : [12, 24, Math.min(36, periods.length)];
    $("window").replaceChildren(
      ...[...new Set(options.filter((x) => x <= periods.length))].map(
        (x) => new Option(x + (annual ? " 年" : " 个月"), x),
      ),
    );
    $("window").value = annual
      ? periods.length
      : months > 24
        ? Math.min(36, periods.length)
        : Math.min(months, periods.length);
    $("state").textContent = "";
    $("data").hidden = false;
    render();
  } catch (e) {
    console.error(e);
    if (stamp === version) {
      $("state").textContent = "暂时无法展示，请重试。 ";
      $("state").append(button("重新加载", () => load(k)));
    }
  }
}
function render() {
  if (!raw) return;
  $("state").textContent = "";
  const { indicator: m, rows, periods } = raw;
  const n = +$("window").value;
  aligned = alignWorld(periods, rows, sel, cut, n, m.unit);
  const { values, change, latest_common, missing_markets } = aligned;
  const base = aligned.periods.findIndex((_, i) =>
    sel.every((c) => values[c][i] > 0),
  );
  if (view === 2 && base < 0) view = 0;
  $("mode").lastElementChild.disabled = base < 0;
  $("mode").lastElementChild.title =
    base < 0 ? "需要同一时期各地均有正数值" : "";
  track =
    view === 0
      ? values
      : view === 1
        ? change
        : Object.fromEntries(
            sel.map((c) => [
              c,
              values[c].map((v, i) =>
                v == null || i < base ? null : (v * 100) / values[c][base],
              ),
            ]),
          );
  pos = latest_common
    ? aligned.periods.indexOf(latest_common)
    : aligned.periods.length - 1;
  chips();
  press("mode", view);
  $("title").textContent = m.label;
  $("unit").textContent =
    m.scope +
    "  ·  " +
    (hs() ? "HS " + m.code + "  ·  " : "") +
    (view === 0
      ? prettyUnit(m.unit)
      : view === 1
        ? "同比 " + (aligned.change_unit === "pp" ? "百分点" : "%")
        : aligned.periods[base] + " = 100");
  $("common").disabled = !latest_common;
  $("scope").textContent = latest_common
    ? "最新共同期 " + latest_common + " · 点击名称突出曲线"
    : "当前范围没有覆盖全部所选对象的共同期";
  $("col").textContent = prettyUnit(m.unit);
  $("growth").textContent = aligned.change_unit === "pp" ? "同比 / 点" : "同比";
  $("checked").textContent =
    { published: "已发布", bundled: "随附快照", cached: "上次缓存" }[
      raw.delivery
    ] +
    "  ·  核对日期 " +
    raw.checked +
    "  ·  " +
    aligned.periods[0] +
    " — " +
    cut;
  $("notes").textContent = [
    missing_markets.length
      ? "本期范围缺少" + missing_markets.map(name).join("、") + "。"
      : "",
    raw.metric === "demand" ? "香港本地用电请查看港日月表。" : "",
    raw.note,
    "空值留白，不补零。",
    ["千吨", "千新台币"].includes(m.unit)
      ? "图中数值已乘一千，逐期表和导出保留原始单位。"
      : "",
    Date.now() - Date.parse(raw.checked) > 3 * 864e5
      ? "数据源已超过三天未核对。"
      : "",
  ].join("");
  $("credit").textContent = raw.source;
  $("links").replaceChildren(
    ...raw.source_urls.map((u, i) => {
      const a = node(
        "a",
        key.startsWith("us_")
          ? [
              "美国普查局 ↗　",
              "电子 ↗　",
              "机械 ↗　",
              "电气 ↗　",
              "运输 ↗",
            ][i]
          : [
              "原始数据 ↗　",
              "使用条款 ↗　",
              "台湾地区原表 ↗　",
              "开放条款 ↗　",
              "香港原表 ↗　",
              "香港条款 ↗　",
              "月均汇率 ↗",
            ][i],
      );
      a.href = u;
      return a;
    }),
  );
  const t = node("table"),
    header = node("tr");
  for (const text of [
    "时期",
    ...sel.map(
      (c) =>
        name(c) +
        " (" +
        (view === 0 ? m.unit : view === 1 ? aligned.change_unit : "指数") +
        ")",
    ),
  ])
    header.append(node("th", text));
  t.append(header);
  aligned.periods.forEach((date, i) => {
    const r = node("tr");
    r.append(node("td", date));
    for (const c of sel)
      r.append(
        node(
          "td",
          track[c][i]?.toLocaleString("zh-CN", { maximumFractionDigits: 5 }) ??
            "—",
        ),
      );
    t.append(r);
  });
  $("table").replaceChildren(t);
  highlight = null;
  history.replaceState(null, "", "#" + key + "." + sel.join("."));
  draw();
  rank();
}
let highlight = null;
function rank() {
  const v = (c) => aligned.values[c][pos];
  const sorted = [...sel].sort(
    (a, b) => (v(b) ?? -Infinity) - (v(a) ?? -Infinity),
  );
  const max = Math.max(1, ...sel.map((c) => Math.abs(v(c) ?? 0)));
  $("when").textContent = aligned.periods[pos];
  $("ranking").replaceChildren(
    ...sorted.map((c) => {
      const b = button(
        "",
        () => {
          highlight = highlight === c ? null : c;
          draw();
          rank();
        },
        highlight === c,
      );
      b.className = "rank";
      const tag = node("span", name(c));
      tag.prepend(dot(c));
      b.title =
        name(c) +
        " · " +
        (v(c)?.toLocaleString("zh-CN", { maximumFractionDigits: 6 }) ??
          "暂无数据") +
        " " +
        raw.indicator.unit;
      const pct = aligned.change[c][pos],
        bar = document.createElementNS("http://www.w3.org/2000/svg", "svg"),
        rect = document.createElementNS(bar.namespaceURI, "rect");
      bar.setAttribute("class", "length");
      rect.setAttribute("width", (100 * Math.abs(v(c) ?? 0)) / max + "%");
      rect.setAttribute("height", "100%");
      rect.setAttribute("fill", color(c));
      rect.setAttribute("opacity", ".1");
      bar.append(rect);
      b.append(
        bar,
        tag,
        node("span", val(v(c), raw.indicator.unit)),
        node(
          "span",
          pct == null
            ? "—"
            : (pct > 0 ? "+" : "") +
                pct.toFixed(1) +
                (aligned.change_unit === "pp" ? "" : "%"),
          pct > 0 ? "up" : pct < 0 ? "down" : "",
        ),
      );
      return b;
    }),
  );
}
const canvas = $("lines"),
  pad = 60;
function draw() {
  if (!raw || !aligned || !canvas.clientWidth) return;
  const w = canvas.clientWidth,
    h = canvas.clientHeight,
    r = devicePixelRatio || 1;
  canvas.width = Math.round(w * r);
  canvas.height = Math.round(h * r);
  const ctx = canvas.getContext("2d");
  ctx.scale(r, r);
  const nums = Object.values(track).flat().filter(Number.isFinite);
  const dates = aligned.periods,
    N = dates.length;
  const lo = Math.min(...nums, 0),
    hi = Math.max(...nums, 0),
    span = hi - lo || 1;
  const x = (i) => pad + (w - pad - 10) * (N === 1 ? 0.5 : i / (N - 1)),
    y = (v) => h - 30 - ((v - lo) / span) * (h - 48);
  ctx.font = "11px ui-monospace,monospace";
  ctx.fillStyle = "#9eacb8";
  ctx.textAlign = "right";
  ctx.strokeStyle = "#243039";
  for (let j = 0; j <= 4; j++) {
    const v = lo + (span * j) / 4;
    ctx.fillText(
      val(v, view === 0 ? raw.indicator.unit : ""),
      pad - 8,
      y(v) + 4,
      pad - 9,
    );
    ctx.beginPath();
    ctx.moveTo(pad, y(v));
    ctx.lineTo(w - 10, y(v));
    ctx.stroke();
  }
  const labels = Math.min(N, Math.max(2, Math.floor((w - pad) / 105)));
  for (let i = 0; i < labels; i++) {
    const j = labels === 1 ? 0 : Math.round(((N - 1) * i) / (labels - 1));
    ctx.textAlign = i === labels - 1 ? "right" : i === 0 ? "left" : "center";
    ctx.fillText(dates[j], x(j), h - 6);
  }
  ctx.setLineDash([3, 4]);
  ctx.strokeStyle = "#79838c";
  ctx.beginPath();
  ctx.moveTo(x(pos), 6);
  ctx.lineTo(x(pos), h - 26);
  ctx.stroke();
  ctx.setLineDash([]);
  for (const c of sel) {
    ctx.globalAlpha = highlight && highlight !== c ? 0.15 : 1;
    ctx.strokeStyle = color(c);
    ctx.fillStyle = color(c);
    ctx.lineWidth = highlight === c ? 3 : 1.85;
    ctx.lineJoin = "round";
    const a = track[c];
    ctx.beginPath();
    a.forEach((v, i) => {
      if (v != null) {
        if (a[i - 1] == null) ctx.moveTo(x(i), y(v));
        else ctx.lineTo(x(i), y(v));
      }
    });
    ctx.stroke();
    a.forEach((v, i) => {
      if (v != null && (i === pos || a[i - 1] == null || a[i + 1] == null)) {
        ctx.beginPath();
        ctx.arc(x(i), y(v), i === pos ? 4 : 2.2, 0, Math.PI * 2);
        ctx.fill();
      }
    });
  }
  ctx.globalAlpha = 1;
  if (!nums.length) {
    ctx.textAlign = "center";
    ctx.fillStyle = "#d8dfe4";
    ctx.fillText("所选范围暂无可用数值", w / 2, h / 2);
  }
}
function move(i) {
  if (!aligned) return;
  pos = Math.min(aligned.periods.length - 1, Math.max(0, i));
  rank();
  draw();
}
new ResizeObserver(draw).observe(canvas);
canvas.onpointermove = canvas.onpointerdown = (e) => {
  if (raw)
    move(
      Math.round(
        ((e.clientX - canvas.getBoundingClientRect().left - pad) /
          (canvas.clientWidth - pad - 10)) *
          (aligned.periods.length - 1),
      ),
    );
};
canvas.onkeydown = (e) => {
  if (["ArrowLeft", "ArrowRight"].includes(e.key)) {
    e.preventDefault();
    move(pos + (e.key === "ArrowLeft" ? -1 : 1));
  }
};
$("common").onclick = () =>
  move(aligned.periods.indexOf(aligned.latest_common));
$("mode")
  .querySelectorAll("button")
  .forEach(
    (b, i) =>
      (b.onclick = () => {
        view = i;
        render();
      }),
  );
$("flow")
  .querySelectorAll("button")
  .forEach(
    (b, i) =>
      (b.onclick = () => select(key.split("_")[0] + (i ? "_out" : "_in"))),
  );
$("metric").onchange = (e) => select(e.target.value);
$("search").oninput = updateOptions;
$("search").onkeydown = (e) => {
  if (e.key === "Enter" && $("options").length > 1) {
    $("options").selectedIndex = 1;
    $("options").onchange();
  }
};
$("options").onchange = () => {
  const c = $("options").value;
  if (!c) return;
  if (sel.length >= 12) {
    $("state").textContent = "最多选择 12 项，请先移除一项。";
    $("options").value = "";
    return;
  }
  sel.push(c);
  $("search").value = "";
  chips();
  render();
};
$("reset").onclick = () => {
  sel = preset();
  $("search").value = "";
  chips();
  render();
};
$("leaders").onclick = () => {
  if (!raw) return;
  const i = raw.periods.indexOf(cut);
  const a = Object.entries(raw.rows)
    .filter(([, v]) => v[i] != null)
    .sort((a, b) => b[1][i] - a[1][i])
    .slice(0, 6);
  if (a.length) {
    sel = a.map(([c]) => c);
    render();
  }
};
$("end").onchange = (e) => {
  cut = e.target.value;
  render();
};
$("window").onchange = (e) => {
  if (raw.indicator.frequency === "M") months = +e.target.value;
  render();
};
const params = () => ({
  metric: key,
  markets: sel,
  periods: +$("window").value,
  through: cut,
});
$("export").onclick = () => {
  const a = node("a");
  a.href = URL.createObjectURL(
    new Blob(
      [
        JSON.stringify(
          {
            query: params(),
            indicator: raw.indicator,
            source: raw.source,
            urls: raw.source_urls,
            checked: raw.checked,
            note: raw.note,
            ...aligned,
          },
          null,
          2,
        ),
      ],
      { type: "application/json" },
    ),
  );
  a.download = "tickerlight-" + key + "-" + cut + ".json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1500);
};
$("copy").onclick = async () => {
  const txt = JSON.stringify({ name: "compare_markets", arguments: params() });
  try {
    await navigator.clipboard.writeText(txt);
    $("copy").textContent = "已复制";
    setTimeout(() => ($("copy").textContent = "复制 MCP 参数"), 1800);
  } catch {
    $("state").textContent = txt;
  }
};
try {
  list = await get("");
  const priority = [
    "自主申报贸易",
    "企业经营",
    "美国制造业",
    "供需与库存",
    "商品价格",
  ];
  list.metrics.sort(
    (a, b) =>
      (priority.includes(a.group) ? priority.indexOf(a.group) : 9) -
      (priority.includes(b.group) ? priority.indexOf(b.group) : 9),
  );
  $("universe").textContent =
    list.markets.length +
    " 个国家和地区  /  " +
    list.metrics.length +
    " 条序列  ·  各指标覆盖不同";
  const [k, ...markets] = location.hash.slice(1).split(".");
  if (
    markets.length &&
    markets.length <= 12 &&
    markets.every((c) => list.markets.includes(c))
  )
    sel = [...new Set(markets)];
  select(item(k) ? k : "reported_exports");
} catch {
  $("universe").textContent = "指标目录加载失败，请刷新页面。";
}
