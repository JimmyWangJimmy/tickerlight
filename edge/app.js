"use strict";
const $ = (q) => document.querySelector(q),
  all = (q) => document.querySelectorAll(q);
const endpoint = location.origin + "/api/mcp";
const prompts = [
  "比较 QQQ 和 SPY 最近 30 分钟的表现，找出能推翻结论的证据。",
  "腾讯控股最近的财报有哪些变化？结合公告，列出还需要核实的问题。",
  "比较贵州茅台和五粮液的日线走势，标出数据缺口和复权口径。",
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
    if (location.hash === "#keys") $("#keys").scrollIntoView();
  })
  .catch(() => {
    $(".account").textContent = "重新登录";
  });
