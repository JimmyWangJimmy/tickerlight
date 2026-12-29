import { parseCSV, describe } from "./local-data.mjs";
import definitions from "./mapping.mjs";
const el = (id) => document.getElementById(id),
  file = el("file"),
  status = el("status"),
  analysis = el("analysis"),
  choice = el("symbol"),
  start = el("from"),
  end = el("until"),
  permit = el("permit"),
  access = el("access");
let state = null,
  current = null,
  seq = 0,
  registered = false;
const registry = document.modelContext ?? navigator.modelContext;
const timeline = el("timeline");
function revoke() {
  permit.checked = false;
  access.textContent = registered
    ? "默认关闭。开启后，浏览器 Agent 可能将汇总发送给其模型服务。仅在许可范围内使用。"
    : "浏览器未启用 WebMCP，仍可在此页面分析。";
  permit.disabled = !registered || !current;
}
function reset() {
  seq++;
  state = null;
  current = null;
  revoke();
  file.value = "";
  analysis.hidden = true;
  timeline.replaceChildren();
  el("clear").hidden = true;
  choice.replaceChildren();
  el("summary").replaceChildren();
  start.value = "";
  end.value = "";
  status.textContent = "已清空。";
}
function update() {
  const view = el("summary");
  timeline.replaceChildren();
  view.replaceChildren();
  current = null;
  try {
    current = describe(state, choice.value, start.value, end.value);
    const items = [
      ["观测数", current.observations + " 日"],
      ["区间价格变动", current.price_change_pct + "%"],
      ["最大回撤", current.max_drawdown_pct + "%"],
      ["超过五天的间隔", current.gaps_over_5_calendar_days + " 处"],
    ];
    for (const [tag, v] of items) {
      const b = document.createElement("div"),
        n = document.createElement("strong");
      n.textContent = v;
      b.append(tag, n);
      view.append(b);
    }
    const episode = current.drawdown_episode;
    if (episode) {
      const days = episode.calendar_days_from_peak + " 个自然日";
      for (const [label, date] of [
        ["前高", episode.peak],
        ["最大回撤低点", episode.trough],
        [
          episode.recovered_on
            ? "回到前高 · 用时 " + days
            : "截至区间末仍未恢复 · 已过 " + days,
          episode.recovered_on ?? current.through,
        ],
      ]) {
        const item = document.createElement("div"),
          value = document.createElement("time");
        value.textContent = date;
        item.append(label, value);
        timeline.append(item);
      }
    } else timeline.textContent = "区间内未观察到回撤。";
  } catch (e) {
    view.textContent = e.message;
  }
  revoke();
}
function selectCode() {
  const dates = [...state.rows.get(choice.value).keys()].sort();
  start.value = dates[0];
  end.value = dates.at(-1);
  update();
}
function load(text, synthetic) {
  const data = parseCSV(text, definitions);
  state = { ...data, synthetic };
  for (const code of [...data.rows.keys()].sort())
    choice.add(new Option(code, code));
  status.textContent =
    (synthetic ? "合成示例，非真实行情" : "本地文件") +
    " · " +
    data.source +
    " 格式 · " +
    data.rows.size +
    " 个代码 · 有效 " +
    data.count +
    " 行 · 排除 " +
    data.skipped +
    " 行";
  analysis.hidden = false;
  el("clear").hidden = false;
  selectCode();
}
el("choose").onclick = () => file.click();
file.onchange = async () => {
  const f = file.files[0];
  reset();
  const request = seq;
  if (!f) return;
  if (f.size > 10485760) {
    status.textContent = "文件超过 10 MB，请缩小范围。";
    return;
  }
  try {
    const buffer = await f.arrayBuffer();
    if (seq !== request) return;
    let text;
    try {
      text = new TextDecoder("utf-8", { fatal: true }).decode(buffer);
    } catch {
      text = new TextDecoder("gb18030", { fatal: true }).decode(buffer);
    }
    load(text, false);
  } catch (e) {
    status.textContent =
      e instanceof TypeError ? "请另存为 UTF-8 CSV。" : e.message;
  }
};
el("sample").onclick = () => {
  reset();
  load(
    "Stkcd,Trddt,Clsprc\n000000,2025-01-02,100\n000000,2025-01-03,110\n000000,2025-01-06,99\n000000,2025-01-07,105",
    true,
  );
};
el("clear").onclick = reset;
choice.onchange = selectCode;
start.oninput = end.oninput = update;
permit.onchange = () => {
  if (!permit.checked) revoke();
  else
    access.textContent = "仅授权当前所选汇总。修改代码、日期或文件后自动关闭。";
};
window.addEventListener("pagehide", reset);
if (typeof registry?.registerTool === "function") {
  try {
    await registry.registerTool({
      name: "tickerlight_local_summary",
      description:
        "Read only the aggregate explicitly enabled on this tab. Never request raw files. Check synthetic vs local_file and provider schema.",
      inputSchema: {
        type: "object",
        properties: {},
        additionalProperties: false,
      },
      annotations: { readOnlyHint: true },
      execute(input) {
        if (
          !input ||
          typeof input !== "object" ||
          Array.isArray(input) ||
          Object.keys(input).length
        )
          return { error: "no_arguments_accepted" };
        if (!current || !permit.checked) return { error: "not_enabled" };
        return { ...current };
      },
    });
    registered = true;
  } catch {}
}
revoke();
