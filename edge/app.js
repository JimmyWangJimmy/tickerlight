"use strict";
const $ = (q) => document.querySelector(q),
  all = (q) => document.querySelectorAll(q);
const endpoint = location.origin + "/api/mcp";
const prompts = [
  "比较 NVDA、AMD 和 MSFT 的 20 日动量与波动率，哪只股票的排名变化最大？",
  "腾讯最近一周的英文维基浏览量有何变化？对照公司公告，区分事实与猜测。",
  "贵州茅台最近五个披露日的融资净买入额，与同期股价方向一致吗？",
];
const canvas = $("#wave"),
  ctx = canvas.getContext("2d");
let tab = 0;
function draw() {
  if (!ctx) return;
  const { width: w, height: h } = canvas.getBoundingClientRect(),
    d = Math.min(devicePixelRatio || 1, 2);
  canvas.width = w * d;
  canvas.height = h * d;
  ctx.scale(d, d);
  const mobile = w <= 660;
  const left = mobile ? -w * 0.12 : w * 0.35,
    width = w - left,
    top = mobile ? h - 245 : 0,
    height = mobile ? 242 : h;
  ctx.save();
  ctx.translate(left, top);
  const bg = ctx.createRadialGradient(
    width * 0.65,
    height * 0.51,
    0,
    width * 0.65,
    height * 0.51,
    width * 0.55,
  );
  bg.addColorStop(0, "#0c3639");
  bg.addColorStop(0.62, "#0a1a22");
  bg.addColorStop(1, "#090c10");
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, width, height);
  const density = mobile ? 30 : 48;
  ctx.fillStyle = "#89dac34a";
  for (let x = 0; x < width; x += density)
    for (let y = 0; y < height; y += density) ctx.fillRect(x, y, 1.1, 1.1);
  // Procedural signal field, decorative only. No sampled prices.
  const point = (u, v) => {
    const ridge = (center, r) => Math.exp(-Math.pow((u - center) / r, 2));
    const a = 0.64 + 0.1 * Math.sin(4.7 * v + tab * 0.7);
    const z =
      (0.31 + 0.07 * Math.cos(v * 5 + tab)) * ridge(a, 0.098 + 0.022 * v) +
      0.16 * ridge(0.29 + 0.14 * v, 0.08) +
      0.23 * ridge(0.96 - 0.09 * v, 0.092);
    return [
      width * u,
      height *
        (0.52 +
          0.34 * v -
          z +
          0.042 * Math.sin(16 * u + 7 * v + tab) +
          0.019 * Math.cos(29 * u - 6 * v)),
    ];
  };
  const rows = mobile ? 43 : 76,
    cols = mobile ? 100 : 160;
  for (let i = 0; i <= rows; i++) {
    const v = i / rows;
    ctx.beginPath();
    for (let j = 0; j <= cols; j++) {
      let [x, y] = point(j / cols, v);
      j ? ctx.lineTo(x, y) : ctx.moveTo(x, y);
    }
    ctx.lineTo(width, height);
    ctx.lineTo(0, height);
    ctx.closePath();
    ctx.fillStyle = "rgba(7,17,25,0.13)";
    ctx.fill();
    ctx.beginPath();
    for (let j = 0; j <= cols; j++) {
      let [x, y] = point(j / cols, v);
      j ? ctx.lineTo(x, y) : ctx.moveTo(x, y);
    }
    ctx.strokeStyle =
      "rgba(88,245,209," + (0.13 + 0.61 * Math.pow(Math.cos(v * 4.7), 4)) + ")";
    ctx.lineWidth = i % 12 === 0 ? 1.15 : 0.67;
    ctx.stroke();
    for (let j = 1; j <= cols; j += 2) {
      const [x, y] = point(j / cols, v);
      ctx.fillStyle =
        "rgba(168,255,235," + (0.16 + 0.6 * Math.pow(1 - v, 2)) + ")";
      ctx.fillRect(x, y, 1.3, 1.3);
      if (i > 0) {
        ctx.beginPath();
        ctx.moveTo(...point(j / cols, (i - 1) / rows));
        ctx.lineTo(x, y);
        ctx.strokeStyle = "#78d6ff26";
        ctx.lineWidth = 0.55;
        ctx.stroke();
      }
    }
  }
  const fade = ctx.createLinearGradient(0, 0, width, 0);
  fade.addColorStop(0, "#090c10");
  fade.addColorStop(0.18, mobile ? "#090c1022" : "#090c10bc");
  fade.addColorStop(0.43, "#090c1000");
  ctx.fillStyle = fade;
  ctx.fillRect(0, 0, width, height);
  const bottom = ctx.createLinearGradient(0, 0, 0, height);
  bottom.addColorStop(0, "#090c10");
  bottom.addColorStop(0.23, "#090c1000");
  bottom.addColorStop(0.7, "#090c1000");
  bottom.addColorStop(1, "#090c10");
  ctx.fillStyle = bottom;
  ctx.fillRect(0, 0, width, height);
  ctx.restore();
}
let frame;
new ResizeObserver(() => {
  cancelAnimationFrame(frame);
  frame = requestAnimationFrame(draw);
}).observe(canvas);
function choose(i) {
  tab = i;
  $("#prompt").textContent = prompts[i];
  $(".caption span").textContent = "0" + (i + 1) + "  /  03";
  all("[data-tab]").forEach((el) =>
    el.setAttribute("aria-pressed", String(+el.dataset.tab === i)),
  );
  draw();
}
all("[data-tab]").forEach((b) => (b.onclick = () => choose(+b.dataset.tab)));
choose(0);
const formats = {
  url: [
    endpoint,
    "鉴权方式选 Bearer Token。只粘贴密钥本身，不要在网址中添加密钥。",
  ],
  json: [
    JSON.stringify(
      {
        mcpServers: {
          tickerlight: {
            type: "http",
            url: endpoint,
            headers: { Authorization: "Bearer <YOUR_KEY>" },
          },
        },
      },
      null,
      2,
    ),
    "将 <YOUR_KEY> 替换为个人密钥。此模板适用于支持自定义请求头的客户端，请勿公开配置文件。",
  ],
  codex: [
    '[mcp_servers.tickerlight]\nurl = "' +
      endpoint +
      '"\nbearer_token_env_var = "TICKERLIGHT_API_KEY"',
    "将配置写入 config.toml，并为 Codex 进程设置 TICKERLIGHT_API_KEY 环境变量。",
  ],
};
function format(key) {
  const [value, help] = formats[key];
  $("#config").textContent = value;
  $("#note").textContent = help;
  all("[data-format]").forEach((el) =>
    el.setAttribute("aria-pressed", String(el.dataset.format === key)),
  );
}
all("[data-format]").forEach(
  (b) => (b.onclick = () => format(b.dataset.format)),
);
format("url");
for (const [title, items] of [
  [
    "全球对比",
    [
      ["world_catalog", "查看全球指标、市场代码与贸易方向"],
      ["compare_markets", "对齐多个市场的产业、用电、贸易与宏观数据"],
    ],
  ],
  [
    "产业数据",
    [
      ["hk_merchandise_trade", "香港进口、出口、贸易总额与差额"],
      ["hk_container_throughput", "香港集装箱吞吐量及葵青码头分项"],
      ["hk_electricity_consumption", "香港本地用电量与用户分类"],
      [
        "jp_semiconductor_shipments",
        "日本 MOS、微控制器、存储器、标准线性电路出货量",
      ],
    ],
  ],
  [
    "研究数据对照",
    [["research_schema", "查询 CSMAR 与 RESSET 常见日行情字段，不含订阅数据"]],
  ],
  [
    "行情与历史价格",
    [
      ["coverage", "查看市场范围和数据限制"],
      ["resolve_symbol", "匹配证券代码，识别同名标的"],
      ["market_snapshot", "查询价格、涨跌幅、来源和延迟"],
      ["price_history", "获取分钟、日线或周线数据"],
    ],
  ],
  [
    "财报、事件与宏观",
    [
      ["quarterly_metrics", "核对利润、收入和报告期"],
      ["company_events", "检索新闻标题或公司公告"],
      ["macro_series", "查询中国 CPI 或美国国债收益率"],
    ],
  ],
  [
    "因子与另类数据",
    [
      ["factor_profile", "七项量价因子，支持同市场基准"],
      ["factor_screen", "对齐交易日期后对 2–6 个标的排名"],
      ["attention_trend", "公司英文维基词条浏览量"],
      ["developer_activity", "npm 软件包每日下载量"],
      ["hk_car_registrations", "香港私家车首次登记、品牌份额和同比"],
      ["margin_activity", "A 股融资余额、净买入与融券卖出量"],
    ],
  ],
  [
    "研究与复算",
    [
      ["compare_performance", "比较同一交易窗口的相对表现"],
      ["research_brief", "整理研究证据和反证"],
      ["follow_up", "对原有研究快照追问"],
      ["verify_research", "复算并核对快照摘要"],
    ],
  ],
]) {
  const details = document.createElement("details"),
    sum = document.createElement("summary");
  sum.textContent = title + " · " + items.length;
  details.append(sum);
  for (const [name, text] of items) {
    const row = document.createElement("div"),
      code = document.createElement("code");
    code.textContent = name;
    row.append(code, text);
    details.append(row);
  }
  $("#tools").append(details);
}
all("[data-copy]").forEach(
  (btn) =>
    (btn.onclick = async () => {
      const target = $("#" + btn.dataset.copy);
      try {
        await navigator.clipboard.writeText(target.value || target.textContent);
        const prior = [...btn.childNodes];
        btn.textContent = "已复制";
        btn.disabled = true;
        setTimeout(() => {
          btn.replaceChildren(...prior);
          btn.disabled = false;
        }, 1600);
      } catch {
        if (target.select) {
          target.type = "text";
          target.select();
          $("#proof").textContent = "请手动复制已选中的密钥。";
        } else {
          const range = document.createRange();
          range.selectNodeContents(target);
          getSelection().removeAllRanges();
          getSelection().addRange(range);
          $("#toast").textContent = "已选中，请手动复制";
          $("#toast").hidden = false;
          setTimeout(() => ($("#toast").hidden = true), 2400);
        }
      }
    }),
);
const dateText = (t) => new Date(t * 1000).toLocaleDateString("zh-CN");
const statusLine = $("#keyStatus"),
  secret = $("#secret");
