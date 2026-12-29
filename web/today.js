"use strict";
// Desktop reader for the same immutable reports used by the handheld.
const today = (() => {
  let report,
    picked = "",
    token = 0,
    due = 0,
    locked = false,
    busy = false,
    mode = "",
    coords = [],
    point = null,
    chartKey = "";
  const cash = (v) => (v == null ? "—" : v.toFixed(2));
  const percent = (v) => (v == null ? "—" : signed(v) + "%");
  const action = (name, text, cls = "") =>
    '<button class="' +
    cls +
    '" data-study="' +
    esc(name) +
    '">' +
    esc(text) +
    "</button>";
  const tint = (n) => 'style="color:' + direction(n) + '"';
  const time = (s, full = false) => timeAt(s, report.subject.zone, full);
  function tick(s) {
    const key = s.source + ":" + s.rows.map((r) => r.code).join(":");
    if (mode !== key) {
      mode = key;
      locked = false;
      picked = "";
      due = 0;
      report = null;
      $("#day-thread").replaceChildren();
    }
    $("#day-source").textContent = sources[s.source] + " ⌄";
    $("#day-radar").textContent =
      "主动观察" + (s.radar.items.length ? " · " + s.radar.items.length : "");
    if (
      Date.now() > due &&
      !locked &&
      !busy &&
      !$("#day-query").value &&
      !$("#day-plot").matches(":hover,:focus") &&
      !dialog.open
    )
      load();
  }
  async function load(
    code = picked,
    id = null,
    task = "brief",
    refresh = false,
  ) {
    const seq = ++token;
    due = Date.now() + 15000;
    try {
      const r = await api("research", { code, id, task, refresh });
      if (seq !== token) return;
      if (report?.code !== r.code) {
        point = null;
        $("#day-thread").replaceChildren();
      }
      report = r;
      paint();
    } catch (e) {
      if (seq === token) {
        $("#day-date").textContent = "快照更新失败 · " + e.message;
        msg(e.message);
      }
    }
  }
  function paint() {
    const r = report,
      x = r.subject,
      s = r.series,
      b = r.comparison;
    const mark =
      (r.source === "demo" ? "演示回放" : "本机研究") +
      (locked ? " · 已固定" : "");
    $("#day-date").textContent =
      mark +
      "  /  " +
      (x.at
        ? time(x.at, true) +
          " " +
          ({ us: "美东", hk: "香港" }[r.code.slice(0, 2)] || "北京") +
          "时间"
        : x.status);
    update(
      "#day-list",
      r.queue
        .map(
          (a, i) =>
            '<button data-study="pick:' +
            a.code +
            '" aria-pressed="' +
            (a.code === r.code) +
            '"><small>' +
            String(i + 1).padStart(2, "0") +
            "</small><span>" +
            esc(a.name) +
            "<small>" +
            symbol(a.code) +
            "</small></span><b " +
            tint(a.change) +
            ">" +
            percent(a.change) +
            "<small>" +
            esc(a.status) +
            "</small></b></button>",
        )
        .join(""),
    );
    const signal = data.radar.items[0];
    const radar = signal
      ? '<button class="detected" data-a="inbox"><small>主动观察　↗</small>' +
        esc(signal.headline) +
        "<span>" +
        esc(signal.reason) +
        "</span></button>"
      : "";
    const valid = r.queue.filter((a) => a.eligible);
    const cover = valid.length + " / " + r.queue.length;
    update(
      "#day-activity",
      '<div class="bar"><h2>数据覆盖</h2><b>' +
        cover +
        '</b></div><div class="coverage">' +
        r.queue
          .map(
            (a) =>
              '<i class="' +
              (a.eligible ? "good" : "") +
              '" title="' +
              esc(a.name + " · " + a.status) +
              '"></i>',
          )
          .join("") +
        "</div><p>可研究 " +
        valid.length +
        " 只 · 待核对 " +
        (r.queue.length - valid.length) +
        " 只</p>" +
        action("monitor", "管理自选 ↗") +
        radar,
    );
    update(
      "#day-cover",
      '<div class="bar"><h2>' +
        esc(x.name) +
        " <small>" +
        symbol(x.code) +
        "</small></h2>" +
        action("quote", "看行情 ↗") +
        '</div><div class="figure"><strong ' +
        tint(x.change) +
        ">" +
        percent(x.change) +
        "</strong><b>" +
        cash(x.price) +
        "</b><small>" +
        esc(x.currency + " · " + x.status) +
        "</small><em>" +
        esc(r.title || "") +
        "</em></div>",
    );
    const claims = Object.fromEntries(r.claims.map((c) => [c.key, c]));
    update(
      "#day-chart-title",
      s
        ? '<div class="bar"><h3>短线动量 <small>滚动 5 分钟涨跌</small></h3><b ' +
            tint(s.pulse) +
            ">" +
            percent(s.pulse) +
            "</b></div>"
        : "",
    );
    draw();
    const metric = (a, title, val, color) =>
      '<button data-study="' +
      a +
      '"><small>' +
      title +
      "</small><b " +
      (color == null ? "" : tint(color)) +
      ">" +
      val +
      "</b></button>";
    update(
      "#day-metrics",
      s
        ? metric("proof:P", "距观测高点", percent(s.draw), s.draw) +
            metric(
              "proof:V",
              "均量比 · 5 / 20",
              s.ratio == null ? "—" : cash(s.ratio) + "×",
            ) +
            metric(
              "proof:B",
              b
                ? "比 " + esc(b.short) + " · " + b.minutes + " 分钟"
                : "缺同期对照",
              b ? signed(b.excess) + " pp" : "—",
              b?.excess,
            )
        : "",
    );
    const removeTags = (t) => esc(t.replace(/\s*\[[A-Z/]+\]/g, ""));
    update(
      "#day-verdict",
      "<div><b>反向核查</b><p>" +
        removeTags(r.counter) +
        "</p></div><div><b>下一步</b><p>" +
        esc(r.next) +
        "</p></div>",
    );
    const news = x.news
      .map(
        (e) =>
          '<a target="_blank" rel="noreferrer" href="' +
          esc(e.link) +
          '">' +
          esc(e.title) +
          " ↗<small>" +
          esc(
            e.site + " · " + time(e.ts, true) + (e.after ? " · 报价后" : ""),
          ) +
          "</small></a>",
      )
      .join("");
    const ruler = (n, name, span) =>
      "<div><span>" +
      esc(name) +
      '</span><i><b style="left:' +
      Math.min(50, 50 + (n / span) * 49) +
      "%;width:" +
      Math.abs((n / span) * 49) +
      "%;background:" +
      direction(n) +
      '"></b></i><b ' +
      tint(n) +
      ">" +
      percent(n) +
      "</b></div>";
    const limit = b ? Math.max(0.01, Math.abs(b.subject), Math.abs(b.base)) : 1;
    const duel = b
      ? '<section class="duel"><small>' +
        b.minutes +
        " 分钟同期收益 · " +
        time(b.start) +
        "–" +
        time(b.end) +
        "</small>" +
        ruler(b.subject, x.name, limit) +
        ruler(b.base, b.label, limit) +
        "</section>"
      : "";
    const evidence =
      '<div class="bar"><h2>研究依据</h2>' +
      action("proof", "查看全部 ↗") +
      '</div><p class="day-source">' +
      esc(
        x.provider +
          (x.kind && x.kind !== "演示" ? " · " + x.kind : "") +
          (s ? " · " + s.path.length + " 点" : ""),
      ) +
      "</p>";
    const proof = r.refused
      ? "<p>" + removeTags(r.headline) + "</p>"
      : ["Q", "M", "V", "B", "R", "F"]
          .filter((k) => claims[k])
          .map(
            (k) =>
              '<button class="fact" data-study="proof:' +
              k +
              '"><small>' +
              k +
              "</small><span>" +
              esc(claims[k].text) +
              "</span><i>›</i></button>",
          )
          .join("");
    update(
      "#day-facts",
      evidence +
        duel +
        proof +
        '<div class="day-gap">' +
        esc([...x.issues, ...(r.gaps || [])].join(" · ")) +
        '</div><div class="day-tools">' +
        action("track", "＋ 追踪价格", "solid") +
        action(
          "display",
          data.device.connected ? "送到掌机" : "预览掌机",
          "box",
        ) +
        '</div><div class="day-news"><h2>消息时间线</h2>' +
        (news ||
          "<p>" +
            (r.source === "demo"
              ? "演示行情不混入真实新闻"
              : esc(x.availability?.news || "无可用报价，暂不核对资讯")) +
            "</p>") +
        "</div>",
    );
    $("#day-query").placeholder =
      "追问" + x.name + "，比如「这个变化能持续吗」";
    const active = $("#day-list [aria-pressed=true]"),
      side = $("#day-list");
    if (active && side.scrollWidth > side.clientWidth) {
      const offset =
        active.getBoundingClientRect().left - side.getBoundingClientRect().left;
      if (offset < 0 || offset + active.offsetWidth > side.clientWidth)
        side.scrollLeft += offset;
    }
  }
  function draw() {
    if (!report || pane !== "today") return;
    const el = $("#day-plot"),
      w = el.clientWidth,
      h = el.clientHeight,
      rows = report.series?.path || [];
    if (!w) return;
    const key = [report.id, report.code, w, h, data.invert].join();
    if (key === chartKey) return;
    chartKey = key;
    coords = [];
    if (!rows.some((r) => r[1] != null)) {
      el.textContent = report.refused
        ? report.headline
        : "尚无连续 6 个分钟点，暂不显示动量。";
      return;
    }
    const max = Math.max(...rows.map((r) => Math.abs(r[1] || 0)), 0.01);
    const maxV = Math.max(...rows.map((r) => r[2] || 0), 1);
    const zero = (h - 64) / 2 + 10,
      right = w - 54;
    const timeIndex = rows.map((r) => Math.floor(r[0] / 60));
    // The server supplies trading-minute positions compressed only at lunch.
    const axis = report.series.axis || timeIndex;
    const dx = (right - 3) / Math.max(1, axis.at(-1) - axis[0] + 1);
    const label = (x, y, t, anchor = "end") =>
      '<text x="' +
      x +
      '" y="' +
      y +
      '" text-anchor="' +
      anchor +
      '">' +
      esc(t) +
      "</text>";
    let body = "";
    for (const v of [1, 0.5, 0, -0.5, -1]) {
      const y = zero - (zero - 12) * v;
      body +=
        '<path d="M0 ' +
        y +
        "H" +
        right +
        '" stroke="' +
        (v === 0 ? "#737679" : "#34363b") +
        '" stroke-dasharray="' +
        (v === 0 ? "" : "2 5") +
        '"/>';
      if (Number.isInteger(v))
        body += label(w - 1, y + 4, v === 0 ? "0" : percent(v * max));
    }
    const rect = (x, y, hh, col, alpha) =>
      '<rect x="' +
      (x - Math.min(6, dx * 0.37)) +
      '" y="' +
      y +
      '" width="' +
      Math.min(12, dx * 0.74) +
      '" height="' +
      hh +
      '" fill="' +
      col +
      '" opacity="' +
      alpha +
      '" />';
    const labels = w > 460 ? 6 : 4;
    let last = -60;
    rows.forEach(([t, p, v], i) => {
      const x = 2 + dx * (axis[i] - axis[0] + 0.5),
        size = ((zero - 12) * Math.abs(p || 0)) / max;
      coords.push(x);
      if (p != null)
        body += rect(
          x,
          zero - (p > 0 ? size : 0),
          Math.max(size, 1),
          direction(p),
          0.95,
        );
      if (v > 0) {
        const vh = (v / maxV) * 29;
        body += rect(x, h - 24 - vh, vh, "#a7b2c2", 0.75);
      }
      if (
        i === 0 ||
        i === rows.length - 1 ||
        (x - last >= (right - 12) / (labels - 1) && right - x > 52)
      ) {
        body += label(
          x,
          h - 4,
          time(t),
          !i ? "start" : i === rows.length - 1 ? "end" : "middle",
        );
        last = x;
      }
    });
    for (const ref of report.subject.news) {
      const i = timeIndex.indexOf(Math.floor(ref.ts / 60));
      if (i < 0 || ref.after) continue;
      const x = coords[i];
      body +=
        '<a target="_blank" rel="noreferrer" href="' +
        esc(ref.link) +
        '"><title>' +
        esc(ref.title) +
        '</title><path stroke="#ffb458" d="M' +
        x +
        " 9V" +
        (h - 24) +
        '" stroke-dasharray="3 4"/><circle fill="#ffb458" cx="' +
        x +
        '" cy="8" r="5"/></a>';
    }
    el.innerHTML =
      '<svg width="' +
      w +
      '" height="' +
      h +
      '">' +
      body +
      label(w - 1, h - 29, "成交量") +
      "</svg><i hidden></i><output hidden></output>";
    if (point != null) inspect(Math.min(rows.length - 1, point));
  }
  function inspect(i) {
    if (!coords.length) return;
    const [ts, v, vol, p] = report.series.path[i],
      el = $("#day-plot"),
      out = el.querySelector("output"),
      line = el.querySelector("i"),
      x = coords[i];
    point = i;
    line.hidden = out.hidden = false;
    line.style.left = x + "px";
    out.innerHTML =
      "<b>" +
      time(ts) +
      "</b><br>价格 " +
      cash(p) +
      "<br>5 分钟 " +
      percent(v) +
      "<br>成交量 " +
      (vol == null
        ? "—"
        : vol.toLocaleString("zh-CN") + " " + esc(report.subject.volume_unit));
    out.style.left =
      Math.max(
        0,
        Math.min(
          el.clientWidth - out.offsetWidth,
          x > el.clientWidth / 2 ? x - out.offsetWidth - 10 : x + 10,
        ),
      ) + "px";
  }
  function evidence(k) {
    const r = report,
      rows = r.claims.slice().sort((a, b) => (b.key === k) - (a.key === k));
    modal(
      "证据与口径",
      "<p>" +
        esc(
          r.subject.name +
            " · " +
            r.subject.zone +
            " · 截至 " +
            time(r.asof, true) +
            " · 快照 " +
            r.id.slice(0, 10),
        ) +
        "</p>" +
        rows
          .map(
            (c) =>
              '<div class="entry"><b>' +
              esc(c.key + "　" + c.label + " · " + c.text) +
              "</b><p>" +
              esc(c.method) +
              "</p><small>" +
              esc(
                c.provider +
                  " · " +
                  time(c.at, true) +
                  " · 取得 " +
                  time(c.received, true),
              ) +
              "</small></div>",
          )
          .join("") +
        "<p>" +
        esc([...r.subject.issues, ...(r.gaps || [])].join(" · ")) +
        '</p><p>仅供本机复算。原始快照含自选代码和授权行情，请勿公开。</p><a href="/api/observations/' +
        r.id +
        '" download="observations.json">保存研究快照 ↓</a>',
    );
  }
  async function ask(q) {
    if (!q.trim() || busy || !report) return;
    busy = true;
    locked = true;
    const seq = ++token;
    $("#day-thread").textContent = "正在核对证据…";
    try {
      const a = await api("research", {
        id: report.id,
        code: report.code,
        text: q,
        model: useModel,
      });
      if (seq !== token) return;
      if (a.delegate) {
        locked = false;
        $("#day-thread").replaceChildren();
        return await askDesk(a.delegate);
      }
      logAnswer(q, a);
      if (a.review) await load(a.code, a.review, a.lens);
      $("#day-thread").textContent =
        (a.steps?.length ? "Pi · 已复算　" : "") + q + "\n" + a.answer;
      $("#day-thread").scrollIntoView({ block: "nearest" });
    } catch (e) {
      $("#day-thread").textContent = e.message;
    } finally {
      busy = false;
    }
  }
  async function act(name) {
    const [op, k] = name.split(":");
    if (op === "refresh") {
      locked = false;
      $("#day-thread").replaceChildren();
      return load(picked, null, "brief", true);
    }
    if (op === "method")
      return modal(
        "如何排序",
        "<p>先看盘中，再看休市复盘。各组按日涨跌幅绝对值加两倍末 5 分钟涨跌幅绝对值排序。缺少短线数据时只用日涨跌幅。顺序反映变化幅度，不代表持仓贡献或未来收益。</p><p>滚动柱表示相隔 5 分钟的价格变化，灰柱为单分钟成交量。虚位表示未取得连续样本。相对强弱用同一市场、同一时段的共同分钟端点计算。</p>",
      );
    if (op === "monitor") return manage();
    if (op === "pick") {
      picked = k;
      locked = false;
      return load(k);
    }
    if (!report || busy) return;
    if (op === "proof") return evidence(k);
    if (op === "quote") {
      setPane("desk");
      return action("select:" + report.code);
    }
    if (op === "track") return ruleForm({ code: report.code });
    if (op === "display") {
      await api("research", {
        code: report.code,
        id: report.id,
        task: report.task,
        display: true,
      });
      await refresh(true);
      setPane("device");
      return;
    }
    if (["flow", "challenge", "verify"].includes(op))
      return ask(
        {
          flow: "量能支持吗？",
          challenge: "有什么反证？",
          verify: "下一步看什么？",
        }[op],
      );
  }
  function key(k) {
    if (busy) return;
    if (k === "enter") return $("#day-query").focus();
    if (!report) return;
    const a = report.queue,
      i = a.findIndex((x) => x.code === report.code);
    act("pick:" + a[(i + (k === "a" ? -1 : 1) + a.length) % a.length].code);
  }
  document.addEventListener("DOMContentLoaded", () => {
    const el = $("#day-plot");
    $("#today").onclick = (e) => {
      const t = e.target.closest("[data-study]");
      if (t && !busy) act(t.dataset.study).catch((e) => msg(e.message));
    };
    $("#day-form").onsubmit = (e) => {
      e.preventDefault();
      if (!busy) {
        ask($("#day-query").value);
        $("#day-query").value = "";
      }
    };
    new ResizeObserver(draw).observe(el);
    el.onpointermove = el.onpointerdown = (e) => {
      if (!coords.length) return;
      const x = e.clientX - el.getBoundingClientRect().left;
      inspect(
        coords.reduce(
          (a, b, i) => (Math.abs(b - x) < Math.abs(coords[a] - x) ? i : a),
          0,
        ),
      );
    };
    el.onpointerleave = () => {
      point = null;
      el.querySelectorAll("i,output").forEach((x) => (x.hidden = true));
    };
    el.onkeydown = (e) => {
      if (!coords.length || !e.key.startsWith("Arrow")) return;
      e.preventDefault();
      inspect(
        Math.min(
          coords.length - 1,
          Math.max(
            0,
            (point ?? coords.length - 1) + (e.key === "ArrowLeft" ? -1 : 1),
          ),
        ),
      );
    };
  });
  return { tick, key, load };
})();
