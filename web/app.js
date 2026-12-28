"use strict";
const $ = (s) => document.getElementById(s),
  iconPaths = {
    plus: "M12 5v14M5 12h14",
    close: "M6 6l12 12M18 6L6 18",
    spark: "M10 3Q10 12 2 12Q10 12 10 21Q10 12 18 12Q10 12 10 3ZM19 2v6m-3-3h6",
    clear: "M4 6h16M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7",
    gear: "M9 3h6l1 3 3-1 3 5-2 2 2 2-3 5-3-1-1 3H9l-1-3-3 1-3-5 2-2-2-2 3-5 3 1zM15.5 12a3.5 3.5 0 1 1-7 0 3.5 3.5 0 0 1 7 0",
    moon: "M21 14A9 9 0 0 1 10 3a9 9 0 1 0 11 11Z",
    send: "M12 20V4M5 11l7-7 7 7",
    down: "M4 6l6 6 4-3 6 8m-7 0h7v-7",
    up: "M4 18l6-6 4 3 6-8m-7 0h7v7",
    bell: "M4 17h16l-2-4v-3a6 6 0 1 0-12 0v3zM10 20q2 3 4 0",
    chev: "M6 9l6 6 6-6",
    pause: "M8 5v14m8-14v14",
    play: "M6 4l13 8-13 8z",
    edit: "M15 5l4 4M4 20l5-1L21 7l-4-4L5 15Z",
    usb: "M9 3v6m6-6v6M6 9h12v3a6 6 0 1 1-12 0ZM12 18v4",
    clock: "M12 7v5l4 2m5-2a9 9 0 1 1-18 0 9 9 0 0 1 18 0",
  };
const ico = (k, n = 17) =>
  '<svg aria-hidden="true" width="' +
  n +
  '" height="' +
  n +
  '" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round" stroke-linecap="round" fill="none"><path d="' +
  iconPaths[k] +
  '"/></svg>';
document
  .querySelectorAll("[data-icon]")
  .forEach((el) => (el.innerHTML = ico(el.dataset.icon)));