function api(path = "", method = "GET") {
  return fetch("/api/keys" + path, {
    method,
    cache: "no-store",
    headers: { "X-TickerLight-Action": "keys" },
  });
}
let removing;
async function refresh() {
  const r = await api();
  if (r.status === 401) {
    $("#keys").hidden = true;
    return;
  }
  if (!r.ok) throw Error();
  const { keys } = await r.json();
  for (const link of [...all(".keylink"), $(".account")]) {
    link.href = "#keys";
    link.target = "_self";
    (link.querySelector("span") || link).textContent = "管理密钥";
  }
  $("#keys").hidden = false;
  $("#lablogin").hidden = true;
  $("#analyze").hidden = false;
  $("#keylist").replaceChildren();
  $("#issue").disabled = keys.length >= 5;
  statusLine.textContent = keys.length
    ? "已启用 " + keys.length + " / 5"
    : "尚未创建密钥。";
  for (const k of keys) {
    const div = document.createElement("div"),
      b = document.createElement("button");
    div.className = "keyrow";
    b.textContent = "撤销";
    b.onclick = () => {
      removing = k.id;
      $("#remove").showModal();
    };
    div.append(
      "ID " + k.id.slice(0, 8) + " · " + dateText(k.expires) + " 到期",
      b,
    );
    $("#keylist").append(div);
  }
}
async function check(key) {
  const v = "2026-07-28";
  const r = await fetch("/api/mcp", {
    method: "POST",
    redirect: "error",
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json, text/event-stream",
      "MCP-Protocol-Version": v,
      "Mcp-Method": "tools/list",
      Authorization: "Bearer " + key,
    },
    body: JSON.stringify({
      jsonrpc: "2.0",
      id: 1,
      method: "tools/list",
      params: { _meta: { "io.modelcontextprotocol/protocolVersion": v } },
    }),
  });
  if (!r.ok) throw Error();
  return (await r.json()).result.tools.length;
}
$("#issue").onclick = async () => {
  $("#issue").disabled = true;
  try {
    const r = await api("", "POST");
    if (r.status === 401) {
      location.reload();
      return;
    }
    if (r.status === 409) {
      await refresh();
      statusLine.textContent = "已达 5 把上限，请先撤销旧密钥。";
      return;
    }
    if (!r.ok) throw Error();
    const { key, id } = await r.json();
    $("#value").value = key;
    secret.showModal();
    $("#proof").textContent = "正在验证 MCP 连接…";
    try {
      const n = await check(key);
      $("#proof").textContent =
        "ID " + id.slice(0, 8) + " · 已验证，可用 " + n + " 个工具";
    } catch {
      $("#proof").textContent = "密钥已创建，暂时未能验证连接。";
    }
    await refresh();
  } catch {
    statusLine.textContent = "操作未完成，请刷新后核对密钥列表。";
  } finally {
    $("#issue").disabled = $("#keylist").children.length >= 5;
  }
};
$("#show").onclick = () => {
  const show = $("#value").type === "password";
  $("#value").type = show ? "text" : "password";
  $("#show").textContent = show ? "隐藏" : "显示";
};
$("#close").onclick = () => secret.close();
function clear() {
  $("#value").value = "";
  $("#value").type = "password";
  $("#show").textContent = "显示";
  $("#proof").textContent = "";
}
secret.onclose = clear;
window.addEventListener("pagehide", () => {
  secret.close();
  clear();
});
$("#cancel").onclick = () => $("#remove").close();
$("#revoke").onclick = async () => {
  $("#remove").close();
  try {
    const r = await api("/" + removing, "DELETE");
    if (!r.ok) throw Error();
    await refresh();
    statusLine.textContent = "密钥已撤销。";
  } catch {
    statusLine.textContent = "未能确认撤销，请刷新后核对。";
  }
};
refresh()
  .then(() => {
    if (["#keys", "#lab"].includes(location.hash))
      $(location.hash).scrollIntoView();
  })
  .catch(() => {
    $(".account").textContent = "重新登录";
  });

