const hkOwner =
  "Hong Kong SAR Government, via DATA.GOV.HK. Data and copies remain the intellectual property of the Government and relevant organisations. TickerLight calculations.";
const hkTerms = "https://data.gov.hk/en/terms-and-conditions";
const csdInfo = (id) => [
  "https://www.censtatd.gov.hk/en/web_table.html?id=" + id,
  hkTerms,
];
const industryDefs = {
  hk_merchandise_trade: {
    key: "trade",
    name: "进出口贸易",
    region: "HK",
    unit: "HKD million",
    label: "百万港元",
    metrics: {
      exports: "出口",
      imports: "进口",
      total: "进出口总额",
      balance: "贸易差额",
    },
    source: "C&SD 410-50001 · " + hkOwner,
    urls: csdInfo("410-50001"),
    note: "香港报关统计，出口按离岸价、进口按到岸价。差额为出口减进口，以金额变化比较。",
  },
  hk_container_throughput: {
    key: "port",
    name: "港口吞吐量",
    region: "HK",
    unit: "thousand TEU",
    label: "千标箱",
    metrics: { total: "全港", kwai_tsing: "葵青码头", other: "其他码头" },
    source: "Transport and Logistics Bureau · " + hkOwner,
    urls: [
      "https://data.gov.hk/en-data/dataset/hk-tlb-tlb-mpb/resource/342f3752-d2d0-41f2-9083-c924f9915777",
      hkTerms,
    ],
    note: "香港港口集装箱吞吐量。按已公布的千标箱计算，增速可能与未取整的原表略有差异。",
  },
  hk_electricity_consumption: {
    key: "power",
    name: "电力消耗",
    region: "HK",
    unit: "GWh",
    label: "吉瓦时",
    metrics: {
      total: "本地用电",
      industrial: "工业",
      commercial: "商业",
      domestic: "住宅",
      street: "街道照明",
    },
    source: "C&SD 915-91201 · " + hkOwner,
    urls: csdInfo("915-91201"),
    note: "香港本地耗电量，原表太焦耳除以 3.6 换算为吉瓦时。剔除燃气和外送电力。",
  },
  jp_semiconductor_shipments: {
    key: "chips",
    name: "半导体出货",
    region: "JP",
    unit: "thousand units",
    label: "千个",
    metrics: {
      mos: "MOS 集成电路",
      mcu: "微控制器",
      memory: "存储器",
      linear: "标准线性电路",
    },
    source:
      "METI Japan, Current Survey of Production 2360 via e-Stat. Edited and aggregated by TickerLight.",
    urls: [
      "https://www.e-stat.go.jp/stat-search/files?kikan=00550&layout=dataset&toukei=00550200&tstat=000001022932",
      "https://www.e-stat.go.jp/en/terms-of-use",
    ],
    note: "日本经产省表 2360，销售数量加其他出货数量。微控制器和存储器包含在 MOS 中，不能重复相加。仅覆盖所选日本品类。",
  },
};
function validMonthly(def, set) {
  if (
    !set ||
    !set.rows ||
    !Array.isArray(set.files) ||
    set.files.length > 4 ||
    set.files.some((v) => !/^\d{12}$/.test(v)) ||
    !/^20\d\d-\d\d-\d\dT\d\d:\d\d:\d\dZ$/.test(set.checked) ||
    !Number.isFinite(Date.parse(set.checked)) ||
    Date.parse(set.checked) > Date.now() + 300000
  )
    return false;
  const rows = Object.entries(set.rows);
  if (rows.length < 13 || rows.length > 36) return false;
  let last = null;
  for (const [m, v] of rows) {
    if (
      !/^20\d\d-(0[1-9]|1[012])$/.test(m) ||
      !v ||
      m > set.checked.slice(0, 7)
    )
      return false;
    const k = Number(m.slice(0, 4)) * 12 + Number(m.slice(-2));
    if (last !== null && last + 1 !== k) return false;
    last = k;
    const fields = Object.keys(def.metrics);
    if (def.key === "chips") {
      for (const key of Object.keys(def.metrics)) {
        if (v[key] !== v[key + "_sales"] + v[key + "_other"]) return false;
        fields.push(key + "_sales", key + "_other");
      }
    }
    if (
      Object.keys(v).length !== fields.length ||
      fields.some(
        (f) =>
          !Number.isFinite(v[f]) ||
          Math.abs(v[f]) > 1e12 ||
          (v[f] < 0 && f !== "balance"),
      )
    )
      return false;
    if (
      def.key === "trade" &&
      (Math.abs(v.imports + v.exports - v.total) > 2 ||
        Math.abs(v.exports - v.imports - v.balance) > 2)
    )
      return false;
    if (def.key === "port" && Math.abs(v.kwai_tsing + v.other - v.total) > 2)
      return false;
    if (
      def.key === "power" &&
      Math.abs(v.domestic + v.industrial + v.commercial + v.street - v.total) >
        1
    )
      return false;
  }
  return true;
}
const monthlyURL =
  "https://raw.githubusercontent.com/JimmyWangJimmy/tickerlight/industry-data/monthly.json";
