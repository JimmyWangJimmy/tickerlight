// Pure browser-side parser. Extra columns are never retained or exposed.
export function parseCSV(text, definitions) {
  const rows = new Map();
  let cols,
    source,
    previous = [],
    cell = "",
    quoted = false,
    after = false,
    skipped = 0,
    count = 0;
  function record() {
    const values = previous;
    previous = [];
    if (values.every((x) => !x)) return;
    if (!cols) {
      const names = values.map((v) => v.toLowerCase());
      const found = Object.values(definitions).filter((m) =>
        Object.values(m.required).every((k) => names.includes(k.toLowerCase())),
      );
      if (found.length !== 1)
        throw Error("需要唯一匹配的英文列名，请核对字段对照。");
      source = found[0].dataset;
      cols = Object.fromEntries(
        Object.entries(found[0].required).map(([key, name]) => {
          const i = names.indexOf(name.toLowerCase());
          if (names.lastIndexOf(name.toLowerCase()) !== i)
            throw Error("必需列的名称重复。");
          return [key, i];
        }),
      );
      return;
    }
    if (++count > 150000) throw Error("超过 15 万行，请缩小文件范围。");
    const raw = values[cols.code] || "",
      date = values[cols.date] || "",
      price = values[cols.close] || "";
    const d = date.match(/^(\d{4})([-/]?)(\d{2})\2(\d{2})$/),
      iso = d ? [d[1], d[3], d[4]].join("-") : "";
    const close = Number(price);
    if (
      !/^\d{6}$/.test(raw) ||
      !iso ||
      !Number.isFinite(Date.parse(iso)) ||
      new Date(iso).toISOString().slice(0, 10) !== iso ||
      !/^\d+(\.\d+)?$/.test(price) ||
      !(close > 0 && close < 1e10)
    ) {
      skipped++;
      return;
    }
    if (!rows.has(raw)) {
      if (rows.size >= 10000) throw Error("超过 1 万个代码，请缩小范围。");
      rows.set(raw, new Map());
    }
    const byDate = rows.get(raw);
    if (byDate.has(iso))
      throw Error("同一代码和日期存在多条记录，请核对后重新选择。");
    byDate.set(iso, close);
  }
  text = text.replace(/^\uFEFF/, "");
  for (let i = 0; i <= text.length; i++) {
    const ch = text[i] ?? "\n";
    if (quoted) {
      if (ch === '"') {
        if (text[i + 1] === '"') {
          cell += '"';
          i++;
        } else {
          quoted = false;
          after = true;
        }
      } else cell += ch;
    } else if (ch === "," || ch === "\n" || ch === "\r") {
      if (previous.length > 1024) throw Error("列数超过限制。");
      previous.push(cell.trim());
      cell = "";
      after = false;
      if (ch !== ",") {
        record();
        if (ch === "\r" && text[i + 1] === "\n") i++;
      }
    } else if (ch === '"' && !cell && !after) quoted = true;
    else if (ch === '"' || (after && !/\s/.test(ch)))
      throw Error("CSV 引号格式不正确。");
    else cell += ch;
  }
  if (quoted) throw Error("CSV 引号未闭合。");
  if (!rows.size)
    throw Error("没有有效日行情，检查六位代码、日期及正数收盘价。");
  return { source, rows, skipped, count: count - skipped };
}
export function describe(data, code, start, end) {
  if (!data?.rows.has(code) || !start || !end || start > end)
    throw Error("请检查日期范围。");
  const points = Array.from(data.rows.get(code))
    .filter(([date]) => date >= start && date <= end)
    .sort(([a], [b]) => a.localeCompare(b));
  if (points.length < 2) throw Error("该区间至少需要两个有效收盘日。");
  let high = 0,
    drawdown = 0,
    gaps = 0,
    highIndex = 0,
    peak = null,
    trough = null;
  for (const [i, [date, price]] of points.entries()) {
    if (price >= high) {
      high = price;
      highIndex = i;
    }
    if (price / high - 1 < drawdown) {
      drawdown = price / high - 1;
      peak = highIndex;
      trough = i;
    }
    if (i && Date.parse(date) - Date.parse(points[i - 1][0]) > 5 * 86400000)
      gaps++;
  }
  const recovery =
    trough === null
      ? null
      : (points.find(
          ([, price], i) => i > trough && price >= points[peak][1],
        )?.[0] ?? null);
  const episode =
    trough === null
      ? null
      : {
          peak: points[peak][0],
          trough: points[trough][0],
          recovered_on: recovery,
          calendar_days_from_peak:
            (Date.parse(recovery ?? points.at(-1)[0]) -
              Date.parse(points[peak][0])) /
            86400000,
        };
  return {
    drawdown_episode: episode,
    origin: data.synthetic ? "synthetic" : "local_file",
    schema: data.source,
    code,
    from: points[0][0],
    through: points.at(-1)[0],
    observations: points.length,
    price_change_pct: +(100 * (points.at(-1)[1] / points[0][1] - 1)).toFixed(4),
    max_drawdown_pct: +(100 * drawdown).toFixed(4),
    gaps_over_5_calendar_days: gaps,
    excluded_file_rows: data.skipped,
    method:
      "File close ratios. No dividend or split adjustments applied by TickerLight.",
  };
}