const studies = {
  factor_screen: [
    "NVDA, AMD, MSFT",
    "输入 2–6 个同市场代码，用逗号分隔。仅在所选标的中排名，波动率从低到高，其余从高到低。",
  ],
  factor_profile: [
    "NVDA, QQQ",
    "先输入股票，再输入同市场基准（可选），如 NVDA, QQQ。以最近 61 个共同收盘日计算。",
  ],
  attention_trend: [
    "HK.00700",
    "输入已覆盖公司的证券代码，如 HK.00700、NVDA 或 SH.600519。浏览量反映关注度，不代表情绪或销量。",
  ],
  developer_activity: [
    "typescript",
    "输入 npm 非作用域包名，如 react 或 typescript。自动构建也会产生下载，不能当作用户数。",
  ],
  margin_activity: [
    "SH.600519",
    "输入沪深股票代码。融资净买入是融资买入额减去偿还额，仅覆盖融资交易。",
  ],
};
const output = $("#output"),
  labStatus = $("#labstatus"),
  runButton = $("#analyze"),
  subjects = $("#subjects"),
  metric = $("#metric");
let studyName,
  revision = 0;
function resetLab() {
  revision++;
  output.replaceChildren();
  labStatus.textContent = "";
  runButton.disabled = false;
}
function selectStudy(name) {
  resetLab();
  studyName = name;
  subjects.value = studies[name][0];
  $("#labhint").textContent = studies[name][1];
  metric.hidden = name !== "factor_screen";
  all("[data-lab]").forEach((b) =>
    b.setAttribute("aria-pressed", String(b.dataset.lab === name)),
  );
}
all("[data-lab]").forEach(
  (b) => (b.onclick = () => selectStudy(b.dataset.lab)),
);
selectStudy("factor_screen");
subjects.oninput = resetLab;
metric.onchange = resetLab;
subjects.onkeydown = (e) => {
  if (e.key === "Enter" && !runButton.hidden && !e.isComposing)
    runButton.click();
};
function element(tag, text, parent = output) {
  const el = document.createElement(tag);
  el.textContent = text;
  parent.append(el);
  return el;
}
const number = (x, suffix = "") =>
  x == null
    ? "—"
    : x.toLocaleString("zh-CN", { maximumFractionDigits: 2 }) + suffix;