let monthlyPending;
async function monthlyEdition(db) {
  if (monthlyPending) return monthlyPending;
  try {
    monthlyPending = loadMonthly(db);
    return await monthlyPending;
  } finally {
    monthlyPending = null;
  }
}
async function loadMonthly(db) {
  const key = "tickerlight:monthly:1";
  const cache = await get(db, key).catch(() => null);
  if (cache?.retry > now()) return cache;
  const next = { data: {}, delivery: {}, retry: now() + 3600 };
  let incoming;
  try {
    const res = await fetch(monthlyURL, {
      signal: AbortSignal.timeout(5200),
      redirect: "error",
    });
    if (res.ok) {
      const body = await res.text();
      if (body.length < 90000) incoming = JSON.parse(body);
    }
  } catch {}
  for (const d of Object.values(industryDefs)) {
    const k = d.key,
      old = cache?.data?.[k] || initialIndustry[k],
      candidate = incoming?.[k];
    const use =
      validMonthly(d, candidate) &&
      candidate.checked >= old.checked &&
      Object.keys(candidate.rows).at(-1) >= Object.keys(old.rows).at(-1);
    next.data[k] = use ? candidate : old;
    next.delivery[k] = use
      ? candidate.retained
        ? "retained"
        : "scheduled"
      : cache
        ? "cached"
        : "bundled";
    if (!use) next.retry = now() + 300;
  }
  await save(db, key, next, 365 * 86400).catch(() => {});
  return next;
}
function monthlyReport(e) {
  const { name, metric, set, delivery, through, months } = e;
  const def = industryDefs[name],
    dates = Object.keys(set.rows),
    end = dates.indexOf(through);
  if (end < 0) return null;
  const round = (x) => +x.toFixed(5);
  const points = dates
    .slice(Math.max(0, end - months + 1), end + 1)
    .map((month) => {
      const idx = dates.indexOf(month),
        v = set.rows[month],
        value = v[metric];
      const prev = (n) => set.rows[dates[idx - n]]?.[metric] ?? null;
      const pct = (n) =>
        metric === "balance" || !prev(n)
          ? null
          : round((value / prev(n) - 1) * 100);
      return {
        month,
        value,
        previous_year: prev(12),
        mom_pct: pct(1),
        yoy_pct: pct(12),
        yoy_change: prev(12) === null ? null : round(value - prev(12)),
        components:
          def.key === "chips"
            ? {
                sales: v[metric + "_sales"],
                other_shipments: v[metric + "_other"],
              }
            : v,
      };
    });
  return {
    region: def.region,
    unit: def.unit,
    metric,
    through,
    checked: set.checked,
    latest_available: dates.at(-1),
    delivery,
    source: def.source,
    source_urls: [
      ...def.urls,
      ...set.files.map(
        (f) =>
          "https://www.e-stat.go.jp/stat-search/file-download?fileKind=0&statInfId=" +
          f,
      ),
    ],
    months: points,
    methodology: {
      scope: def.note,
      comparison:
        "Calendar months, unadjusted. Missing or zero comparison bases yield null growth. Balance uses absolute change. Latest revised values, not point-in-time vintages.",
      freshness:
        "checked is the last successful upstream check in UTC. through is the last included observation.",
    },
  };
}
function monthlyWarnings(d) {
  const w = [];
  if (d.delivery !== "scheduled")
    w.push("Using last validated copy. Check source date.");
  if (Date.now() - Date.parse(d.checked) > 72 * 3600000)
    w.push("Source check is over 72 hours old.");
  if (Date.now() - Date.parse(d.latest_available + "-01") > 120 * 86400000)
    w.push("Latest observation month is over 120 days old.");
  return w;
}
async function industryPage(db) {
  const edition = await monthlyEdition(db),
    views = [];
  for (const [name, d] of Object.entries(industryDefs)) {
    const set = edition.data[d.key],
      delivery = edition.delivery[d.key];
    const reports = Object.keys(d.metrics).map((metric) =>
      monthlyReport({
        name,
        set,
        metric,
        months: 24,
        through: Object.keys(set.rows).at(-1),
        delivery,
      }),
    );
    views.push({
      name,
      title: d.name,
      metrics: d.metrics,
      label: d.label,
      reports,
      warnings: monthlyWarnings(reports[0]),
    });
  }
  return Response.json(views, {
    headers: { ...noStore, "Cache-Control": "public, max-age=120" },
  });
}