const esc = (v) =>
  String(v ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const fmt = (v, d = 2) =>
  Number.isFinite(v)
    ? v.toLocaleString("en-US", {
        minimumFractionDigits: d,
        maximumFractionDigits: d,
      })
    : "—";
const pct = (v) =>
    Number.isFinite(v) ? (v > 0 ? "+" : "") + fmt(v) + "%" : "—",
  dir = (v) => (v > 0 ? "up" : v < 0 ? "down" : "muted");
const sources = {
  demo: "演示回放",
  opend: "富途 OpenD",
  mixed: "美港富途 + 沪深腾讯",
  tencent: "腾讯财经",
};
const labels = {
  halted: "停牌",
  unknown: "状态未知",
  demo: "演示回放",
  fresh: "近期快照",
  closed: "休市",
  stale: "过期",
  offline: "无报价",
  delayed: "延迟",
};
const market = (c) =>
  ({ us: "美股", hk: "港股", sh: "A 股", sz: "A 股" })[c.slice(0, 2)];
const code = (c) => c.slice(0, 2).toUpperCase() + "." + c.slice(2);
const clock = (t, z = "Asia/Shanghai", date = false, secs = false) =>
  new Intl.DateTimeFormat("zh-CN", {
    timeZone: z,
    hour12: false,
    hour: "2-digit",
    minute: "2-digit",
    ...(date ? { month: "2-digit", day: "2-digit" } : {}),
    ...(secs ? { second: "2-digit" } : {}),
  }).format(t * 1000);
let state,
  tab = "动态",
  filter = "全部",
  range = "分时",
  rows = [],
  hover = -1,
  model = false,
  busy = false,
  lastDetail,
  lastAlert,
  timer,
  renderId = 0;
function html(id, v) {
  const el = $(id);
  if (el._v !== v) {
    el.innerHTML = v;
    el._v = v;
  }
}
function toast(msg, extra = "", ttl = 4000) {
  clearTimeout(timer);
  $("toast").hidden = false;
  $("toast").innerHTML = esc(msg) + extra;
  timer = setTimeout(() => ($("toast").hidden = true), ttl);
}
async function api(op = "state", data = {}) {
  const resp = await fetch(
    "/api/" + op,
    op === "state"
      ? {}
      : {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-TickerLight": "1" },
          body: JSON.stringify(data),
        },
  );
  const result = await resp.json();
  if (!resp.ok) throw Error(result.error || "请求失败");
  return result;
}
async function run(op, data = {}, close = false) {
  const id = ++renderId;
  try {
    const s = await api(op, data);
    if (id === renderId) render(s);
    if (close) $("dialog").close();
    return true;
  } catch (e) {
    if ($("dialog").open) $("err").textContent = e.message;
    else toast(e.message);
    return false;
  }
}
async function refresh() {
  const id = renderId;
  try {
    const s = await api();
    if (id === renderId) render(s);
    $("warning").hidden = true;
  } catch (e) {
    $("warning").textContent = "本地服务未连接 · 报价已停止更新";
    $("warning").hidden = false;
    document.body.style.setProperty("--led", "#555");
    $("lightLabel").textContent = "已离线";
  }
  setTimeout(refresh, 1400);
}
function seg(id, choices, selected, fn) {
  html(
    id,
    choices
      .map(
        (x) =>
          '<button class="' +
          (x === selected ? "on" : "") +
          '">' +
          esc(x) +
          "</button>",
      )
      .join(""),
  );
  $(id).onclick = (e) => {
    if (e.target.tagName === "BUTTON") fn(e.target.textContent);
  };
}
function spark(q) {
  const a = q.history.slice(-46).map((x) => x[1]);
  if (a.length < 2) return "";
  const lo = Math.min(...a),
    hi = Math.max(...a);
  return (
    '<svg class="' +
    dir(q.change) +
    '" viewBox="0 0 72 26" preserveAspectRatio="none"><polyline points="' +
    a
      .map((v, i) =>
        [(i * 72) / (a.length - 1), 24 - (22 * (v - lo)) / (hi - lo || 1)].join(
          ",",
        ),
      )
      .join(" ") +
    '" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round"/></svg>'
  );
}
function watch() {
  seg("filters", ["全部", "美股", "港股", "A 股"], filter, (x) => {
    filter = x;
    watch();
  });
  const view = state.rows.filter(
    (q) => filter === "全部" || market(q.code) === filter,
  );
  $("total").textContent = state.rows.length;
  html(
    "watch",
    view
      .map(
        (q) =>
          '<button data-code="' +
          q.code +
          '" class="' +
          (q.code === state.selected ? "on" : "") +
          '"><span><b>' +
          esc(q.name) +
          "</b><small>" +
          code(q.code) +
          (state.source === "mixed"
            ? q.provider === "富途 OpenD"
              ? " · 富途"
              : " · 腾讯"
            : "") +
          "</small></span>" +
          spark(q) +
          '<span class="nums ' +
          dir(q.change) +
          '"><b>' +
          fmt(q.last) +
          "</b>" +
          (!["demo", "fresh"].includes(q.state) ? labels[q.state] + " " : "") +
          pct(q.change) +
          "</span></button>",
      )
      .join("") || "<small>该市场还没有自选</small>",
  );
}
$("watch").onclick = (e) => {
  let b = e.target.closest("button");
  if (b) {
    hover = -1;
    run("select", { code: b.dataset.code });
  }
};
const current = () => state.rows.find((q) => q.code === state.selected);
let lastVoiceText = "",
  lastVoiceAnswer = "",
  pickedModel = false;
function voicePanel(s) {
  const v = s.talk,
    el = $("talk");
  el.hidden = !v || (!s.device.adv && !v.ready);
  if (el.hidden) return;
  if (v.ready && !pickedModel) model = true;
  const status = {
    idle: s.device.adv ? "按住 G0 说话 · 松开发送" : "设备未连接",
    quiet: "免打扰已开启",
    listen: "设备收音中 · 松开发送",
    think: "本地 AI 正在思考",
    hear: "正在识别语音",
    speak: "设备正在播报",
    wait: "正在加载本地模型",
    off: "语音未启用",
    error: "请重试",
  };
  const active = ["listen", "think", "hear", "speak"].includes(v.stage);
  html(
    "talk",
    "<span>" +
      esc(v.message || status[v.stage]) +
      "</span>" +
      (active ? '<button type="button" id="stopTalk">取消</button>' : ""),
  );
  if ($("stopTalk")) $("stopTalk").onclick = () => run("cancel");
  if (v.latest) {
    const m = v.latest;
    if (m.id !== lastVoiceText) {
      message(m.text, true);
      lastVoiceText = m.id;
    }
    if (m.answer && lastVoiceAnswer !== m.id) {
      message(m.answer, false, m.refs, m.ts, m.visual);
      lastVoiceAnswer = m.id;
    }
  }
}
function render(s) {
  state = s;
  const q = current(),
    demo = s.source === "demo";
  document.body.classList.toggle("reverse", s.invert);
  html("source", sources[s.source] + ico("chev", 14));
  $("source").classList.toggle("live", !demo);
  $("pause").hidden = !demo;
  html("pause", ico(s.paused ? "play" : "pause"));
  $("pause").title = s.paused ? "继续演示" : "暂停演示";
  html(
    "quiet",
    ico("moon") + "<span>" + (s.quiet ? "免打扰中" : "免打扰") + "</span>",
  );
  $("quiet").classList.toggle("on", s.quiet);
  watch();
  seg("range", ["分时", "近 30 点"], range, (x) => {
    range = x;
    hover = -1;
    render(state);
  });
  html(
    "stock",
    "<b>" + esc(q.name) + "</b><small>" + code(q.code) + "</small>",
  );
  let d = q.last - q.prev;
  html(
    "price",
    "<strong>" +
      fmt(q.last) +
      "</strong><small>" +
      { us: "USD", hk: "HKD", sh: "CNY", sz: "CNY" }[q.code.slice(0, 2)] +
      '</small><b class="' +
      dir(d) +
      '">' +
      (d > 0 ? "+" : "") +
      fmt(d) +
      "　" +
      pct(q.change) +
      "</b>",
  );
  let tz = q.code.startsWith("us")
    ? "纽约"
    : q.code.startsWith("hk")
      ? "香港"
      : "上海";
  $("asof").textContent = q.ts
    ? (demo
        ? s.paused
          ? "演示已暂停"
          : "演示数据"
        : q.provider + " · " + labels[q.state]) +
      "　" +
      clock(q.ts, q.zone, true, true) +
      " " +
      tz +
      (!demo && ["stale", "delayed"].includes(q.state)
        ? " · 约 " + Math.max(0, Math.round((s.now - q.ts) / 60)) + " 分钟前"
        : "") +
      (q.state === "stale" ? " · 暂停价格提醒" : "")
    : q.provider + " · " + (q.error || s.message || "正在加载报价…");
  rows = range === "分时" ? q.history : q.history.slice(-30);
  chart();
  html(
    "metrics",
    [
      ["昨收", fmt(q.prev)],
      ["5 分钟涨跌", pct(q.move)],
      ["短时波动", q.volatility == null ? "—" : fmt(q.volatility) + "%"],
      ["相对量能", q.activity == null ? "—" : fmt(q.activity) + "×"],
    ]
      .map(
        ([k, v], i) =>
          "<div><small>" +
          k +
          '</small><b class="' +
          (i === 1 ? dir(q.move) : "") +
          '">' +
          v +
          "</b></div>",
      )
      .join(""),
  );
  let light = s.light;
  document.body.style.setProperty(
    "--led",
    light.mode ? "rgb(" + light.rgb.join(",") + ")" : "#333b47",
  );
  document.body.style.setProperty("--beat", light.period + "ms");
  $("glow").style.display = light.mode ? "" : "none";
  $("bulb").style.opacity = 0.48 + s.brightness * 0.0052;
  $("lightLabel").textContent = light.text;
  html("connect", ico("usb", 14) + esc(s.device.status));
  $("connect").classList.toggle("mint", s.device.connected);
  feed();
  voicePanel(s);
  brief();
  if (s.quiet && $("dismiss")) $("toast").hidden = true;
  if (s.alert && s.alert.id !== lastAlert && !s.quiet) {
    lastAlert = s.alert.id;
    toast(
      s.alert.source + " · " + s.alert.title + "　" + s.alert.body,
      ' <button id="dismiss">知道了</button>',
      11500,
    );
    $("dismiss").onclick = () => {
      run("ack", { id: s.alert.id });
      $("toast").hidden = true;
    };
  }
  if (!s.alert && $("dismiss")) $("toast").hidden = true;
  if (s.detail && s.detail.id !== lastDetail && s.now - s.detail.ts < 40) {
    lastDetail = s.detail.id;
    message(s.detail.text, false);
    if (innerWidth < 1021) $("chatBody").scrollIntoView({ behavior: "smooth" });
  }
}
function chart() {
  if (!state) return;
  let c = $("chart"),
    w = c.clientWidth,
    h = c.clientHeight,
    dpr = window.devicePixelRatio || 1;
  c.width = w * dpr;
  c.height = h * dpr;
  let ctx = c.getContext("2d");
  ctx.scale(dpr, dpr);
  ctx.font = "11px system-ui";
  ctx.fillStyle = "#8293a9";
  const q = current(),
    a = rows.map((r) => r[1]);
  $("tip").hidden = true;
  if (a.length < 2) {
    ctx.fillText(
      q.ts ? "分时点不足 · 等待后续快照" : "暂无分时数据",
      12,
      h / 2,
    );
    return;
  }
  const lo = Math.min(...a),
    hi = Math.max(...a),
    diff = hi - lo || 1,
    base = lo - 0.08 * diff,
    top = hi + 0.08 * diff;
  const right = w - 62,
    bottom = h * 0.71,
    x = (i) => 6 + (right - 10) * (i / (a.length - 1)),
    y = (v) => 10 + ((top - v) / (top - base)) * (bottom - 10);
  const color = getComputedStyle(document.body)
    .getPropertyValue(q.change < 0 ? "--down" : "--up")
    .trim();
  for (let i = 0; i <= 4; i++) {
    let v = top - (i * (top - base)) / 4;
    ctx.strokeStyle = "#212934";
    ctx.beginPath();
    ctx.moveTo(5, y(v));
    ctx.lineTo(right, y(v));
    ctx.stroke();
    ctx.fillText(fmt(v), right + 8, y(v) + 4);
  }
  const volume = rows.map((r, i) =>
      i ? Math.max(0, r[2] - rows[i - 1][2]) : 0,
    ),
    maxV = Math.max(...volume, 1);
  volume.forEach((v, i) => {
    ctx.fillStyle =
      getComputedStyle(document.body)
        .getPropertyValue(a[i] >= a[i - 1] ? "--up" : "--down")
        .trim() + "59";
    let bh = (v / maxV) * h * 0.15;
    ctx.fillRect(
      x(i) - 1,
      h - 24 - bh,
      Math.max(1, Math.min(6, (right / a.length) * 0.68)),
      bh,
    );
  });
  let path = new Path2D();
  a.forEach((v, i) => path.lineTo(x(i), y(v)));
  ctx.strokeStyle = color;
  ctx.lineWidth = 2;
  ctx.lineJoin = "round";
  ctx.stroke(path);
  path.lineTo(x(a.length - 1), bottom);
  path.lineTo(6, bottom);
  path.closePath();
  let grad = ctx.createLinearGradient(0, 0, 0, bottom);
  grad.addColorStop(0, color + "42");
  grad.addColorStop(1, color + "02");
  ctx.fillStyle = grad;
  ctx.fill(path);
  const last = a.length - 1,
    active = hover >= 0 ? Math.min(last, Math.round(last * hover)) : last;
  if (hover >= 0) {
    ctx.lineWidth = 1;
    ctx.setLineDash([4, 4]);
    ctx.strokeStyle = "#8394a6";
    ctx.beginPath();
    ctx.moveTo(x(active), 4);
    ctx.lineTo(x(active), h - 20);
    ctx.stroke();
    const tip = $("tip");
    tip.textContent = clock(rows[active][0], q.zone) + " · " + fmt(a[active]);
    tip.hidden = false;
    tip.style.left = Math.max(0, Math.min(w - 130, x(active) + 8)) + "px";
  }
  for (const size of [8, 3.5]) {
    ctx.fillStyle = color + (size > 4 ? "40" : "");
    ctx.beginPath();
    ctx.arc(x(active), y(a[active]), size, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.fillStyle = "#8190a4";
  const ticks = Math.min(last, w < 430 ? 3 : 5);
  for (let i = 0; i <= ticks; i++) {
    let j = Math.round((i * last) / ticks);
    ctx.fillText(clock(rows[j][0], q.zone), Math.max(0, x(j) - 16), h - 5);
  }
}
$("chart").onpointermove = (e) => {
  hover = Math.max(
    0,
    Math.min(1, (e.offsetX - 6) / ($("chart").clientWidth - 72)),
  );
  chart();
};
$("chart").onpointerleave = () => {
  hover = -1;
  chart();
};
window.onresize = chart;
function line(icon, title, body, time, cls = "", link = "") {
  return (
    '<div class="line"><span class="tag ' +
    cls +
    '">' +
    ico(icon) +
    '</span><div class="grow"><b>' +
    esc(title) +
    "</b><small>" +
    esc(body) +
    (link && link.startsWith("https://")
      ? ' · <a target="_blank" rel="noopener noreferrer" href="' +
        esc(link) +
        '">原文 ↗</a>'
      : "") +
    "</small></div><time>" +
    esc(time) +
    "</time></div>"
  );
}
function feed() {
  seg("tabs", ["动态", "我的提醒", "历史"], tab, (x) => {
    tab = x;
    feed();
  });
  if (tab === "我的提醒") {
    html(
      "items",
      state.rules
        .map((r) => {
          let status = r.missed
            ? "已错过"
            : r.fired
              ? "已提醒"
              : r.enabled
                ? "开启"
                : "已停用";
          if (r.enabled && r.kind === "news")
            status += r.feed
              ? (r.feed.ok ? " · 已检查 " : " · 检查失败 ") + clock(r.feed.ts)
              : " · 待检查";
          if (r.kind === "event") status += " · 提前 " + r.lead + " 分钟";
          if (r.kind === "price")
            status +=
              " · " + labels[state.rows.find((q) => q.code === r.code)?.state];
          return (
            '<div class="ruleRow" data-id="' +
            r.id +
            '"><div class="grow"><b>' +
            esc((r.code ? code(r.code) + "　" : "") + r.name) +
            "</b><small>" +
            esc(status) +
            "</small></div>" +
            (r.fired
              ? ""
              : '<input type="checkbox" aria-label="启用提醒" data-action="toggle" ' +
                (r.enabled ? "checked" : "") +
                ">") +
            '<button class="icon" aria-label="编辑" data-action="edit">' +
            ico("edit") +
            '</button><button class="icon" aria-label="删除" data-action="delete">' +
            ico("clear") +
            "</button></div>"
          );
        })
        .join("") ||
        line(
          "bell",
          "还没有设置提醒",
          "添加价格条件、重要日程或订阅关键词。",
          "",
        ),
    );
    return;
  }
  let log = state.log.map((i) =>
    line(
      i.kind === "event" ? "clock" : "bell",
      i.title,
      i.source +
        " · " +
        i.body +
        (i.published
          ? " · 发布于 " + clock(i.published, "Asia/Shanghai", true)
          : ""),
      clock(i.ts, "Asia/Shanghai", true),
      "",
      i.link,
    ),
  );
  if (tab === "历史") {
    html(
      "items",
      log.join("") ||
        line(
          "clock",
          "暂无提醒记录",
          "触发的提醒会保存在本机，最多保留 100 条。",
          "",
        ),
    );
    return;
  }
  let updates = state.rows
    .filter((q) => q.ts)
    .sort((a, b) => Math.abs(b.move || 0) - Math.abs(a.move || 0))
    .map((q) =>
      line(
        q.change >= 0 ? "up" : "down",
        q.name + "　" + pct(q.change),
        q.provider +
          " · " +
          labels[q.state] +
          " · " +
          code(q.code) +
          "　" +
          (q.move == null ? "较昨收" : "近 5 分钟 " + pct(q.move)),
        clock(q.ts, q.zone),
        dir(q.change),
      ),
    );
  let upcoming = state.rules
    .filter((r) => r.kind === "event" && r.enabled && !r.fired)
    .sort((a, b) => a.at - b.at)
    .slice(0, 1)
    .map((r) =>
      line(
        "clock",
        r.title,
        "即将到来 · 北京时间",
        clock(r.at, "Asia/Shanghai", true),
      ),
    );
  html(
    "items",
    [...log.slice(0, 1), ...upcoming, ...updates].join("") ||
      line("clock", "等待报价", current().error || state.message, ""),
  );
}
function brief() {
  const valid = state.rows.filter((q) =>
      ["fresh", "delayed", "demo"].includes(q.state),
    ),
    up = valid.filter((q) => q.change > 0).length,
    down = valid.filter((q) => q.change < 0).length;
  const sorted = valid.slice().sort((a, b) => b.change - a.change);
  let info = valid.length
    ? '<div class="pair"><span class="up">' +
      up +
      " 上涨</span><small>" +
      (valid.length - up - down) +
      ' 平盘</small><span class="down">' +
      down +
      ' 下跌</span></div><div class="bar"><i class="up" style="flex:' +
      up +
      '"></i><i class="muted" style="flex:' +
      (valid.length - up - down) +
      '"></i><i class="down" style="flex:' +
      down +
      '"></i></div>'
    : "";
  const leaders = sorted.length > 1 ? [sorted[0], sorted.at(-1)] : sorted;
  info += leaders
    .map(
      (q) =>
        '<div class="pair"><span>' +
        esc(q.name) +
        '</span><b class="' +
        dir(q.change) +
        '">' +
        pct(q.change) +
        "</b></div>",
    )
    .join("");
  const demo = state.source === "demo";
  html(
    "brief",
    "<strong>自选概览</strong><p>" +
      (demo
        ? "正在演示 " + valid.length + " 只自选的模拟走势。"
        : "有 " +
          valid.length +
          " 只自选可用于提醒，已排除休市、离线和过期报价。") +
      '</p><div class="summary">' +
      info +
      "<small>" +
      (demo
        ? "演示回放 · 非真实行情"
        : sources[state.source] + " · 可能有延迟") +
      "<br>" +
      esc(state.light.text) +
      " · " +
      (state.device.connected ? "实体灯" : "灯光预览") +
      "</small></div>",
  );
  html(
    "model",
    ico("spark", 14) +
      (model ? (state.talk?.ready ? "本地 Qwen" : "Ollama") : "规则问答") +
      (state.model ? ico("chev", 12) : ""),
  );
  $("model").disabled = !state.model;
}
function message(text, mine, refs = [], when = Date.now() / 1000, visual) {
  const msg = document.createElement("div");
  msg.className = mine ? "mine" : "answer";
  if (!mine) msg.innerHTML = "<small>TickerLight · " + clock(when) + "</small>";
  msg.append(document.createTextNode(text));
  if (visual) {
    const figure = document.createElement("figure"),
      pic = document.createElement("img");
    pic.src = "/api/visual/" + visual.id;
    pic.alt = visual.title + " · " + visual.source;
    pic.width = 240;
    pic.height = 135;
    pic.onerror = () => {
      figure.textContent = "图表快照已过期，请重新提问。";
    };
    figure.append(pic);
    const row = document.createElement("figcaption");
    if (visual.draft) {
      const ok = document.createElement("button");
      ok.textContent = "确认" + visual.draft;
      ok.onclick = async () => {
        ok.disabled = true;
        if (await run("confirm", { id: visual.id })) ok.textContent = "已创建";
        else ok.disabled = false;
      };
      row.append(ok);
    }
    for (const q of [...visual.next, "返回原页"]) {
      const b = document.createElement("button");
      b.textContent = q;
      b.onclick = () =>
        ask(q === "返回原页" ? q : visual.code.slice(2) + " " + q);
      row.append(b);
    }
    figure.append(row);
    msg.append(figure);
  }
  for (const r of refs || []) {
    if (!r.link?.startsWith("https://")) continue;
    const a = document.createElement("a");
    a.href = r.link;
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    a.textContent =
      "↗ " +
      r.site +
      " · " +
      clock(r.ts, "Asia/Shanghai", true) +
      " 北京时间 · " +
      r.title;
    msg.append(a);
  }
  $("messages").append(msg);
  $("chatBody").scrollTop = $("chatBody").scrollHeight;
}
async function ask(text) {
  if (busy || !text.trim()) return;
  busy = true;
  $("question").value = "";
  message(text, true);
  $("ask").querySelector("[type=submit]").disabled = true;
  try {
    const reply = await api("ask", { text, model });
    message(reply.answer, false, reply.refs, undefined, reply.visual);
  } catch (e) {
    message(e.message, false);
  } finally {
    busy = false;
    $("ask").querySelector("[type=submit]").disabled = false;
    if (innerWidth < 1021) $("chatBody").scrollIntoView({ behavior: "smooth" });
  }
}
$("clear").onclick = () => {
  $("messages").replaceChildren();
  lastVoiceText = "";
  run("clear");
};
$("ask").onsubmit = (e) => {
  e.preventDefault();
  ask($("question").value);
};
$("question").onkeydown = (e) => {
  if (e.key === "Enter" && !e.isComposing && !e.shiftKey) {
    e.preventDefault();
    ask(e.target.value);
  }
};
$("model").onclick = () => {
  pickedModel = true;
  model = !model;
  brief();
  toast(
    model
      ? state.talk?.ready
        ? "本地 Qwen · 上下文保留 10 分钟，新闻可查原文"
        : "仅将提问发送给本机 Ollama"
      : "使用本地规则查询",
  );
};
for (let q of [
  "哪只涨幅最大？",
  "看看日内回撤",
  "为什么亮灯？",
  "最近的提醒",
  "接下来有什么事件？",
]) {
  let b = document.createElement("button");
  b.textContent = q;
  b.onclick = () => ask(q);
  $("queries").append(b);
}

function dialog(title, body) {
  $("modalTitle").textContent = title;
  $("panel").innerHTML = body;
  $("err").textContent = "";
  if (!$("dialog").open) $("dialog").showModal();
}
$("x").onclick = () => $("dialog").close();
$("dialog").onclick = (e) => {
  if (
    e.target === $("dialog") &&
    e.clientX < $("dialog").getBoundingClientRect().left
  )
    $("dialog").close();
};
const submit = (t) =>
  '<button type="submit" class="primary">' + t + "</button>";
const field = (label, el) => "<label>" + label + el + "</label>";
const input = (name, value = "", attr = "") =>
  '<input required name="' +
  name +
  '" value="' +
  esc(value) +
  '" ' +
  attr +
  ">";
const select = (name, pairs, val) =>
  '<select name="' +
  name +
  '">' +
  pairs
    .map(
      ([v, t]) =>
        '<option value="' +
        esc(v) +
        '" ' +
        (v === val ? "selected" : "") +
        ">" +
        esc(t) +
        "</option>",
    )
    .join("") +
  "</select>";
function options(items) {
  return items
    .map(
      ([k, t]) =>
        '<label class="ruleRow"><span>' +
        t +
        '</span><input name="' +
        k +
        '" type="checkbox" ' +
        (state[k] ? "checked" : "") +
        "></label>",
    )
    .join("");
}
$("source").onclick = () => {
  dialog(
    "行情来源",
    '<form id="srcForm">' +
      field(
        "报价模式",
        select(
          "source",
          [
            ["opend", "富途 OpenD · 本机只读"],
            ["mixed", "组合 · 美港 OpenD + 沪深腾讯"],
            ["demo", "演示回放 · 离线模拟"],
            ["tencent", "腾讯财经 · 只读快照"],
          ],
          state.source,
        ),
      ) +
      "<p>OpenD 需登录本机客户端。自选报价约每 20 秒查询，失败不换源。组合模式的沪深报价来自腾讯财经。演示每 6 秒推进 1 分钟。</p><p>即使报价选 OpenD，全球页会独立向腾讯财经请求六个固定指数，日周 K 和区间量价分析会发送当前标的代码（美股先查挂牌后缀）。这些数据不触发价格提醒。</p>" +
      options([["delayed", "允许延迟 2–20 分钟的报价触发提醒"]]) +
      "<p>默认仅使用两分钟内的常规时段快照。切换来源会重建价格基线。日程和订阅按实际时间运行。</p>" +
      submit("应用来源") +
      "</form>" +
      (state.source === "demo"
        ? '<div class="buttons"><button id="step">下一分钟</button><button id="reset">重播</button></div>'
        : ""),
  );
  $("srcForm").onsubmit = async (e) => {
    e.preventDefault();
    let f = e.currentTarget.elements;
    if (await run("settings", { delayed: f.delayed.checked })) {
      if (state.source !== f.source.value)
        await run("source", { value: f.source.value }, true);
      else $("dialog").close();
    }
  };
  for (let id of ["step", "reset"])
    if ($(id)) $(id).onclick = () => run(id, {}, true);
};
$("pause").onclick = () => run("pause");
$("quiet").onclick = () => run("settings", { quiet: !state.quiet });
$("settings").onclick = () => {
  dialog(
    "灯光与提醒",
    '<form id="pref">' +
      field(
        '亮度　<span id="bright">' + state.brightness + "</span>%",
        input("brightness", state.brightness, 'type="range" min="5" max="100"'),
      ) +
      field(
        "涨跌配色",
        select(
          "invert",
          [
            ["no", "红涨绿跌"],
            ["yes", "绿涨红跌"],
          ],
          state.invert ? "yes" : "no",
        ),
      ) +
      options([
        ["quiet", "免打扰 · 保留记录，关闭灯光和声音"],
        ...(state.mac
          ? [
              ...(!state.device.adv && !state.talk?.ready
                ? [["voice", "G0 短按时用 Mac 语音播报"]]
                : []),
              ["notify", "使用 Mac 桌面通知"],
            ]
          : []),
      ]) +
      "<p>方向看颜色，波动看节奏，量能和涨跌幅影响亮度。琥珀色快闪为提醒，蓝灰色表示没有可用报价。免打扰下不显示弹窗。</p>" +
      submit("保存偏好") +
      '</form><button id="test" class="border wide">测试一次提醒 · 12 秒</button>',
  );
  let f = $("pref").elements;
  f.brightness.oninput = () => ($("bright").textContent = f.brightness.value);
  $("pref").onsubmit = (e) => {
    e.preventDefault();
    run(
      "settings",
      {
        brightness: Number(f.brightness.value),
        invert: f.invert.value === "yes",
        quiet: f.quiet.checked,
        notify: !!f.notify?.checked,
        voice: f.voice?.checked ?? state.voice,
      },
      true,
    );
  };
  $("test").onclick = () => run("test", {}, true);
};
$("connect").onclick = () => {
  dialog(
    "连接行情灯",
    (state.device.adv ? "<p>Cardputer-Adv · " : "<p>Stamp-S3A · ") +
      esc(state.device.status) +
      "</p><p>可通过 USB 或配对后的 Wi-Fi 连接，断开服务 6 秒后熄灯。<a href='/wifi'>配置 Wi-Fi ↗</a></p>" +
      (state.device.adv
        ? "<p>短按 G0 看提示，按住等屏幕显示 LISTENING 再提问，松开后在设备上播放。A / D 切换自选，Q 免打扰，X 取消。最长 15 秒。</p>"
        : "<p>独立 Stamp-S3A 短按 G0 看提示，长按 0.9 秒松开切换免打扰。</p>") +
      (state.device.connected
        ? "<p>成功帧 " +
          state.device.frames +
          " · 错误 " +
          state.device.errors +
          " · 按键 " +
          (state.device.presses ?? 0) +
          "</p>"
        : "") +
      '<button id="linkBoard" class="primary wide">' +
      (state.want ? "断开连接" : "连接 USB 设备") +
      "</button>",
  );
  $("linkBoard").onclick = () => run("device", { connect: !state.want }, true);
};
$("why").onclick = $("bulb").onclick = () => run("why");
$("add").onclick = () => {
  const list = [
    "usNVDA",
    "usAAPL",
    "usQQQ",
    "hk00700",
    "sh600519",
    "sz300750",
    "usTSLA",
    "hk09988",
    "usMSFT",
    "hk01810",
  ].filter((c) => !state.watch.includes(c));
  dialog(
    "管理自选",
    '<form id="adder">' +
      field(
        "市场代码",
        input(
          "code",
          "",
          "placeholder='QQQ / US.NVDA / HK.00700 / SH.600519' maxlength='12'",
        ),
      ) +
      '<div class="buttons">' +
      list
        .map(
          (c) =>
            '<button type="button" data-add="' +
            c +
            '">' +
            code(c) +
            "</button>",
        )
        .join("") +
      "</div>" +
      submit("添加并查看") +
      "</form><p>最多 16 只。演示模式的价格均为模拟值，添加代码不会验证是否上市。</p>" +
      state.rows
        .map(
          (q) =>
            '<div class="ruleRow"><span>' +
            esc(q.name) +
            " · " +
            code(q.code) +
            '</span><button aria-label="移除 ' +
            code(q.code) +
            '" data-remove="' +
            q.code +
            '">' +
            ico("clear") +
            "</button></div>",
        )
        .join(""),
  );
  $("adder").onsubmit = (e) => {
    e.preventDefault();
    filter = "全部";
    run("add", { code: e.currentTarget.elements.code.value }, true);
  };
  $("panel")
    .querySelectorAll("[data-remove]")
    .forEach(
      (b) =>
        (b.onclick = async () => {
          if (await run("remove", { code: b.dataset.remove })) $("add").click();
        }),
    );
  $("panel")
    .querySelectorAll("[data-add]")
    .forEach(
      (b) =>
        (b.onclick = () => {
          filter = "全部";
          run("add", { code: b.dataset.add }, true);
        }),
    );
};
function ruleForm(r = {}, kind = r.kind || "price") {
  const q = current(),
    pick = (k, v) => (r.kind === kind ? r[k] : v);
  let body = "";
  if (kind === "price") {
    body =
      field(
        "自选标的",
        select(
          "code",
          state.rows.map((x) => [x.code, x.name + " · " + code(x.code)]),
          pick("code", q.code),
        ),
      ) +
      '<div class="pair">' +
      field(
        "监测值",
        select(
          "field",
          [
            ["last", "股价"],
            ["change", "涨跌幅 %"],
            ["move", "5 分钟涨跌幅 %"],
          ],
          pick("field", "last"),
        ),
      ) +
      field(
        "条件",
        select(
          "side",
          [
            ["up", "向上穿越"],
            ["down", "向下穿越"],
          ],
          pick("side", "up"),
        ),
      ) +
      "</div>" +
      field(
        "阈值",
        input(
          "value",
          pick("value", ""),
          'type="number" step="any" placeholder="输入触发值"',
        ),
      ) +
      field(
        "越线后确认",
        select(
          "dwell",
          ["0", "1", "3", "5", "10"].map((n) => [
            n,
            n === "0" ? "立即提醒" : "持续 " + n + " 分钟",
          ]),
          String(r.dwell || 0),
        ),
      ) +
      '<p id="basis"></p><p>按有效快照判断，观察期间回落或失去报价会中止本轮。同一规则冷却 90 秒。切换行情来源后规则仍生效，请检查阈值。</p>';
  } else if (kind === "event") {
    const at = new Date(
      (pick("at", Date.now() / 1000 + 3600) + 8 * 3600) * 1000,
    )
      .toISOString()
      .slice(0, 16);
    body =
      field(
        "事件名称",
        input(
          "title",
          pick("title", ""),
          'maxlength="64" placeholder="例如 英伟达财报 / 议息会议"',
        ),
      ) +
      field(
        "日期和时间 · 北京时间",
        input("when", at, 'type="datetime-local"'),
      ) +
      field(
        "提前提醒（分钟）",
        input("lead", pick("lead", 15), 'type="number" min="0" max="43200"'),
      ) +
      "<p>按实际时间触发一次。已进入提前提醒窗口时，保存后随即提示。</p>";
  } else {
    body =
      field(
        "RSS / Atom 公开订阅地址",
        input(
          "url",
          pick("url", ""),
          'type="url" placeholder="https://…/feed.xml" maxlength="1024"',
        ),
      ) +
      '<div class="buttons"><button type="button" id="fed">美联储公告</button><button type="button" id="bbc">BBC Business</button></div>' +
      field(
        "标题包含",
        input(
          "keyword",
          pick("keyword", ""),
          'maxlength="40" placeholder="例如 降息"',
        ),
      ) +
      "<p>仅允许 HTTPS 直连，不填入私密链接。每 5 分钟检查一次。首次仅建立基线，此后匹配一小时内的新标题。消息未经核实。</p>";
  }
  dialog(
    r.id ? "编辑提醒" : "新建提醒",
    '<div class="seg" id="kinds"></div><form id="editor">' +
      body +
      submit("保存提醒") +
      "</form><p>提醒需要本机服务运行，关闭网页不影响服务。</p>",
  );
  const kinds = { 价格异动: "price", 重要日程: "event", 新闻关键词: "news" };
  seg(
    "kinds",
    Object.keys(kinds),
    Object.keys(kinds).find((k) => kinds[k] === kind),
    (k) => ruleForm(r, kinds[k]),
  );
  const f = $("editor").elements;
  if (kind === "news") {
    $("fed").onclick = () => {
      f.url.value = "https://www.federalreserve.gov/feeds/press_all.xml";
      f.keyword.value = "Federal Reserve";
    };
    $("bbc").onclick = () => {
      f.url.value = "https://feeds.bbci.co.uk/news/business/rss.xml";
      f.keyword.value = "market";
    };
  }
  if (kind === "price") {
    let update = () => {
      let s = state.rows.find((a) => a.code === f.code.value);
      $("basis").textContent =
        labels[s.state] +
        " · 当前值 " +
        (f.field.value === "last" ? fmt(s.last) : pct(s[f.field.value]));
    };
    f.field.onchange = f.code.onchange = update;
    update();
  }
  $("editor").onsubmit = async (e) => {
    e.preventDefault();
    let data = Object.fromEntries(new FormData(e.currentTarget));
    data.kind = kind;
    if (r.id) data.id = r.id;
    if (kind === "event") data.at = Date.parse(data.when + ":00+08:00") / 1000;
    if (await run("rule", data, true)) {
      tab = "我的提醒";
      feed();
      $("items").scrollTop = 0;
    }
  };
}
$("new").onclick = () => ruleForm();
$("items").onclick = (e) => {
  const b = e.target.closest("[data-action]");
  if (!b) return;
  const id = b.closest("[data-id]").dataset.id,
    act = b.dataset.action;
  if (act === "edit") ruleForm(state.rules.find((x) => x.id === id));
  else if (act === "delete") {
    dialog(
      "删除这条提醒？",
      '<p>已有历史记录将保留。</p><button id="del" class="primary wide">确认删除</button>',
    );
    $("del").onclick = () => run("delete", { id }, true);
  } else run(act, { id });
};

refresh().then(() => {
  if (!state) return;
  const target = location.hash.slice(1);
  if (["new", "settings", "add"].includes(target)) $(target).click();
  if (target.startsWith("rule-")) {
    const rule = state.rules.find((r) => r.id === target.slice(5));
    if (rule) ruleForm(rule);
  }
  if (target) history.replaceState(null, "", "/");
});