async function query(name, args) {
  const v = "2026-07-28";
  const response = await fetch("/api/lab", {
    method: "POST",
    redirect: "error",
    cache: "no-store",
    headers: {
      "X-TickerLight-Action": "research",
      "Content-Type": "application/json",
      "MCP-Protocol-Version": v,
      "Mcp-Method": "tools/call",
      "Mcp-Name": name,
    },
    body: JSON.stringify({
      jsonrpc: "2.0",
      id: 1,
      method: "tools/call",
      params: {
        name,
        arguments: args,
        _meta: { "io.modelcontextprotocol/protocolVersion": v },
      },
    }),
  });
  if (response.status === 401) {
    $("#lablogin").hidden = false;
    runButton.hidden = true;
    throw Error("请重新登录。");
  }
  if (response.status === 429) throw Error("请求较多，请稍后再试。");
  if (!response.ok) throw Error("请求未完成，请稍后再试。");
  const packet = (await response.json()).result;
  if (!packet || packet.isError) throw Error("请检查输入格式和代码数量。");
  const r = packet.structuredContent;
  if (!r.data)
    throw Error(
      {
        "Choose distinct listings from one market": "请选择同市场的不同标的。",
        "No verified company article mapping for this listing":
          "尚未匹配该公司英文词条，请换一个代码。",
        "Mainland exchange equities only": "此数据仅覆盖沪深 A 股。",
        "Use one explicit exchange code per listing":
          "请填写明确的交易所代码。",
        "Need 61 matching prior dates on one price basis. Check availability, IPOs and suspensions.":
          "取不到 61 个口径一致的共同日期，暂不排名。",
        "Snapshot unavailable or expired": "快照已过期，请重新运行。",
      }[r.summary] || "暂无可用数据，请核对代码或稍后再试。",
    );
  return r;
}
function seriesChart(series, unit) {
  const box = element("div", "");
  box.className = "observation-chart";
  const vals = series.map((x) => x[1]).filter(Number.isFinite);
  const hi = Math.max(0, ...vals),
    lo = Math.min(0, ...vals),
    range = hi - lo || 1;
  const label = element("div", "");
  function caption(d, x) {
    label.textContent =
      d + "　" + (x === null ? "当日缺失" : number(x) + " " + unit);
  }
  for (const [d, x] of series) {
    const b = element("button", "", box);
    b.setAttribute("aria-label", d + " " + number(x) + " " + unit);
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg"),
      r = document.createElementNS(svg.namespaceURI, "rect");
    svg.setAttribute("viewBox", "0 0 10 100");
    svg.setAttribute("preserveAspectRatio", "none");
    r.setAttribute(
      "y",
      String(x == null ? 98 : (100 * (hi - Math.max(0, x))) / range),
    );
    r.setAttribute("width", "10");
    r.setAttribute(
      "height",
      String(x === null ? 2 : Math.max(0.6, (Math.abs(x) / range) * 100)),
    );
    r.setAttribute(
      "fill",
      x === null ? "#67737a" : x < 0 ? "#fba38d" : "#61edcf",
    );
    svg.append(r);
    b.append(svg);
    b.onfocus = b.onmouseenter = b.onclick = () => caption(d, x);
  }
  caption(...series.at(-1));
  element(
    "small",
    series[0][0] + " 至 " + series.at(-1)[0] + " · 点击任一柱查看数值",
  );
}
function renderStudy(r) {
  const d = r.data;
  if (d.metric || d.observations) {
    if (d.benchmark)
      element(
        "h3",
        "相对 " +
          d.benchmark +
          "　β " +
          number(d.beta_60d) +
          "　相关系数 " +
          number(d.correlation_60d) +
          "　20 日超额 " +
          number(d.excess_20d_pp, " 个百分点"),
      );
    const scroll = element("div", "");
    scroll.className = "tableview";
    const t = element("table", "", scroll),
      tr = element("tr", "", t);
    const options = Array.from(metric.options);
    if (d.metric)
      options.sort(
        (a, b) => Number(b.value === d.metric) - Number(a.value === d.metric),
      );
    for (const label of ["标的", ...options.map((o) => o.text)])
      element("th", label, tr);
    for (const row of d.rows) {
      const line = element("tr", "", t);
      element(
        "td",
        (d.metric ? (row.rank ?? "—") + "　" : "") + row.code,
        line,
      );
      for (const o of options) {
        const cell = element(
          "td",
          number(row[o.value], o.value.endsWith("_pct") ? "%" : "×"),
          line,
        );
        if (o.value === d.metric) {
          cell.className = "active";
          const peak = Math.max(
            ...d.rows.map((x) => Math.abs(x[o.value] ?? 0)),
          );
          if (peak && row[o.value] !== null) {
            const bar = element("meter", "", cell);
            bar.min = 0;
            bar.max = peak;
            bar.value = Math.abs(row[o.value]);
            bar.className = row[o.value] < 0 ? "negative" : "positive";
            bar.setAttribute("aria-hidden", "true");
          }
        }
      }
    }
    element(
      "small",
      d.start +
        " 至 " +
        d.through +
        " · " +
        d.observations +
        " 个收盘日 · " +
        ({
          qfq: "前复权",
          unadjusted: "未复权",
          "provider OHLC (no adjusted-close substitution)":
            "供应商收盘价，未替换为调整收盘价",
        }[d.adjustment] || d.adjustment),
    );
  } else if (d.series) {
    element(
      "h3",
      d.entity +
        "　近七日 " +
        number(d.last_7d) +
        "　前七日 " +
        number(d.prior_7d) +
        "　环比 " +
        number(d.change_pct, "%"),
    );
    const values = new Map(d.series);
    seriesChart(
      [...values.keys(), ...d.missing_dates]
        .sort()
        .map((date) => [date, values.get(date) ?? null]),
      d.unit === "views" ? "次浏览" : "次下载",
    );
  } else {
    element(
      "h3",
      d.code +
        "　五期融资净买入 " +
        number(d.net_5d === null ? null : d.net_5d / 10000, " 万元") +
        "　融资余额变化 " +
        number(d.balance_change_5d_pct, "%"),
    );
    seriesChart(
      d.rows.map((row) => [row[0], row[4] === null ? null : row[4] / 10000]),
      "万元 · 融资净买入",
    );
  }
  if (r.warnings.length) {
    const messages = {
      "Long calendar gap. Returns use observed dates, not interpolated sessions.":
        "部分观测间隔超过 5 个自然日，按实际记录计算，没有补点。",
      "Large return. Check corporate actions, splits and price adjustment.":
        "出现超过 40% 的单期变动，请核对拆股、分红和复权。",
      "Incomplete daily series. Missing observations are not zero.":
        "存在缺失日期，未以零填充。",
      "Incomplete comparison or zero prior total.":
        "周窗口不完整或前期合计为零，无法计算环比。",
      "Insufficient return variation.": "收益变化不足，无法估计相关性。",
      "Incomplete financing window.": "融资披露不足，部分指标不可用。",
      "Last observation is over seven days old.": "最近一条记录已超过 7 天。",
    };
    element(
      "p",
      "数据提示　" + r.warnings.map((w) => messages[w] || w).join(" · "),
    );
  }
  const refs = element("div", d.source + " · 截至 " + d.through + "　");
  refs.className = "refs";
  d.source_urls.forEach((url, i) => {
    if (!url.startsWith("https://")) return;
    const link = element("a", "原始记录 " + (i + 1), refs);
    link.href = url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
  });
  if (r.snapshot_id) {
    const b = element("button", "复算本次结果", refs);
    const seq = revision;
    b.onclick = async () => {
      b.disabled = true;
      b.textContent = "复算中…";
      try {
        const check = await query("verify_research", {
          snapshot_id: r.snapshot_id,
        });
        if (seq === revision)
          b.textContent = check.data.matched ? "✓ 复算一致" : "复算结果不一致";
      } catch {
        b.textContent = "无法复算，请重新运行";
      }
    };
  }
}
runButton.onclick = async () => {
  resetLab();
  const seq = revision,
    name = studyName;
  const codes = subjects.value
    .trim()
    .split(/[,，\s]+/)
    .filter(Boolean);
  if (
    !codes.length ||
    codes.length >
      (name === "factor_screen" ? 6 : name === "factor_profile" ? 2 : 1) ||
    (name === "factor_screen" && codes.length < 2)
  ) {
    labStatus.textContent = "请按上方说明填写代码。";
    return;
  }
  const args =
    name === "factor_screen"
      ? { codes, metric: metric.value }
      : name === "factor_profile"
        ? { code: codes[0], benchmark: codes[1] }
        : name === "developer_activity"
          ? { package: codes[0] }
          : { code: codes[0] };
  runButton.disabled = true;
  labStatus.textContent = "正在核对数据…";
  try {
    const r = await query(name, args);
    if (seq === revision) {
      labStatus.textContent = "";
      renderStudy(r);
    }
  } catch (e) {
    if (seq === revision)
      labStatus.textContent =
        e instanceof TypeError ? "请求中断，请稍后再试。" : e.message;
  } finally {
    if (seq === revision) runButton.disabled = false;
  }
};
