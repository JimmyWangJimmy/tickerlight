"use strict";
const $ = (s) => document.querySelector(s),
  esc = (t) =>
    String(t ?? "").replace(
      /[<>&"']/g,
      (c) =>
        ({
          "&": "&amp;",
          "<": "&lt;",
          ">": "&gt;",
          '"': "&quot;",
          "'": "&#39;",
        })[c],
    );
const btn = (a, t, c = "") =>
  '<button class="' + c + '" data-a="' + a + '">' + t + "</button>";
const groups = {
  我的桌面: "MAP REL VOL EVT DD RSK",
  看市场: "GLO MAP REL VOL EVT YLD",
  看组合: "PNL RSK DD COR MAP BRF",
  看公司: "QTE FIN EPS VAL REL EVT",
  等事件: "CAL MON EVT VOL BRF QTE",
};
const states = {
  demo: "演示",
  closed: "休市",
  stale: "过期",
  unknown: "未知",
  offline: "离线",
  halted: "停牌",
  delayed: "延迟",
  fresh: "盘中",
};
const dialog = $("dialog");
let data,
  group = "我的桌面",
  focus = "",
  actual = false,
  replace = -1,
  last = "",
  seq = 0,
  timer;
function msg(m) {
  clearTimeout(timer);
  $("#toast").textContent = m;
  timer = setTimeout(() => ($("#toast").textContent = ""), 3000);
}
async function api(op = "terminal", body) {
  const res = await fetch(
    "/api/" + op,
    body
      ? {
          method: "POST",
          body: JSON.stringify(body),
          headers: { "Content-Type": "application/json", "X-TickerLight": "1" },
        }
      : {},
  );
  if (!res.ok) throw Error((await res.json()).error || "请求失败");
  return res.json();
}
async function refresh(force = false) {
  const ticket = ++seq;
  try {
    const state = await api();
    if (seq !== ticket) return;
    data = state;
    const token = JSON.stringify([
      state.pages,
      state.rows,
      state.options,
      state.selected,
      state.device.connected,
      state.visual?.id,
      state.problem,
      state.agent?.ready,
      state.agent?.stage,
      state.agent?.error,
      state.agent?.recalling,
    ]);
    $("#link").textContent =
      state.source === "demo"
        ? "演示回放"
        : state.device.connected
          ? state.device.transport === "wifi"
            ? "● Wi-Fi 已连接"
            : "● USB 已连接"
          : "仅网页";
    $("#status").textContent =
      state.problem ||
      (state.agent?.ready &&
        (state.agent.error ||
          (state.agent.stage !== "待命" && "QQQ · " + state.agent.stage))) ||
      "掌机 " +
        (state.visual?.key ||
          (state.hand?.enabled
            ? state.hand.names[state.hand.page - 1]
            : state.options.page)) +
        "　·　" +
        (state.source === "demo" ? "演示行情" : "只读快照") +
        "　·　组合为假设权重";
    if (waiting && state.agent?.ready && state.agent.stage !== "待命") {
      $("#brief").textContent = "QQQ 研究中　·　" + state.agent.stage + "…";
    }
    cockpit(state);
    radarBar(state);
    showBrief(state);
    if (
      force ||
      (token !== last && !document.activeElement.matches("select,input"))
    ) {
      render();
      last = token;
    }
  } catch (e) {
    $("#link").textContent = "离线";
    $("#status").textContent = "已断开服务 · 屏幕为旧快照";
    $("main").style.opacity = ".5";
    last = "";
  }
}
const home = () => data.options.layout || groups["我的桌面"].split(" ");
const list = () => (group === "我的桌面" ? home() : groups[group].split(" "));
const img = (id) =>
  '<img class="lcd" alt="' +
  esc(data.pages[id].title) +
  '" src="/api/frame/' +
  id +
  "?v=" +
  data.pages[id].image +
  '">';
function controls(id) {
  const opt = (name, title, values) =>
    "<label>" +
    title +
    '</label><select data-opt="' +
    name +
    '">' +
    values
      .map(
        (v) =>
          '<option value="' +
          v +
          '" ' +
          (data.options[name] === v ? "selected" : "") +
          ">" +
          ({
            weight: v === 0 ? "等权" : v + "%",
            bench: v ? "含自身等权" : "其他自选中位数",
          }[name] ?? v) +
          "</option>",
      )
      .join("") +
    "</select>";
  const weight = opt(
    "weight",
    "当前标的假设权重",
    [0, 5, 10, 15, 20, 25, 30, 35, 40, 50, 60, 75, 90, 100],
  );
  return (
    {
      REL: opt("bench", "同市场比较基准", [0, 1]),
      PNL: weight,
      RSK: weight + opt("shock", "假设单股变化 %", [-20, -10, -7, -5, -3, -1]),
      FIN:
        opt("sales", "每股营收同比门槛 %", [0, 5, 10, 15, 20, 25, 30]) +
        opt(
          "margin",
          "经营利润率门槛 %",
          [5, 10, 15, 20, 22, 24, 25, 30, 35, 40, 45, 50],
        ),
      VAL:
        opt(
          "pe",
          "三年后市盈率 · 倍",
          [5, 10, 15, 20, 24, 25, 30, 35, 40, 50, 60, 80],
        ) + opt("goal", "要求年化价格回报 %", [0, 3, 5, 8, 10, 12, 15, 20]),
      EVT:
        opt("period", "采样聚合 · 分钟", [1, 5, 15, 30]) +
        '<div class="row keys">' +
        btn("key:k", "上一针", "box") +
        btn("key:l", "下一针", "box") +
        btn("key:z", "局部 / 全图", "box") +
        "</div>",
      CAL: '<a href="/">去控制台管理日程 ↗</a>',
      MON: '<a href="/">管理股价、日程与关键词 ↗</a>',
    }[id] || ""
  );
}
let radarToken = "";
function trend(r) {
  const prices = r.plot,
    lo = Math.min(...prices),
    hi = Math.max(...prices);
  const path = prices
    .map(
      (n, i) =>
        (i ? "L" : "M") +
        ((i * 116) / (prices.length - 1)).toFixed(1) +
        " " +
        (hi === lo ? 18 : 32 - ((n - lo) * 28) / (hi - lo)).toFixed(1),
    )
    .join(" ");
  return (
    '<svg aria-hidden="true" viewBox="0 0 120 36"><path d="' +
    path +
    '" fill="none" stroke="#8dbffa" stroke-width="1.7" stroke-linejoin="round"/></svg>'
  );
}
function radarBar(s) {
  const panel = $("#radar"),
    r = s.radar;
  if (!r) return;
  const token = JSON.stringify([
    r,
    s.source,
    s.visual?.report,
    s.rows.map((x) => x.state),
  ]);
  if (token === radarToken) return;
  radarToken = token;
  const top = r.items[0],
    live = s.rows.filter((x) => x.state === "fresh").length;
  const mode =
    s.source === "demo"
      ? "演示暂停筛选"
      : r.quiet
        ? "免打扰"
        : r.auto
          ? "主动观察"
          : "仅收件箱";
  const status =
    r.error ||
    (s.source === "demo"
      ? "切到真实行情即可开始观察"
      : live
        ? live + " 只盘中 · 暂无新发现"
        : "暂无新鲜盘中报价 · 等待更新");
  const badge =
    '<button class="watch" data-a="inbox"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><path d="M12 12 21 3"/><circle cx="12" cy="12" r="1.5" fill="currentColor"/></svg>' +
    esc(mode) +
    "</button>";
  const link = btn("inbox", "汇报 " + r.items.length + "　›", "box");
  if (!top || s.visual?.report) {
    panel.innerHTML =
      badge +
      "<small>" +
      esc(top ? "按住 G0 继续问，或说「下一条」" : status) +
      "</small>" +
      link;
    return;
  }
  panel.innerHTML =
    badge +
    '<button class="signal" data-a="story:' +
    top.id +
    '">' +
    trend(top) +
    "<span><strong>" +
    esc(top.headline) +
    "</strong>　" +
    esc(top.reason) +
    "<small>" +
    esc(top.source) +
    (top.news ? "　·　" + esc(top.news) : "") +
    '</small></span></button><div class="row">' +
    btn("story:" + top.id, "展开 ↗", "hot") +
    btn("skip:" + top.id, "略过") +
    link +
    "</div>";
}
function inbox() {
  const r = data.radar;
  modal(
    "主动观察",
    '<div class="bar mode"><span>' +
      (r.auto ? "重要动态可在掌机静默展示" : "只存入汇报列表") +
      (r.quiet ? " · 免打扰中" : "") +
      "</span>" +
      btn("auto", r.auto ? "仅收件箱" : "恢复上屏", "box") +
      "</div><p>盘中看约 5 分钟变动、放量和重要公司报道。每个市场收盘后，挑一只有足够数据的自选复盘。仅保留近 24 小时，时间为交易地当地时间。</p>" +
      (r.items
        .map(
          (i) =>
            '<div class="story"><button data-a="story:' +
            i.id +
            '"><em>' +
            esc(i.kind) +
            "</em>　<b>" +
            esc(i.headline) +
            "</b><p>" +
            esc(i.reason) +
            "</p><small>" +
            esc(i.source) +
            "</small></button>" +
            btn("skip:" + i.id, "略过") +
            "</div>",
        )
        .join("") || "<p>暂时没有可查看的汇报。</p>") +
      "<details><summary>筛选和打扰规则</summary><p>盘中只用新鲜报价。约 5 分钟涨跌达到 1%，或达到 0.45% 且上一分钟成交量至少为前 19 分钟中位数的 3 倍。开收盘附近不做放量判断。新闻按相关标题和关键词筛选，非涨跌归因。</p><p>同一只股票冷却 30 分钟，自动上屏至少间隔 15 分钟，24 秒后返回。手动查看、语音、阈值提醒与免打扰优先。暂停上屏不影响你设置的提醒。</p></details>",
  );
}

let briefToken = "",
  waiting = false;
function showBrief(s) {
  const v = s.visual,
    panel = $("#brief");
  if (waiting) return;
  const ok = v && s.device.connected && s.device.shown === v.checksum;
  const token =
    (v?.id || "") +
    String(ok) +
    (v?.answer || "") +
    (v?.edge_id ? String(s.agent?.recalling) : "");
  if (briefToken === token) return;
  briefToken = token;
  panel.replaceChildren();
  if (!v) return;
  const citations = v.refs
    .filter((r) => /^https:\/\//i.test(r.link || ""))
    .map(
      (r) =>
        '<a target="_blank" rel="noopener noreferrer" href="' +
        esc(r.link) +
        '">' +
        esc(r.site) +
        (r.ts ? " · " + esc(hkTime(r.ts)) : "") +
        " · " +
        esc(r.title) +
        " ↗</a>",
    )
    .join("");
  const lines = v.answer.split("\n").filter((x) => x !== v.source);
  panel.innerHTML =
    '<div class="evidence"><div class="bar"><em>' +
    esc(v.key) +
    "　" +
    esc(v.title) +
    "</em><small>" +
    (s.agent?.recalling
      ? "● 掌机回看缓存"
      : ok
        ? "● 掌机已显示"
        : s.device.connected
          ? "画面同步中"
          : "网页快照") +
    '</small></div><img class="lcd" src="/api/visual/' +
    esc(v.id) +
    '" alt="' +
    esc(v.title) +
    '"></div><div class="insight"><div class="bar"><small>' +
    esc(new Date(v.ts * 1000).toLocaleTimeString("zh-CN", { hour12: false })) +
    (v.pi
      ? "　Pi Agent" + (v.edge_id ? " · #" + esc(v.edge_id) : "") + "</small>"
      : v.key === "EDGE"
        ? "　掌机研究 · #" + esc(v.edge_id) + "</small>"
        : v.key === "RAD"
          ? "　主动汇报</small>"
          : "　对话快照</small>") +
    btn("return", "返回盯盘 ×", "box") +
    "</div><h2>" +
    esc(v.question) +
    "</h2><p>" +
    lines.map((line) => esc(line)).join("<br>") +
    "</p><small>" +
    esc(v.source) +
    (v.pi || v.edge_id
      ? '</small><div class="pipeline">' +
        (v.pi_steps || s.agent?.steps || [])
          .map((x) => "<span>" + esc(x) + "</span>")
          .join("") +
        "</div><small>"
      : "") +
    '</small><div class="refs">' +
    citations +
    '</div><div class="row follow">' +
    (v.report &&
    v.key === "RAD" &&
    ["收盘复盘", "量价异动", "短线异动", "公司动态"].includes(v.title) &&
    s.device.connected
      ? btn("narrate:" + v.report, "▶ 掌机播报", "box")
      : "") +
    (v.edge_id
      ? (s.agent?.recalling
          ? btn("unrecall", "结束回看", "box")
          : btn("recall", "回看 · I", "box")) +
        btn("read", "▶ 朗读 · V", "box")
      : "") +
    (v.draft
      ? btn("confirm:" + v.id, "确认" + esc(v.draft), "solid")
      : btn("draft:" + v.code, "＋ 价格提醒", "box")) +
    (v.preview ? btn("track:" + v.code, "＋ 加入自选并跟踪", "box") : "") +
    v.next.map((q, i) => btn("again:" + i, esc(q) + " ↗", "box")).join("") +
    "</div></div>";
}
async function askDesk(text) {
  if (waiting || !text.trim()) return;
  waiting = true;
  const panel = $("#brief");
  panel.textContent = "正在核对数据和图表…";
  briefToken = "";
  try {
    const reply = await api("ask", { text, model: useModel });
    waiting = false;
    if (reply.visual) {
      await refresh(true);
    } else {
      panel.replaceChildren();
      const p = document.createElement("p");
      p.textContent = reply.answer;
      panel.append(p);
      panel.insertAdjacentHTML("beforeend", btn("return", "返回盯盘 ×", "box"));
      briefToken =
        (data.visual?.id || "") +
        String(
          data.visual &&
            data.device.connected &&
            data.device.shown === data.visual.checksum,
        ) +
        (data.visual?.answer || "");
    }
  } catch (e) {
    waiting = false;
    panel.textContent = e.message;
  }
}
function render() {
  const ids = list(),
    sel =
      data.visual?.key ||
      (data.hand.enabled
        ? data.hand.names[data.hand.page - 1]
        : data.options.page),
    main = $("main");
  main.style.opacity = "1";
  $(".tape").innerHTML = data.rows
    .map((r) =>
      btn(
        "select:" + r.code,
        esc(r.name) +
          ' <b class="' +
          (r.state === "fresh" || r.state === "demo"
            ? r.change >= 0
              ? "up"
              : "down"
            : "") +
          '">' +
          (r.last == null
            ? "—"
            : r.last.toFixed(2) +
              "　" +
              (r.change >= 0 ? "+" : "") +
              r.change.toFixed(2) +
              "%") +
          "</b>　<small>" +
          states[r.state] +
          "</small>",
        r.code === data.selected ? "selected" : "",
      ),
    )
    .join("");
  $(".top").innerHTML =
    "<nav>" +
    Object.keys(groups)
      .map((g) => btn("group:" + g, g, group === g ? "selected" : ""))
      .join("") +
    '</nav><div class="row"><small>掌机 ' +
    sel +
    " · " +
    (data.source === "demo" ? "演示" : "只读") +
    "</small>" +
    (data.agent?.ready ? btn("agent", "B　QQQ 简报", "box") : "") +
    btn("library", "全部指令　/", "box") +
    "</div>";
  if (!focus) {
    main.innerHTML =
      '<div class="grid">' +
      ids
        .map(
          (id, i) =>
            '<article class="tile ' +
            (id === sel ? "on" : "") +
            '"><div class="bar strip"><div class="row"><em>' +
            id +
            "</em><b>" +
            data.pages[id].title +
            '</b></div><div class="row"><kbd>' +
            (i + 1) +
            "</kbd>" +
            (group === "我的桌面" ? btn("swap:" + i, "⇄", "swap") : "") +
            "</div></div>" +
            btn("open:" + id, img(id), "open") +
            "</article>",
        )
        .join("") +
      "</div>";
    return;
  }
  const page = data.pages[focus],
    r = data.rows.find((r) => r.code === data.selected);
  main.innerHTML =
    '<div class="split"><section><div class="device ' +
    (actual ? "actual" : "") +
    '">' +
    img(focus) +
    '</div><div class="row keys">' +
    btn("prev", "上一屏", "box") +
    btn("next", "下一屏", "box") +
    btn("size", actual ? "放大" : "1 : 1", "box") +
    btn("send", sel === focus ? "掌机当前页" : "显示到掌机", "primary") +
    btn("back", "X 返回", "box") +
    '</div></section><section class="side"><div class="bar"><em>' +
    focus +
    " / " +
    esc(r.name) +
    "</em>" +
    btn("pin", home().includes(focus) ? "已在桌面" : "固定到桌面", "box") +
    "</div><h1>" +
    page.title +
    "</h1><p>" +
    esc(page.note) +
    '</p><div class="control">' +
    controls(focus) +
    '</div><div class="rule sub">选中标的 · ' +
    esc(r.provider) +
    " · " +
    r.points +
    " 个价格点 · " +
    states[r.state] +
    " " +
    (r.ts ? new Date(r.ts * 1000).toLocaleString() : "") +
    '<br>按住实体 G0，问「解释一下这一屏」。以掌机当前页为准。</div><div id="refs"></div><a href="/">打开完整控制台与语音记录 ↗</a></section></div><div class="mini">' +
    ids
      .filter((i) => i !== focus)
      .slice(0, 4)
      .map((id) => btn("open:" + id, img(id), "open tile"))
      .join("") +
    "</div>";
  for (const ref of page.refs) {
    if (!/^https:\/\//i.test(ref.link || "")) continue;
    let a = document.createElement("a");
    a.href = ref.link;
    a.textContent = ref.site + " · " + ref.title;
    a.target = "_blank";
    a.rel = "noreferrer";
    $("#refs").appendChild(a);
  }
}
function modal(t, html) {
  dialog.innerHTML =
    '<div class="bar"><h2>' +
    t +
    "</h2>" +
    btn("close", "关闭 ×") +
    "</div>" +
    html;
  if (!dialog.open) dialog.showModal();
}
function library(i = -1, pin = false) {
  replace = i;
  const ids = pin ? home() : Object.keys(data.pages);
  modal(
    pin ? "替换哪个桌面位置？" : i >= 0 ? "选择视图" : "终端指令",
    '<div class="lib">' +
      ids
        .map((k) =>
          btn(
            (pin ? "place:" : i >= 0 ? "use:" : "open:") + k,
            "<em>" + k + "</em>" + data.pages[k].title,
          ),
        )
        .join("") +
      "</div><p>输入自选代码或名称加指令，例如 00700 REL。也可直接输入 QQQ、US.SPY 等代码临时查价，确认后加入自选。</p>",
  );
}
async function action(a) {
  let [op, v] = a.split(":"),
    ids = list();
  try {
    if (op === "pad") {
      await api("hand", { key: v, shown: data.hand.checksum });
      focus = "";
      actual = false;
      return refresh(true);
    }
    if (op === "quiet") {
      await api("settings", { quiet: !data.hand.quiet });
      return refresh(true);
    }
    if (op === "local") {
      useModel = !useModel;
      return refresh(true);
    }
    if (op === "original") {
      oneToOne = !oneToOne;
      return refresh(true);
    }
    if (op === "ack") {
      await api("ack", { id: v });
      return refresh(true);
    }
    if (op === "confirm") {
      await api("confirm", { id: v });
      msg("已创建提醒");
      return refresh(true);
    }
    if (op === "toggle") {
      await api("toggle", { id: v });
      return refresh(true);
    }
    if (op === "delete") {
      return modal(
        "删除提醒？",
        "<p>已有记录会保留。</p>" + btn("remove:" + v, "确认删除", "box"),
      );
    }
    if (op === "remove") {
      await api("delete", { id: v });
      dialog.close();
      return refresh(true);
    }
    if (op === "draft") {
      const code = v || data.selected;
      const r = data.rows.find((r) => r.code === code);
      $("#q").value =
        code.toUpperCase() +
        " 涨到 " +
        (r?.last ? (r.last * 1.02).toFixed(2) : "") +
        " 提醒我";
      $("#q").focus();
      $("#q").select();
      return;
    }
    if (op === "agent") return askDesk("QQQ研究简报");
    if (op === "read") {
      await api("edge", { action: "read" });
      msg("掌机准备朗读，轻按 G0 可打断");
      return refresh(true);
    }
    if (op === "recall" || op === "unrecall") {
      await api("edge", { action: op === "recall" ? "recall" : "back" });
      msg(op === "recall" ? "掌机本地缓存 · 18 秒后返回" : "已结束回看");
      return refresh(true);
    }
    if (op === "narrate") {
      await api("radar", { id: v, play: true });
      msg("掌机准备播报，轻按 G0 可打断");
      return refresh(true);
    }
    if (op === "track" && data.visual?.preview && data.visual.code === v) {
      await api("add", { code: v });
      msg("已加入自选，正在更新行情");
      return action("open:QTE");
    }
    if (op === "inbox") return inbox();
    if (["story", "auto", "skip"].includes(op)) {
      const open = dialog.open;
      await api(
        "radar",
        op === "auto"
          ? { auto: !data.radar.auto }
          : { id: v, skip: op === "skip" },
      );
      await refresh(true);
      if (op === "story") {
        dialog.close();
        window.scrollTo(0, 0);
      } else if (open) inbox();
      return;
    }
    if (op === "again" && data.visual)
      return askDesk(
        (["RAD", "EDGE"].includes(data.visual.key)
          ? ""
          : data.visual.code.slice(2) + " ") + data.visual.next[+v],
      );
    if (op === "return") {
      await api("dismiss", {});
      briefToken = "";
      $("#brief").replaceChildren();
      return refresh(true);
    }
    if (op === "close") return dialog.close();
    if (op === "library") return library();
    if (op === "source")
      return modal(
        "只读数据源",
        data.rows
          .map(
            (r) =>
              "<p>" +
              esc(r.name) +
              " · " +
              esc(r.provider) +
              " · " +
              r.points +
              " 点 · " +
              states[r.state] +
              "<br><small>" +
              esc(
                r.error ||
                  (r.ts ? new Date(r.ts * 1000).toLocaleString() : "暂无数据"),
              ) +
              "</small></p>",
          )
          .join("") +
          "<p>报价选 OpenD 时，快照及价格提醒不自动换源。全球页独立向腾讯财经请求 sh000001、sz399001、hkHSI、us.IXIC、us.INX、us.DJI。日周 K 和区间量价（含五日）会发送所查标的代码，美股先核对挂牌后缀，例如 usQQQ → usQQQ.OQ。这些研究数据不触发价格提醒。</p><p>美港分时按报价来源查询，未返回时仅展示已采集快照。休市仅供复盘。财务仅取自 OpenD，利率取自美国财政部，新闻为相关标题。仅展示可获得的数据，不访问交易账户。未计算汇率。时间为浏览器本地时间。</p>",
      );
    if (op === "reset")
      return modal(
        "实体键位",
        "<p>B 研究 QQQ，N 同期对照，M 相关新闻，I 回看本地缓存，V 朗读，X 返回。掌机 1–6 为行情、全球、新闻、对话、提醒、情绪，W / S 切周期或翻页，A / D 切自选。/ 输入代码，回车确认。0 切回专业报价，7–9 为跨市场、量能、事件针。事件页 A / D 选针，Z 局部放大，X 返回。Q 静音，− / = 音量。按住 G0 提问，松开提交。</p><p>点桌面视图可同步到掌机。组合页只测算同市场自选的假设权重。</p>",
      );
    if (op === "pin")
      return home().includes(focus) ? msg("已在桌面") : library(-1, true);
    if (op === "swap") return library(+v);
    if (op === "use" || op === "place") {
      let l = home().slice(),
        to = op === "use" ? replace : l.indexOf(v),
        key = op === "use" ? v : focus,
        old = l.indexOf(key);
      if (old >= 0) l[old] = l[to];
      l[to] = key;
      await api("terminal", { layout: l });
      group = "我的桌面";
      focus = "";
    }
    if (op === "group") {
      group = v;
      focus = "";
    }
    if (op === "back") focus = "";
    if (op === "size") actual = !actual;
    if (op === "key") {
      await api("terminal", { key: v });
    }
    if (op === "select") {
      await api("select", { code: v });
      if (!focus) await api("hand", { key: "1" });
    }
    if (op === "prev" || op === "next") {
      if (!ids.includes(focus)) ids = Object.keys(data.pages);
      v =
        ids[
          (ids.indexOf(focus) + (op === "next" ? 1 : ids.length - 1)) %
            ids.length
        ];
      op = "open";
    }
    if (op === "open" || op === "send") {
      if (op === "open") {
        focus = v;
        actual = false;
      }
      await api("terminal", { page: focus });
    }
    dialog.close();
    await refresh(true);
    if (["open", "back", "group", "place"].includes(op)) window.scrollTo(0, 0);
  } catch (e) {
    msg(e.message);
  }
}
$(".cmd").onsubmit = async (e) => {
  e.preventDefault();
  let parts = $("#q")
      .value.trim()
      .toUpperCase()
      .replace(/^([A-Z]{2})\./, "$1")
      .split(/\s+/),
    sym = parts[0],
    k = parts.at(-1),
    r = data.rows.find((x) =>
      [x.name, x.code.toUpperCase(), x.code.slice(2).toUpperCase()].includes(
        sym,
      ),
    );
  let id =
    Object.keys(data.pages).find((i) => k === i || k === data.pages[i].title) ||
    {
      估值: "VAL",
      财报: "FIN",
      回撤: "DD",
      日程: "CAL",
      事件针: "EVT",
      热力图: "MAP",
    }[k];
  if (parts.length === 1 && r) id = "QTE";
  if (
    !Object.hasOwn(data.pages, id) ||
    parts.length > 2 ||
    (parts.length === 2 && !r)
  ) {
    const text = $("#q").value.trim();
    if (!text || text === "/") return library();
    $("#q").value = "";
    $("#q").blur();
    return askDesk(text);
  }
  if (r) await action("select:" + r.code);
  $("#q").value = "";
  $("#q").blur();
  action("open:" + id);
};
document.onclick = (e) => {
  let el = e.target.closest("[data-a]");
  if (el && data) action(el.dataset.a);
};
document.onchange = async (e) => {
  let k = e.target.dataset.opt;
  if (!k) return;
  try {
    await api("terminal", { [k]: Number(e.target.value) });
    await refresh(true);
  } catch (err) {
    msg(err.message);
  }
};
document.onkeydown = (e) => {
  if (
    !data ||
    e.repeat ||
    dialog.open ||
    e.metaKey ||
    e.ctrlKey ||
    e.altKey ||
    e.target.matches("input,select")
  )
    return;
  let k = e.key.toLowerCase();
  if (k === "/") {
    e.preventDefault();
    library();
  } else if (k === "x" || k === "escape")
    action($("#brief").textContent ? "return" : "back");
  else if (/^[1-6]$/.test(k)) action("open:" + list()[k - 1]);
  else if (focus && ["a", "d"].includes(k)) action(k === "a" ? "prev" : "next");
};
let useModel = true,
  oneToOne = false;
const hkTime = (t) =>
  new Date(t * 1000).toLocaleString("zh-CN", {
    timeZone: "Asia/Hong_Kong",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }) + " 港时";
function spark(r, color) {
  const a = r.trend || [];
  if (a.length < 2) return "<small>快照</small>";
  const times = r.minutes || [],
    low = Math.min(...a),
    span = Math.max(...a) - low,
    duration = times.at(-1) - times[0];
  const path = a.map((v, i) => {
    const x = duration ? (times[i] - times[0]) / duration : i / (a.length - 1);
    const y = span ? 24 - (22 * (v - low)) / span : 13;
    const start = !i || times[i] - times[i - 1] > 1;
    const pos = (1 + 70 * x).toFixed(1) + " " + y.toFixed(1);
    return (start ? "M" + pos + "h0" : "L" + pos);
  }).join(" ");
  return (
    '<svg viewBox="0 0 74 26" aria-hidden="true"><path fill="none" stroke="' +
    color +
    '" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" d="' +
    path +
    '"/></svg>'
  );
}
function cockpit(s) {
  const el = $("#cockpit"),
    h = s.hand;
  if (!h) return;
  const v = s.visual,
    connected = s.device.connected,
    display = h.overlay || (!v && h.enabled);
  const syncing = connected && display && s.device.shown !== h.checksum;
  const show = display
    ? "/api/lcd?v=" + h.checksum
    : v
      ? "/api/visual/" + v.id
      : "/api/frame/" + s.options.page + "?v=" + s.pages[s.options.page].image;
  const rows = s.rows
    .map((r) => {
      const color =
        (r.state === "demo" || r.state === "fresh") && r.change && !r.error
          ? r.change > 0 !== s.invert
            ? "#55deb2"
            : "#ff746b"
          : "#a6a8a9";
      return btn(
        "select:" + r.code,
        "<span>" +
          esc(r.name) +
          "<small>" +
          esc(r.code.slice(2)) +
          " · " +
          esc(states[r.state]) +
          "</small></span>" +
          spark(r, color) +
          "<strong>" +
          (r.last == null ? "—" : r.last.toFixed(2)) +
          '<small style="color:' +
          color +
          '">' +
          (r.change == null
            ? "—"
            : (r.change > 0 ? "+" : "") + r.change.toFixed(2) + "%") +
          "</small></strong>",
        "ticker " + (r.code === s.selected ? "picked" : ""),
      );
    })
    .join("");
  const rules = s.alerts
    .map(
      (r) =>
        '<div class="rule"><b>' +
        esc((r.code ? r.code.slice(2) + " " : "") + r.name) +
        "</b><div>" +
        btn("toggle:" + r.id, r.enabled ? "暂停" : "启用") +
        '<a href="/#rule-' +
        r.id +
        '">编辑</a>' +
        btn("delete:" + r.id, "删除") +
        "</div></div>",
    )
    .join("");
  const refs = (h.page === 3 && h.refs?.length ? h.refs : s.headlines)
    .filter((x) => /^https:\/\//i.test(x.link || ""))
    .map(
      (x) =>
        '<a class="headline" target="_blank" rel="noreferrer" href="' +
        esc(x.link) +
        '">' +
        esc(x.title) +
        " ↗<small>" +
        esc(x.site) +
        " · " +
        esc(hkTime(x.ts)) +
        "</small></a>",
    )
    .join("");
  const status = !connected
    ? "画面预览"
    : syncing
      ? "同步中"
      : s.device.shown === (display ? h.checksum : v?.checksum)
        ? "已显示"
        : "已连接";
  const research = s.pages[s.options.page];
  const row = s.rows.find((r) => r.code === s.selected);
  const coverage = display && h.page === 1 && h.period === "分时" && !h.overlay &&
    row?.minute_kind && row.points && h.note.includes("A/D")
    ? row.provider + " · " + row.minute_kind + " " + row.points + " 点" +
      (row.missing ? " · 缺 " + row.missing + " 分钟" : "") + "　"
    : "";
  const caption = display ? coverage + (coverage ? h.note.split(" · ").at(-1) : h.note) : v ? v.source : research.note;
  const content =
    '<div class="station"><div class="bar"><h2>自选行情 <small>' +
    s.rows.length +
    '</small></h2><a href="/#add">＋ 管理</a></div><div class="tickers">' +
    rows +
    '</div><div class="bar light-controls">' +
    btn("quiet", h.quiet ? "解除静音" : "免打扰", "box") +
    (s.model
      ? btn("local", useModel ? s.model : "规则问答", "box")
      : "<small>本地规则</small>") +
    "</div></div>" +
    '<div class="console"><div class="bar pages">' +
    h.names
      .map((n, i) =>
        btn(
          "pad:" + (i + 1),
          "<small>" + (i + 1) + "</small> " + n,
          display && h.page === i + 1 ? "active" : "",
        ),
      )
      .join("") +
    "</div>" +
    '<div class="screen ' +
    (oneToOne ? "native" : "") +
    '"><img alt="掌机画面" width="240" height="135" src="' +
    esc(show) +
    '"></div>' +
    '<div class="bar pad">' +
    btn("pad:a", "A ‹") +
    btn("pad:d", "D ›") +
    btn("pad:w", "W ↑") +
    btn("pad:s", "S ↓") +
    btn("pad:!", "回车 ↵") +
    btn("pad:x", "X 返回") +
    btn("original", oneToOne ? "放大" : "1:1") +
    "</div>" +
    '<div class="bar caption"><small>' +
    '<b>' +
    esc(status + (display || v ? "" : " · " + research.title)) +
    "</b>　" +
    esc(caption) +
    "</small>" +
    btn("reset", "键位") +
    "</div></div>" +
    '<div class="side"><div class="bar"><h2>提醒规则 <small>' +
    s.alerts.length +
    '</small></h2><a href="/#new" class="solid">＋ 新建</a></div>' +
    (s.notice
      ? '<div class="notice">' +
        esc(s.notice.title + " · " + s.notice.body) +
        btn("ack:" + s.notice.id, "已处理", "box") +
        "</div>"
      : "") +
    '<div class="rules">' +
    (rules || "<small>还没有监测条件</small>") +
    "</div>" +
    btn("draft:" + s.selected, "＋ 现价上浮 2% 时提醒", "preset") +
    '<div class="bar"><h2>相关报道</h2><small>近 24 小时</small></div><div class="news">' +
    (refs ||
      "<small>" +
        (s.source === "demo" ? "演示不混入真实资讯" : "暂无匹配的公开标题") +
        "</small>") +
    "</div></div>";
  if (content !== el._content || el._width !== el.clientWidth) {
    el._width = el.clientWidth;
    const scroll = [...el.querySelectorAll(".tickers,.rules,.news")].map(
      (x) => x.scrollTop,
    );
    const left = el.querySelector(".tickers")?.scrollLeft || 0;
    el.innerHTML = content;
    const list = el.querySelector(".tickers");
    const active = list.querySelector(".picked");
    list.scrollLeft = left;
    if (
      (el.dataset.code !== s.selected || !el.dataset.compact) &&
      active &&
      list.scrollWidth > list.clientWidth
    ) {
      list.scrollLeft +=
        active.getBoundingClientRect().left - list.getBoundingClientRect().left;
    }
    el.dataset.compact = list.scrollWidth > list.clientWidth ? "1" : "";
    el.dataset.code = s.selected;
    el._content = content;
    el.querySelectorAll(".tickers,.rules,.news").forEach(
      (x, i) => (x.scrollTop = scroll[i] || 0),
    );
  }
  el.hidden = !!focus || (!!v && !h.overlay);
}
refresh();
setInterval(() => {
  if (!document.hidden) refresh();
}, 2200);
