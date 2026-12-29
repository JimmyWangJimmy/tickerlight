"use strict";
// The desktop plot is independent of the device's current page.
let pane = "today",
  period = "live",
  series = null,
  chartRequest = 0,
  plot = null,
  cursor = null;
const transcript = [],
  sources = {
    mixed: "美港 OpenD · 沪深腾讯",
    opend: "富途 OpenD",
    tencent: "腾讯财经",
    demo: "演示回放",
  };
const amount = (v) => (v == null ? "—" : v.toFixed(2));
const signed = (v) => (v == null ? "—" : (v > 0 ? "+" : "") + amount(v));
const current = () => data.rows.find((r) => r.code === data.selected);
const unitFor = (c) => ({ us: "美元", hk: "港元" })[c.slice(0, 2)] || "元";
const symbol = (c) => c.slice(0, 2).toUpperCase() + " " + c.slice(2);
const direction = (n, s = data) =>
  !n ? "#b2b6ba" : n > 0 !== s.invert ? "#50d8b2" : "#ff786e";
function update(el, html) {
  const node = $(el);
  if (node._html === html) return;
  const active = node.contains(document.activeElement)
    ? document.activeElement
    : null;
  node.innerHTML = html;
  node._html = html;
  if (active)
    Array.from(node.querySelectorAll("button,a"))
      .find((x) =>
        active.dataset.a
          ? x.dataset.a === active.dataset.a
          : active.dataset.board
            ? x.dataset.board === active.dataset.board
            : active.href && x.href === active.href,
      )
      ?.focus({ preventScroll: true });
}
function setPane(next) {
  if (location.hash !== "#" + next) history.replaceState(null, "", "#" + next);
  pane = next;
  document.body.dataset.pane = next;
  $(".line").hidden = next !== "pro";
  for (const b of document.querySelectorAll("#tabs button"))
    b.setAttribute(
      "aria-current",
      b.dataset.a === "pane:" + next ? "page" : "false",
    );
  if (next !== "pro") focus = "";
  if (data) workspace(data);
  if (next === "today" && data) today.load();
  window.scrollTo(0, 0);
}
function revealChat() {
  if (pane !== "desk") setPane("desk");
  if ($("#assistant").getBoundingClientRect().bottom > innerHeight)
    $("#assistant").scrollIntoView({ block: "nearest" });
}
function logAnswer(question, reply) {
  transcript.unshift({
    question,
    answer: reply.answer,
    refs: reply.refs || [],
  });
  transcript.splice(25);
}
function deviceURL(s) {
  const h = s.hand,
    v = s.visual;
  if (h.overlay || (!v && h.enabled)) return "/api/lcd?v=" + h.checksum;
  return v
    ? "/api/visual/" + v.id
    : "/api/frame/" + s.options.page + "?v=" + s.pages[s.options.page].image;
}
function timeAt(ts, zone, full = false) {
  if (!ts) return "—";
  const options = {
    timeZone: zone,
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  };
  if (full) Object.assign(options, { month: "2-digit", day: "2-digit" });
  return new Date(ts * 1000).toLocaleString("zh-CN", options);
}
function workspace(s) {
  const r = current(),
    h = s.hand,
    url = deviceURL(s);
  $("#wall").textContent =
    timeAt(r.ts, r.zone, true) +
    " " +
    ({ us: "美东", hk: "香港" }[r.code.slice(0, 2)] || "北京") +
    "时间";
  $("#provider").textContent = sources[s.source] + " ⌄";
  $("#reports").textContent =
    "主动观察" + (s.radar?.items.length ? " · " + s.radar.items.length : "");
  $("#count").textContent = s.rows.length;
  const list = $("#stocks"),
    left = list.scrollLeft;
  update(
    "#stocks",
    s.rows
      .map((x) => {
        const c =
          !x.error && ["fresh", "closed", "demo"].includes(x.state)
            ? direction(x.change)
            : "#a0a4aa";
        return btn(
          "select:" + x.code,
          "<span>" +
            esc(x.name) +
            "<small>" +
            esc(x.code.slice(2)) +
            "</small></span>" +
            spark(x, c) +
            "<strong>" +
            amount(x.last) +
            '<small style="color:' +
            c +
            '">' +
            (x.error
              ? "不可用"
              : x.state === "closed"
                ? "休市"
                : x.change == null
                  ? states[x.state]
                  : signed(x.change) + "%") +
            "</small></strong>",
          "ticker " + (x.code === s.selected ? "picked" : ""),
        );
      })
      .join(""),
  );
  list.scrollLeft = left;
  if (s.selected !== list.dataset.code || s.source !== list.dataset.source) {
    list.dataset.source = s.source;
    period = "live";
    series = null;
    ++chartRequest;
    list.dataset.code = s.selected;
    const active = list.querySelector(".picked");
    if (active && list.clientWidth)
      list.scrollLeft +=
        active.getBoundingClientRect().left - list.getBoundingClientRect().left;
    $("input#q").placeholder = "问问" + r.name + "的表现，或输入代码查行情";
    cursor = null;
    if (active && list.clientHeight && list.scrollHeight > list.clientHeight) {
      const dy =
        active.getBoundingClientRect().top - list.getBoundingClientRect().top;
      if (dy < 0 || dy + active.clientHeight > list.clientHeight)
        list.scrollTop += dy;
    }
  }
  if ($("#mini").getAttribute("src") !== url) $("#mini").src = url;
  $("#volume").textContent = s.device.connected
    ? s.device.volume == null
      ? "设备已连接"
      : "音量 " + s.device.volume + " / 255"
    : "未连接 · 本机预览";
  $("#quiet").textContent = h.quiet ? "解除静音" : "免打扰";
  update("#instrument", esc(r.name) + " <small>" + symbol(r.code) + "</small>");
  const delta = r.last == null ? null : r.last - r.prev;
  update(
    "#value",
    "<b>" +
      amount(r.last) +
      "</b><small>" +
      unitFor(r.code) +
      "</small>" +
      (r.last == null
        ? ""
        : '<span style="color:' +
          direction(delta) +
          '">' +
          signed(delta) +
          "　" +
          signed(r.change) +
          "%</span>"),
  );
  $("#stamp").textContent = [
    r.provider,
    r.error ? "断联" : r.state === "demo" ? "" : states[r.state],
    r.ts
      ? timeAt(r.ts, r.zone, innerWidth <= 760) +
        " " +
        ({ us: "ET", hk: "HKT" }[r.code.slice(0, 2)] || "北京时间")
      : "",
  ]
    .filter(Boolean)
    .join(" · ");
  for (const b of document.querySelectorAll("#periods button"))
    b.setAttribute("aria-pressed", b.dataset.a === "period:" + period);
  update(
    "#model",
    s.model
      ? btn("local", esc(useModel ? s.model : "规则问答") + " ⇄")
      : "本地规则",
  );
  update(
    "#quick",
    [s.source === "demo" ? "当前价格" : "近五日量价", "日内回撤", "相关新闻"]
      .map((t, i) => btn("prompt:" + i, t))
      .join(""),
  );
  $("#quick").hidden = !!$("#brief").textContent;
  $("#enabled").textContent =
    s.alerts.filter((a) => a.enabled).length + " 条启用";
  update(
    "#notice",
    s.notice
      ? '<div class="notice">' +
          esc(s.notice.title + " · " + s.notice.body) +
          btn("ack:" + s.notice.id, "已处理", "box") +
          "</div>"
      : "",
  );
  update(
    "#rules",
    s.alerts
      .map((a) => {
        const x = s.rows.find((t) => t.code === a.code);
        return (
          '<div class="rule ' +
          (a.enabled ? "" : "paused") +
          '"><b>' +
          esc((x ? x.name + " " : "") + a.name) +
          "</b><small>" +
          esc(
            x
              ? x.state === "demo"
                ? "演示回放"
                : x.provider + " · " + states[x.state]
              : a.kind === "event"
                ? a.lead
                  ? "提前 " + a.lead + " 分钟"
                  : "准时提醒"
                : "RSS / Atom",
          ) +
          "</small><div>" +
          btn("toggle:" + a.id, a.enabled ? "暂停" : "启用", "box") +
          btn("editrule:" + a.id, "编辑", "box") +
          btn("delete:" + a.id, "删除", "box") +
          "</div></div>"
        );
      })
      .join("") ||
      '<p class="muted">还没有提醒</p>' +
        btn("newrule:price", "＋ 为" + esc(r.name) + "设价格提醒", "shortcut"),
  );
  const refs = s.headlines.filter((x) => /^https:\/\//i.test(x.link || ""));
  update(
    "#news",
    refs
      .map(
        (x, i) =>
          '<a class="headline" target="_blank" rel="noreferrer" href="' +
          esc(x.link) +
          '">' +
          esc(x.title) +
          " <small>" +
          esc(x.site) +
          " · " +
          esc(hkTime(x.ts)) +
          " ↗</small></a>",
      )
      .join("") ||
      '<p class="muted">' +
        (s.source === "demo"
          ? "演示回放不关联真实报道"
          : "暂未匹配到该标的近 24 小时报道") +
        "</p>",
  );
  if (pane === "device") renderDevice(s, url);
  if (pane === "desk") renderChart();
  if (pane === "today") today.tick(s);
}
async function choosePeriod(value) {
  const token = ++chartRequest,
    c = data.selected;
  period = value;
  series = { code: c, loading: true };
  cursor = null;
  workspace(data);
  if (value === "live") {
    series = null;
    return;
  }
  if (data.source === "demo") {
    series = {
      code: c,
      error: "演示仅提供分时，切换真实行情后可看日 K 和周 K",
    };
    return renderChart();
  }
  try {
    for (let i = 0; i < 24; i++) {
      if (token !== chartRequest || data.selected !== c || period !== value)
        return;
      const v = await api("bars", { code: c, period: value });
      if (token !== chartRequest || data.selected !== c || period !== value)
        return;
      if (!v.pending) {
        series = { code: c, ...v };
        renderChart();
        return;
      }
      await new Promise((resolve) => setTimeout(resolve, 600));
    }
    throw Error("日线读取超时，点击周期重试");
  } catch (e) {
    if (token === chartRequest) {
      series = { code: c, error: e.message };
      renderChart();
    }
  }
}
function renderChart() {
  const el = $("#graph"),
    w = el.clientWidth,
    h = el.clientHeight,
    r = current(),
    live = period === "live";
  if (!w || !h) return;
  const xs = live ? data.graph : series?.rows;
  const token = JSON.stringify([
    w,
    h,
    r.code,
    r.state,
    r.error,
    r.prev,
    r.provider,
    r.minute_kind,
    r.missing,
    r.chart_end,
    r.change,
    period,
    xs,
    series?.source,
    series?.error,
    data.invert,
    data.headlines,
  ]);
  if (el._token === token) return;
  el._token = token;
  plot = null;
  const empty = live
    ? r.error || "等待有效报价"
    : series?.error || "读取腾讯财经日线…";
  if (!xs?.length) {
    el.textContent = empty;
    update(
      "#legend",
      live ? "没有可用的价格序列" : "日周 K 线独立来自腾讯财经",
    );
    return;
  }
  if (live && xs.length === 1) {
    el.innerHTML =
      '<div class="quiet-plot"><strong>仅有一笔快照</strong><p>暂无连续分时。分钟数据返回后，图表会自动更新。</p>' +
      btn("period:day", "查看日 K · 腾讯财经", "box") +
      "</div>";
    update("#legend", "快照 · 昨收 " + amount(r.prev));
    return;
  }
  const left = 6,
    right = w - (w < 440 ? 62 : 80),
    top = 17,
    bottom = h - 84,
    base = h - 29,
    span = right - left;
  const v = xs.map((d, i) =>
    live
      ? {
          i,
          axis: d[3],
          price: d[1],
          vol: d[2],
          label: timeAt(d[0], r.zone),
          ts: d[0],
        }
      : {
          i,
          axis: i,
          price: d[2],
          vol: d[5],
          label: d[0],
          o: d[1],
          high: d[3],
          low: d[4],
        },
  );
  const start = v[0].axis,
    end = v.at(-1).axis;
  const prev = live ? r.prev : null,
    prices = live
      ? [...v.map((a) => a.price), prev]
      : v.flatMap((a) => [a.high, a.low]);
  const min = Math.min(...prices),
    max = Math.max(...prices),
    pad = Math.max((max - min) * 0.06, 0.015),
    lo = min - pad,
    hi = max + pad;
  const x = (a) =>
    left +
    span *
      ((a.axis - start + (live ? 0 : 0.5)) /
        (end - start + (live ? 0 : 1) || 1));
  const y = (n) => bottom - ((bottom - top) * (n - lo)) / (hi - lo);
  const maxvol = Math.max(...v.map((d) => d.vol || 0), 1),
    hue = direction(r.change);
  // A closing auction can dwarf every other bar. Label any scale change
  // explicitly, and always expose the untransformed volume on hover.
  const volumes = v
    .map((d) => d.vol)
    .filter((n) => n > 0)
    .sort((a, b) => a - b);
  const compress =
    volumes.length >= 12 &&
    maxvol > 20 * volumes[Math.floor(volumes.length / 2)];
  const line = (x, y, u, v, col, dash = "") =>
    '<path d="M' +
    x +
    " " +
    y +
    "L" +
    u +
    " " +
    v +
    '" fill="none" stroke="' +
    col +
    '" stroke-dasharray="' +
    dash +
    '"/>';
  const text = (x, y, t, c = "#a4a9b0", anchor = "end") =>
    '<text x="' +
    x +
    '" y="' +
    y +
    '" text-anchor="' +
    anchor +
    '" fill="' +
    c +
    '">' +
    esc(t) +
    "</text>";
  let svg =
    '<defs><linearGradient id="fill" x2="0" y2="1"><stop stop-color="' +
    hue +
    '" stop-opacity=".22"/><stop offset="1" stop-color="' +
    hue +
    '" stop-opacity=".01"/></linearGradient></defs>';
  for (let j = 0; j <= 4; j++) {
    const n = hi - ((hi - lo) * j) / 4,
      py = y(n);
    if (prev != null && Math.abs(y(prev) - py) < 19) continue;
    svg +=
      line(left, py, right, py, "#32353a", "3 5") +
      text(w - 1, py + 4, amount(n));
  }
  if (prev != null)
    svg +=
      line(left, y(prev), right, y(prev), "#80878e", "5 5") +
      text(w - 1, y(prev) + 4, amount(prev), "#d7dadb");
  const step = span / Math.max(1, end - start + 1),
    bw = Math.min(12, Math.max(0.75, step * 0.64));
  let path = "",
    first,
    last;
  const flush = () => {
    if (!path) return;
    svg +=
      '<path d="' +
      path +
      " L" +
      last +
      " " +
      bottom +
      " H" +
      first +
      ' Z" fill="url(#fill)"/><path d="' +
      path +
      '" fill="none" stroke="' +
      hue +
      '" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>';
    if (last === first)
      svg +=
        '<circle cx="' +
        first +
        '" cy="' +
        y(v.find((z) => x(z) === first).price) +
        '" r="2" fill="' +
        hue +
        '"/>';
    path = "";
  };
  for (const a of v) {
    const px = x(a),
      py = y(a.price),
      clr = direction(a.price - (live ? (v[a.i - 1]?.price ?? r.prev) : a.o));
    a.x = px;
    a.y = py;
    if (live) {
      if (a.i && a.axis - v[a.i - 1].axis !== 1) flush();
      if (!path) first = px;
      path += (path ? " L" : "M") + px + " " + py;
      last = px;
    } else {
      svg +=
        line(px, y(a.high), px, y(a.low), clr) +
        '<rect x="' +
        (px - bw / 2) +
        '" y="' +
        Math.min(y(a.o), py) +
        '" width="' +
        bw +
        '" height="' +
        Math.max(1, Math.abs(py - y(a.o))) +
        '" fill="' +
        clr +
        '"/>';
    }
    if (a.vol > 0) {
      const vh = 40 * (compress ? Math.sqrt(a.vol / maxvol) : a.vol / maxvol);
      svg +=
        '<rect x="' +
        (px - bw / 2) +
        '" y="' +
        (base - vh) +
        '" width="' +
        bw +
        '" height="' +
        vh +
        '" fill="' +
        clr +
        '" opacity=".52"/>';
    }
  }
  flush();
  if (live) {
    const tail = v.at(-1);
    svg +=
      '<circle cx="' +
      tail.x +
      '" cy="' +
      tail.y +
      '" r="4.2" fill="' +
      hue +
      '"/>';
    for (const ref of data.headlines) {
      const a = v.find(
        (p) => Math.floor(p.ts / 60) === Math.floor(ref.ts / 60),
      );
      if (!a || !/^https:\/\//i.test(ref.link || "")) continue;
      svg +=
        '<a target="_blank" rel="noreferrer" href="' +
        esc(ref.link) +
        '"><title>' +
        esc(ref.title) +
        "</title>" +
        line(a.x, a.y, a.x, Math.max(11, a.y - 28), "#ffb458") +
        '<circle cx="' +
        a.x +
        '" cy="' +
        Math.max(11, a.y - 28) +
        '" r="5" fill="#ffb458"/></a>';
    }
  }
  const labels = Math.min(w < 480 ? 4 : 6, v.length);
  let prevX = -100;
  for (let i = 0; i < labels; i++) {
    const a = v[Math.round((i * (v.length - 1)) / Math.max(1, labels - 1))];
    if (i && i < labels - 1 && (a.x - prevX < 61 || right - a.x < 61)) continue;
    svg += text(
      a.x,
      h - 6,
      live ? a.label : a.label.slice(5),
      "#a6a9ad",
      i === 0 ? "start" : i === labels - 1 ? "end" : "middle",
    );
    prevX = a.x;
  }
  el.innerHTML =
    '<svg width="' +
    w +
    '" height="' +
    h +
    '" aria-hidden="true">' +
    svg +
    '</svg><div class="cross" hidden><i></i><b></b><output></output></div>';
  const legend = live
    ? [
        r.missing ? "缺 " + r.missing + " 分钟" : r.minute_kind,
        r.points + " 点",
        r.chart_end && r.ts - r.chart_end > 120 ? "常规盘" : "",
        "昨收 " + amount(prev),
      ]
        .filter(Boolean)
        .join(" · ")
    : series.source + " · " + v.at(-1).label + " · 末根或未收";
  update(
    "#legend",
    "<span>" +
      esc(legend) +
      "</span><span>" +
      (live
        ? "成交量 · " +
          (r.provider === "腾讯财经" && /^(sh|sz)/.test(r.code)
            ? "手"
            : r.demo || data.source === "demo"
              ? "演示"
              : r.provider === "富途 OpenD"
                ? "股"
                : "源口径")
        : "成交量 · 源口径") +
      (compress ? " · 平方根刻度" : "") +
      "</span>",
  );
  plot = { v, w, h, right, top, bottom, live, unit: unitFor(r.code) };
  if (cursor !== null) showPoint(Math.min(cursor, v.length - 1));
}
function showPoint(i) {
  if (!plot) return;
  const { v, w, live } = plot,
    p = v[i],
    box = $("#graph .cross");
  if (!p || !box) return;
  cursor = i;
  box.hidden = false;
  box.querySelector("i").style.left = p.x + "px";
  box.querySelector("b").style.top = p.y + "px";
  const tip = box.querySelector("output");
  tip.innerHTML =
    "<strong>" +
    esc(p.label) +
    "</strong>" +
    (live
      ? "价格 " + amount(p.price) + " " + plot.unit
      : "开 " +
        amount(p.o) +
        "　收 " +
        amount(p.price) +
        "<br>高 " +
        amount(p.high) +
        "　低 " +
        amount(p.low)) +
    "<br>成交量 " +
    (p.vol == null ? "—" : p.vol.toLocaleString("zh-CN"));
  tip.style.left =
    Math.max(
      0,
      Math.min(
        w - tip.offsetWidth,
        p.x > w / 2 ? p.x - tip.offsetWidth - 14 : p.x + 14,
      ),
    ) + "px";
}
function initGraph() {
  const el = $("#graph");
  function hover(e) {
    if (!plot) return;
    const x = e.clientX - el.getBoundingClientRect().left;
    const p = plot.v.reduce((a, b) =>
      Math.abs(a.x - x) < Math.abs(b.x - x) ? a : b,
    );
    showPoint(p.i);
  }
  el.onpointermove = hover;
  el.onpointerdown = hover;
  el.onpointerleave = () => {
    cursor = null;
    if ($("#graph .cross")) $("#graph .cross").hidden = true;
  };
  el.onkeydown = (e) => {
    if (!plot || !["ArrowLeft", "ArrowRight"].includes(e.key)) return;
    e.preventDefault();
    e.stopPropagation();
    showPoint(
      Math.max(
        0,
        Math.min(
          plot.v.length - 1,
          (cursor ?? plot.v.length - 1) + (e.key === "ArrowRight" ? 1 : -1),
        ),
      ),
    );
  };
  new ResizeObserver(() => {
    if (data && pane === "desk") renderChart();
  }).observe(el);
}

// Local CSS illustration of the Cardputer-Adv, driven by the actual LCD frame.
const txt = (
  x,
  y,
  str,
  size = 12,
  color = "#fff",
  b = 500,
  end = false,
  mono = false,
) =>
  '<text x="' +
  x +
  '" y="' +
  y +
  '" fill="' +
  color +
  '" font-family="' +
  (mono ? "Menlo,monospace" : "PingFang SC,sans-serif") +
  '" font-size="' +
  size +
  '" font-weight="' +
  b +
  '" text-anchor="' +
  (end ? "end" : "start") +
  '">' +
  esc(str) +
  "</text>";
function board(page, url, light) {
  let keys = [
    "esc 1 2 3 4 5 6 7 8 9 0 - = del",
    "tab Q W E R T Y U I O P [ ] ＼",
    "fn Aa A S D F G H J K L ; ’ ↵",
    "ctrl opt alt Z X C V B N M , . / ␣",
  ]
    .join(" ")
    .split(" ");
  let symbols = [
    "",
    "!",
    "@",
    "#",
    "$",
    "%",
    "^",
    "&",
    "*",
    "(",
    ")",
    "_",
    "+",
  ];
  const pins = Array.from(
    { length: 15 },
    (_, i) =>
      '<circle cx="' +
      (10 + i * 12) +
      '" cy="' +
      (i % 2 ? 117 : 129) +
      '" r="5.6" fill="' +
      (i < 10
        ? "#0bb9cf"
        : ["#7c7773", "#82c452", "#f59139", "#ffd02f", "#9288d6"][i - 10]) +
      '"/>' +
      txt(10 + i * 12, i % 2 ? 119 : 131, i, 6, "#222", 600),
  ).join("");
  return (
    '<div class="machine"><div class="shell"><button class="g0" data-a="type" title="网页只支持打字，语音请按实体 G0">G0</button><div class="cap"><div class="badge"><b>CARDPUTER</b><strong>ADV</strong><i></i></div><div class="panel"><img alt="掌机同步画面" src="' +
    esc(url) +
    '"></div><div class="m5">M5</div><div class="bolt"></div><div class="bolt r"></div><div class="stamp"><svg viewBox="0 0 186 140"><g transform="translate(23,106) rotate(-90)">' +
    txt(0, 0, "STAMP", 17, "#272522", 600) +
    txt(59, 0, "S3A", 17, "#be3c27", 800) +
    txt(0, 13, "ESP32-S3FN8", 10, "#037a9c", 600) +
    "</g>" +
    '<path d="M42 4V108" stroke="#ababaa"/>' +
    txt(48, 17, "M5", 15, "#0b79a6", 700) +
    txt(80, 16, "3V3   G   5V   G0", 9, "#333", 700) +
    '<rect x="53" y="26" width="47" height="72" rx="7" fill="#223733"/><circle cx="76" cy="44" r="10" fill="#f47c31"/>' +
    txt(62, 65, "BTN", 12, "#fff", 700) +
    txt(69, 84, "0", 16, "#fff", 700) +
    txt(110, 44, "CE", 22, "#333", 500) +
    txt(110, 62, "FCC", 14, "#222", 700) +
    txt(110, 82, "USB", 15, "#222", 700) +
    txt(109, 97, "ESP32-S3", 10, "#444", 600) +
    pins +
    '</svg></div><i class="glow" style="color:' +
    light +
    '"></i></div><div class="matrix">' +
    keys
      .map(
        (k, i) =>
          '<button data-board="' +
          k +
          '" class="key ' +
          (["esc", "fn"].includes(k)
            ? "hot"
            : k === "Aa"
              ? "blue"
              : k === "opt"
                ? "alt"
                : ["↵", "del"].includes(k)
                  ? "dark"
                  : i === page + 1
                    ? "sel"
                    : "") +
          '"><span>' +
          k +
          "<sup>" +
          (symbols[i] || { 39: ":", 52: "<", 53: ">", 54: "?" }[i] || "") +
          "</sup></span><i></i></button>",
      )
      .join("") +
    "</div></div></div>"
  );
}
function renderDevice(s, url) {
  const h = s.hand,
    v = s.visual,
    display = h.overlay || (!v && h.enabled);
  const title = display
    ? h.names[h.page - 1]
    : v?.title || s.pages[s.options.page].title;
  const matched = s.device.shown === (display ? h.checksum : v?.checksum);
  const connection = !s.device.connected
    ? "预览 · 未连接"
    : matched
      ? "已同步"
      : "已连接";
  const light = h.quiet
    ? "transparent"
    : s.notice
      ? "#ffae47"
      : direction(current().change);
  const tabs = h.names
    .map((name, i) =>
      btn(
        "pad:" + (i + 1),
        "<b>" + (i + 1) + "</b>" + name,
        display && i === h.page - 1 ? "active" : "",
      ),
    )
    .join("");
  const nav = [
    ["a", "A 上一只"],
    ["d", "D 下一只"],
    ["w", "W 向上"],
    ["s", "S 向下"],
    ["!", "↵ 详情 / 确认"],
    ["x", "X 返回"],
  ];
  update(
    "#lab",
    '<section class="device-stage"><div class="bar"><small>CARDPUTER–ADV　/　K132</small><div class="row">' +
      btn("find", "输入代码", "box") +
      btn("quiet", h.quiet ? "Q 解除静音" : "Q 静音", "box") +
      '</div></div><div class="tabletop">' +
      board(display ? h.page - 1 : -1, url, light) +
      '</div><div class="modes">' +
      tabs +
      '</div></section><section class="lens"><div class="bar"><h2>' +
      esc(title) +
      " <small>240 × 135 · " +
      connection +
      "</small></h2>" +
      btn("original", oneToOne ? "放大" : "原始尺寸", "box") +
      '</div><div class="magnifier"><img class="' +
      (oneToOne ? "natural" : "") +
      '" src="' +
      esc(url) +
      '" alt="掌机放大显示"></div><div class="hint">' +
      esc(display ? h.note : v?.source || s.pages[s.options.page].note) +
      "</div>" +
      btn("type", "在网页打字提问 ↗", "solid") +
      '<small>语音请按住实体 G0，松开发送。网页不使用麦克风。</small><div class="moves">' +
      nav.map(([key, title]) => btn("pad:" + key, title, "box")).join("") +
      "</div></section>",
  );
}
function keyAction(k) {
  const map = {
    q: "quiet",
    b: "agent",
    "/": "find",
    "↵": "pad:!",
    enter: "pad:!",
    esc: "pad:x",
    escape: "pad:x",
    0: "key:0",
    7: "open:GLO",
    8: "open:VOL",
    9: "open:EVT",
    z: "key:z",
    n: "compare",
    m: "headlines",
    i: "recall",
    v: "reading",
  };
  if (/^[1-6wasdx]$/.test(k)) return action("pad:" + k);
  if (map[k]) return action(map[k]);
  if (k === "-" || k === "=") return msg("请按掌机实体 − / = 键调整音量");
  if (/^[a-z]$/.test(k)) return findCode(k);
  msg("网页映射见「键位说明」");
}
function workspaceKey(k, e) {
  if (
    pane === "device" &&
    (/^[0-9a-z/=-]$/.test(k) || ["enter", "escape"].includes(k))
  ) {
    e.preventDefault();
    keyAction(k);
    return true;
  }
  if (pane === "today" && ["a", "d", "enter"].includes(k)) {
    e.preventDefault();
    today.key(k);
    return true;
  }
  if (pane !== "desk") return false;
  if (k === "a" || k === "d") {
    const i = data.rows.indexOf(current());
    action(
      "select:" +
        data.rows[
          (i + (k === "a" ? -1 : 1) + data.rows.length) % data.rows.length
        ].code,
    );
    return true;
  }
  if (k === "w" || k === "s") {
    const periods = ["live", "day", "week"];
    choosePeriod(periods[(periods.indexOf(period) + (k === "s" ? 1 : 2)) % 3]);
    return true;
  }
  if (k === "q") {
    action("quiet");
    return true;
  }
  if (/^[1-6]$/.test(k)) {
    setPane("device");
    action("pad:" + k);
    return true;
  }
  if (k === "enter") {
    revealChat();
    $("#q").focus();
    e.preventDefault();
    return true;
  }
  return false;
}
document.addEventListener("click", (e) => {
  const key = e.target.closest("[data-board]");
  if (key && data) keyAction(key.dataset.board.toLowerCase());
});
function formModal(title, body, submit, run) {
  modal(
    title,
    '<form id="edit">' +
      body +
      '<div role="alert"></div><button class="solid" type="submit">' +
      esc(submit) +
      "</button></form>",
  );
  $("#edit").onsubmit = async (e) => {
    e.preventDefault();
    const form = e.currentTarget,
      button = form.querySelector("button[type=submit]");
    button.disabled = true;
    try {
      await run(Object.fromEntries(new FormData(form)));
      if (form.isConnected) dialog.close();
      await refresh(true);
    } catch (err) {
      form.querySelector('[role="alert"]').textContent = err.message;
    } finally {
      button.disabled = false;
    }
  };
}
function selectField(name, label, options, value) {
  return (
    "<label>" +
    label +
    '<select name="' +
    name +
    '">' +
    options
      .map(
        ([v, t]) =>
          '<option value="' +
          esc(v) +
          '" ' +
          (String(v) === String(value) ? "selected" : "") +
          ">" +
          esc(t) +
          "</option>",
      )
      .join("") +
    "</select></label>"
  );
}
function field(name, label, value = "", attrs = "") {
  return (
    "<label>" +
    label +
    '<input required name="' +
    name +
    '" value="' +
    esc(value) +
    '" ' +
    attrs +
    "></label>"
  );
}
function manage() {
  formModal(
    "管理自选",
    '<div class="manage">' +
      data.rows
        .map(
          (r) =>
            '<div class="bar"><span>' +
            esc(r.name) +
            "　" +
            symbol(r.code) +
            '</span><button type="button" data-a="drop:' +
            r.code +
            '">移除</button></div>',
        )
        .join("") +
      "</div>" +
      field(
        "code",
        "添加股票代码",
        "",
        "placeholder='如 QQQ、00700、600519' maxlength=18",
      ),
    "加入自选",
    (f) => api("add", f),
  );
}
function findCode(seed = "") {
  formModal(
    "输入股票代码",
    field(
      "find",
      "代码",
      seed.toUpperCase(),
      "placeholder='QQQ、00700、600519' maxlength=10",
    ),
    "查看行情",
    (f) => api("hand", f),
  );
  $("#edit input").focus();
}
let editing = null;
function ruleForm(r = {}, kind = "price") {
  editing = r;
  const tabs = [
    ["price", "股价"],
    ["percent", "涨跌幅"],
    ["event", "日程"],
    ["news", "新闻关键词"],
  ];
  const stock = kind === "price" || kind === "percent";
  let body =
    '<div class="rule-tabs">' +
    tabs
      .map(
        ([v, t]) =>
          '<button type="button" data-a="kind:' +
          v +
          '" class="' +
          (kind === v ? "selected" : "") +
          '">' +
          t +
          "</button>",
      )
      .join("") +
    "</div>";
  if (stock) {
    const symbolRow = data.rows.find((x) => x.code === r.code) || current();
    const numeric = r.field === "last" ? kind === "price" : kind === "percent";
    body += selectField(
      "code",
      "标的",
      data.rows.map((x) => [x.code, x.name + " · " + symbol(x.code)]),
      symbolRow.code,
    );
    if (kind === "percent")
      body += selectField(
        "field",
        "比较基准",
        [
          ["change", "相对昨收"],
          ["move", "近五分钟"],
        ],
        r.field,
      );
    body +=
      '<div class="fields">' +
      selectField(
        "side",
        "方向",
        [
          ["up", "上穿"],
          ["down", "下穿"],
        ],
        r.side,
      ) +
      field(
        "value",
        kind === "price" ? "价格" : "涨跌幅 %",
        numeric ? (r.value ?? "") : "",
        "type=number step=any",
      ) +
      "</div>" +
      selectField(
        "dwell",
        "确认时间",
        [0, 1, 3, 5, 10].map((n) => [
          n,
          n ? "持续 " + n + " 分钟" : "立即提醒",
        ]),
        r.dwell || 0,
      ) +
      "<p>首笔有效报价建立基线，之后越线才会提醒。过期或休市暂停判断。</p>";
  } else if (kind === "event") {
    const time = new Date(
      ((r.at || Date.now() / 1000 + 3600) + 8 * 3600) * 1000,
    )
      .toISOString()
      .slice(0, 16);
    body +=
      field(
        "title",
        "事件名称",
        r.title,
        "maxlength=64 placeholder='例如 腾讯财报'",
      ) +
      field("when", "北京时间", time, "type=datetime-local") +
      field(
        "lead",
        "提前多少分钟",
        r.lead ?? 15,
        "type=number min=0 max=43200",
      );
  } else
    body +=
      field(
        "url",
        "公开 RSS / Atom 地址",
        r.url,
        "type=url maxlength=1024 placeholder='https://…'",
      ) +
      field("keyword", "标题关键词", r.keyword, "maxlength=40") +
      "<p>仅使用公开 HTTPS 地址。首次抓取建立基线，不补发旧新闻。</p>";
  formModal(r.id ? "编辑提醒" : "创建提醒", body, "保存提醒", async (f) => {
    f.kind = stock ? "price" : kind;
    if (r.id) f.id = r.id;
    if (kind === "price") f.field = "last";
    if (kind === "event") f.at = Date.parse(f.when + ":00+08:00") / 1000;
    await api("rule", f);
    msg("提醒已保存");
  });
}
async function workstationAction(op, v) {
  switch (op) {
    case "pane":
      setPane(v);
      await refresh(true);
      break;
    case "period":
      await choosePeriod(v);
      break;
    case "type":
      revealChat();
      $("#q").focus();
      break;
    case "find":
      findCode();
      break;
    case "prompt":
      await askDesk(
        current().name +
          [
            data.source === "demo" ? "现在多少钱？" : "近五日量价如何？",
            "日内回撤有多大？",
            "有哪些相关新闻？",
          ][+v],
      );
      break;
    case "transcript":
      modal(
        "本页对话",
        transcript
          .map(
            (r) =>
              '<div class="entry"><b>' +
              esc(r.question) +
              "</b><p>" +
              esc(r.answer) +
              "</p>" +
              r.refs
                .filter((x) => /^https:\/\//.test(x.link || ""))
                .map(
                  (x) =>
                    '<a target="_blank" rel="noreferrer" href="' +
                    esc(x.link) +
                    '">' +
                    esc(x.site + " · " + x.title) +
                    " ↗</a>",
                )
                .join("") +
              "</div>",
          )
          .join("") +
          '<p>仅保留本页最近 25 次文字提问。<a href="/">查看掌机语音记录 ↗</a></p>',
      );
      break;
    case "manage":
      manage();
      break;
    case "drop":
      await api("remove", { code: v });
      await refresh(true);
      manage();
      break;
    case "kind":
      ruleForm(editing, v);
      break;
    case "newrule":
      ruleForm();
      break;
    case "editrule": {
      const r = (await api("state")).rules.find((x) => x.id === v);
      if (!r) throw Error("该提醒已删除");
      ruleForm(
        r,
        r.kind === "price" && r.field !== "last" ? "percent" : r.kind,
      );
      break;
    }
    case "preferences":
      formModal(
        "终端设置",
        selectField(
          "source",
          "行情来源",
          Object.entries(sources),
          data.source,
        ) +
          '<p>更换来源会重建价格提醒基线。日 K 和周 K 单独使用腾讯财经。<button type="button" data-a="source">查看来源详情</button></p><div class="bar"><a href="/#settings">灯光与播报 ↗</a><a href="/wifi">掌机配网 ↗</a><a href="/">原控制台 ↗</a></div>',
        "保存设置",
        async (f) => {
          if (f.source !== data.source) {
            period = "live";
            await api("source", { value: f.source });
          }
        },
      );
      break;
    case "compare":
      await askDesk("QQQ和标普比");
      break;
    case "headlines":
      await askDesk(current().name + "有哪些新闻？");
      break;
    case "reading":
      modal(
        "在掌机上朗读",
        "<p>朗读当前 QQQ 简报，轻按实体 G0 可以打断。</p>" +
          btn("read", "确认朗读", "box"),
      );
      break;
    default:
      return false;
  }
  return true;
}
function followHash() {
  const next = location.hash.slice(1);
  if (["today", "desk", "device", "pro"].includes(next)) setPane(next);
}
window.addEventListener("hashchange", followHash);
document.addEventListener("DOMContentLoaded", () => {
  initGraph();
  followHash();
});
