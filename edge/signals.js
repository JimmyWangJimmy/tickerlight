// Keep extraction separate from arithmetic: replay never reaches the providers.
const signalNames = new Set([
  "world_catalog",
  "compare_markets",
  ...Object.keys(industryDefs),
  "factor_profile",
  "factor_screen",
  "attention_trend",
  "developer_activity",
  "margin_activity",
  "hk_car_registrations",
]);
const articleNames = {
  usNVDA: "Nvidia",
  usAMD: "AMD",
  usAAPL: "Apple_Inc.",
  usTSLA: "Tesla,_Inc.",
  usMSFT: "Microsoft",
  usAMZN: "Amazon_(company)",
  usMETA: "Meta_Platforms",
  usGOOG: "Alphabet_Inc.",
  usGOOGL: "Alphabet_Inc.",
  usBABA: "Alibaba_Group",
  usTSM: "TSMC",
  usINTC: "Intel",
  usNFLX: "Netflix",
  usORCL: "Oracle_Corporation",
  usADBE: "Adobe_Inc.",
  usQCOM: "Qualcomm",
  usMU: "Micron_Technology",
  usCOIN: "Coinbase",
  usPLTR: "Palantir_Technologies",
  usBIDU: "Baidu",
  usJD: "JD.com",
  usPDD: "PDD_Holdings",
  hk00700: "Tencent",
  hk09988: "Alibaba_Group",
  hk01810: "Xiaomi",
  hk03690: "Meituan",
  hk01211: "BYD_Company",
  hk09618: "JD.com",
  hk09888: "Baidu",
  hk00005: "HSBC",
  hk00388: "Hong_Kong_Exchanges_and_Clearing",
  sh600519: "Kweichow_Moutai",
  sz300750: "CATL",
  sz002594: "BYD_Company",
  sh601318: "Ping_An_Insurance",
  hk02318: "Ping_An_Insurance",
  sh600036: "China_Merchants_Bank",
  sh601398: "Industrial_and_Commercial_Bank_of_China",
  sh601857: "PetroChina",
  sh600104: "SAIC_Motor",
  sh601899: "Zijin_Mining",
};
const sum = (xs) => xs.reduce((a, b) => a + b, 0);
const mean = (xs) => sum(xs) / xs.length;
const rounded = (x) => (Number.isFinite(x) ? Number(x.toFixed(4)) : null);
const returns = (prices) => prices.slice(1).map((p, i) => p / prices[i] - 1);
function cov(a, b) {
  const x = mean(a),
    y = mean(b);
  return sum(a.map((v, i) => (v - x) * (b[i] - y))) / (a.length - 1);
}
const factorMethods = {
  return_nd_pct:
    "100 × (last close / close n observations earlier − 1), n = 5, 20, 60",
  volatility_20d_pct:
    "Sample standard deviation of 20 simple returns × sqrt(252) × 100",
  max_drawdown_60d_pct:
    "Minimum 100 × (close / running peak − 1) over 61 prices",
  volume_ratio_5_20:
    "Mean volume of last 5 observations / mean of preceding 20",
  distance_sma20_pct: "100 × (last close / mean of last 20 closes − 1)",
  beta_60d:
    "Sample covariance with benchmark / benchmark variance, 60 simple returns",
  correlation_60d: "Pearson correlation, 60 aligned simple returns",
  excess_20d_pp:
    "20-observation subject return minus benchmark return, percentage points",
  ranking:
    "Competition rank within submitted basket, descending except volatility. No market percentile.",
};
function factorMetrics({ code, prices, volume }) {
  const ret = returns(prices).slice(-20),
    last = prices.at(-1);
  let peak = 0,
    drawdown = 0;
  for (const price of prices) {
    peak = Math.max(peak, price);
    drawdown = Math.min(drawdown, pct(price, peak));
  }
  const baseline = mean(volume.slice(-25, -5));
  return {
    code,
    return_5d_pct: pct(last, prices.at(-6)),
    return_20d_pct: pct(last, prices.at(-21)),
    return_60d_pct: pct(last, prices[0]),
    volatility_20d_pct: rounded(100 * Math.sqrt(252 * cov(ret, ret))),
    max_drawdown_60d_pct: drawdown,
    volume_ratio_5_20: baseline
      ? rounded(mean(volume.slice(-5)) / baseline)
      : null,
    distance_sma20_pct: pct(last, mean(prices.slice(-20))),
    rank: null,
  };
}
function factorData(e) {
  const { source, source_urls, adjustment, dates, inputs, metric } = e;
  const rows = inputs.map(factorMetrics);
  let beta_60d = null,
    correlation_60d = null,
    excess_20d_pp = null,
    benchmark = null;
  if (metric) {
    const sign = metric === "volatility_20d_pct" ? 1 : -1;
    rows.sort((a, b) =>
      a[metric] === null
        ? Number(b[metric] !== null)
        : b[metric] === null
          ? -1
          : sign * (a[metric] - b[metric]),
    );
    for (const [i, row] of rows.entries())
      if (row[metric] !== null)
        row.rank =
          i && rows[i - 1][metric] === row[metric] ? rows[i - 1].rank : i + 1;
  } else if (inputs.length === 2) {
    benchmark = rows[1].code;
    const [a, b] = inputs.map((x) => returns(x.prices)),
      va = cov(a, a),
      vb = cov(b, b),
      ab = cov(a, b);
    beta_60d = vb > 1e-18 ? rounded(ab / vb) : null;
    correlation_60d =
      va > 1e-18 && vb > 1e-18 ? rounded(ab / Math.sqrt(va * vb)) : null;
    excess_20d_pp = rounded(rows[0].return_20d_pct - rows[1].return_20d_pct);
  }
  return {
    source,
    source_urls,
    methodology: factorMethods,
    adjustment,
    dates,
    start: dates[0],
    through: dates.at(-1),
    observations: dates.length,
    rows,
    metric,
    benchmark,
    beta_60d,
    correlation_60d,
    excess_20d_pp,
  };
}
async function factorInput(name, codes, metric, ts) {
  const today = day(ts + offset(codes[0], day(ts)) * 3600);
  // Retry the whole basket on one provider rather than splicing price histories.
  for (const provider of [yahooBars, tencentBars]) {
    try {
      const feeds = await Promise.all(
        codes.map((c) => provider(c, "day", 100)),
      );
      const { source, adjustment } = feeds[0];
      if (feeds.some((f) => f.source !== source || f.adjustment !== adjustment))
        continue;
      const windows = feeds.map((f) =>
        f.rows.filter((r) => r[0] < today).slice(-61),
      );
      const dates = windows[0].map((r) => r[0]);
      if (
        dates.length !== 61 ||
        windows.some(
          (w) => w.length !== 61 || w.some((r, i) => r[0] !== dates[i]),
        )
      )
        continue;
      if (
        dates.some(
          (d, i) =>
            day(Date.parse(d) / 1000) !== d ||
            (i && Date.parse(d) - Date.parse(dates[i - 1]) > 14 * 864e5),
        )
      )
        continue;
      const inputs = windows.map((w, i) => ({
        code: security(codes[i]).code,
        prices: w.map((r) => r[4]),
        volume: w.slice(-25).map((r) => r[5]),
      }));
      return {
        name,
        inputs,
        dates,
        source,
        source_urls: feeds.map((f) => f.url),
        adjustment,
        metric: metric || null,
      };
    } catch {}
  }
  return null;
}
function trendData(e) {
  const { source, source_urls, entity, code, days, series, unit } = e;
  const values = new Map(series);
  function week(dates) {
    return dates.every((d) => values.has(d))
      ? sum(dates.map((d) => values.get(d)))
      : null;
  }
  const last_7d = week(days.slice(-7)),
    prior_7d = week(days.slice(-14, -7));
  return {
    entity,
    code,
    source,
    source_urls,
    unit,
    through: series.at(-1)[0],
    series,
    last_7d,
    prior_7d,
    change_pct: prior_7d && last_7d !== null ? pct(last_7d, prior_7d) : null,
    missing_dates: days.filter((d) => !values.has(d)),
    methodology: {
      window:
        "28 UTC dates ending two days before retrieval; missing dates are not zero",
      change_pct:
        "Last 7-day total vs preceding 7-day total. Both must be complete and prior must be positive.",
      interpretation:
        e.name === "attention_trend"
          ? "English Wikipedia article views classified as user. Not unique people, sentiment or sales."
          : "npm downloads can include automated builds. Not unique users or revenue.",
    },
  };
}
async function trendInput(name, c, pkg, ts) {
  const wiki = name === "attention_trend",
    entity = wiki ? articleNames[c] : pkg;
  const days = Array.from({ length: 28 }, (_, i) => day(ts - (29 - i) * 86400));
  const compact = (d) => d.replaceAll("-", "");
  const url = wiki
    ? "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user/" +
      encodeURIComponent(entity) +
      "/daily/" +
      compact(days[0]) +
      "/" +
      compact(days.at(-1))
    : "https://api.npmjs.org/downloads/range/" +
      days[0] +
      ":" +
      days.at(-1) +
      "/" +
      encodeURIComponent(entity);
  const json = await readFeed(url);
  if (!wiki && json.package !== entity) throw Error("package");
  const table = new Map();
  for (const row of wiki ? json.items : json.downloads) {
    if (
      wiki &&
      (row.article !== entity ||
        row.project !== "en.wikipedia" ||
        row.agent !== "user" ||
        row.access !== "all-access" ||
        row.granularity !== "daily")
    )
      throw Error("article");
    const date = wiki
      ? row.timestamp.replace(/^(\d{4})(\d\d)(\d\d)00$/, "$1-$2-$3")
      : row.day;
    if (!days.includes(date)) continue;
    const value = wiki ? row.views : row.downloads;
    if (table.has(date)) throw Error("duplicate observation");
    if (Number.isSafeInteger(value) && value >= 0) table.set(date, value);
  }
  if (!table.size) return null;
  return {
    name,
    days,
    series: days.filter((d) => table.has(d)).map((d) => [d, table.get(d)]),
    entity,
    code: wiki ? security(c).code : null,
    source: wiki ? "Wikimedia Analytics" : "npm Registry",
    source_urls: [url],
    unit: wiki ? "views" : "downloads",
  };
}
async function marginInput(c, ts) {
  const params = new URLSearchParams({
    reportName: "RPTA_WEB_RZRQ_GGMX",
    columns: "ALL",
    pageSize: "21",
    filter: '(SCODE="' + c.slice(2) + '")',
    sortTypes: "-1",
    sortColumns: "DATE",
    source: "WEB",
    client: "WEB",
  });
  const url = "https://datacenter-web.eastmoney.com/api/data/v1/get?" + params;
  const data = (await readFeed(url)).result.data;
  const today = day(ts + 8 * 3600),
    rows = [];
  for (const r of data) {
    const d = r.DATE.slice(0, 10);
    if (d >= today) continue;
    if (
      r.SCODE !== c.slice(2) ||
      !r.MARKET.includes(c.startsWith("sh") ? "沪" : "深") ||
      day(Date.parse(d) / 1000) !== d ||
      (rows.length && d >= rows.at(-1)[0])
    )
      throw Error("margin identity");
    const balance = finite(r.RZYE),
      buy = finite(r.RZMRE),
      repay = finite(r.RZCHE);
    if (balance === null || balance < 0) throw Error("margin balance");
    const net = buy !== null && repay !== null ? buy - repay : null;
    rows.push([d, balance, buy, repay, net, finite(r.RQYE), finite(r.RQMCL)]);
  }
  if (!rows.length) return null;
  return {
    name: "margin_activity",
    code: security(c).code,
    rows: rows.reverse(),
    source: "东方财富 · 融资融券",
    source_urls: [url],
  };
}
function marginData({ code, rows, source, source_urls }) {
  const net = rows.slice(-5).map((r) => r[4]);
  return {
    code,
    source,
    source_urls,
    through: rows.at(-1)[0],
    unit: "CNY except short_sell_shares",
    columns: [
      "date",
      "financing_balance",
      "buys",
      "repayments",
      "net",
      "lending_balance",
      "short_sell_shares",
    ],
    rows,
    net_5d: net.length === 5 && net.every(Number.isFinite) ? sum(net) : null,
    balance_change_5d_pct:
      rows.length >= 6 && rows.at(-6)[1] > 0
        ? pct(rows.at(-1)[1], rows.at(-6)[1])
        : null,
    methodology: {
      net_5d:
        "Sum of financing purchases less repayments over the latest five reported dates (CNY). Not total capital flow.",
      balance_change_5d_pct:
        "Change in financing balance over five reported intervals. Lending volume is in shares.",
    },
  };
}
function computeSignal(e) {
  if (e.name === "compare_markets") return worldCompare(e);
  if (Object.hasOwn(industryDefs, e.name)) return monthlyReport(e);
  if (e.name === "hk_car_registrations") return carReport(e);
  if (e.name.startsWith("factor_")) return factorData(e);
  if (e.name === "margin_activity") return marginData(e);
  return trendData(e);
}
async function signalResult(name, a, db, owner) {
  const ts = now(),
    warnings = [];
  const raw = a.codes || [a.code, a.benchmark].filter((v) => v !== undefined);
  const matches = raw.map(symbols);
  if (matches.some((m) => m.length !== 1))
    return result(null, "Use one explicit exchange code per listing");
  const codes = matches.map((m) => m[0]),
    c = codes[0];
  let e;
  if (name === "compare_markets") {
    if (!Object.hasOwn(worldIndex.catalog, a.metric))
      return result(null, "Unknown series. See world_catalog.");
    const edition = await worldLoad(db, a.metric);
    if (!a.markets) a.markets = defaultsFor(a.metric, edition.data);
    if (
      edition.data.labels &&
      a.markets.some((c) => !Object.hasOwn(edition.data.rows, c))
    )
      return result(
        null,
        "Unknown company or benchmark. Use search or world_catalog.",
      );
    const issue = worldIssue(a);
    if (issue) return result(null, issue);
    const { checked, periods, rows } = edition.data;
    if (a.through && !periods.includes(a.through))
      return result(
        null,
        "Available periods " + periods[0] + " to " + periods.at(-1),
      );
    e = {
      name,
      ...a,
      checked,
      labels: Object.fromEntries(
        a.markets.map((c) => [c, edition.data.labels?.[c] || c]),
      ),
      times: periods,
      delivery: edition.delivery,
      rows: Object.fromEntries(a.markets.map((c) => [c, rows[c] || []])),
      indicator: worldMetric(a.metric),
    };
  } else if (Object.hasOwn(industryDefs, name)) {
    const d = industryDefs[name],
      edition = await monthlyEdition(db),
      set = edition.data[d.key],
      dates = Object.keys(set.rows);
    if (a.through && !dates.includes(a.through))
      return result(
        null,
        "Available months " + dates[0] + " to " + dates.at(-1),
      );
    e = {
      name,
      metric: a.metric,
      through: a.through || dates.at(-1),
      months: a.months,
      delivery: edition.delivery[d.key],
      set,
    };
  } else if (name.startsWith("factor_")) {
    if (
      new Set(codes).size !== codes.length ||
      codes.some((x) => security(x).timezone !== security(c).timezone)
    )
      return result(null, "Choose distinct listings from one market");
    e = await factorInput(name, codes, a.metric, ts);
    if (!e)
      return result(
        null,
        "Need 61 matching prior dates on one price basis. Check availability, IPOs and suspensions.",
      );
    if (e.inputs.some((x) => returns(x.prices).some((r) => Math.abs(r) > 0.4)))
      warnings.push(
        "Large return. Check corporate actions, splits and price adjustment.",
      );
    if (
      e.dates.some(
        (d, i) => i && Date.parse(d) - Date.parse(e.dates[i - 1]) > 5 * 864e5,
      )
    )
      warnings.push(
        "Long calendar gap. Returns use observed dates, not interpolated sessions.",
      );
  } else if (name === "hk_car_registrations") {
    e = carInput(carTable, a.make.trim().toUpperCase(), a.fuel);
    if (!e)
      return result(
        null,
        "Unknown make. Use the official make label, for example BYD, TESLA or ALL.",
      );
  } else if (name === "margin_activity") {
    if (!/^(sh6|sz[03])/.test(c))
      return result(null, "Mainland exchange equities only");
    e = await marginInput(c, ts);
  } else {
    if (name === "attention_trend" && !Object.hasOwn(articleNames, c))
      return result(
        null,
        "No verified company article mapping for this listing",
      );
    e = await trendInput(name, c, a.package, ts);
  }
  if (!e) return result(null, "No observations from provider");
  const data = computeSignal(e);
  if (name === "compare_markets") {
    if (data.delivery !== "published")
      warnings.push(
        "Using " + data.delivery + " edition checked " + data.checked,
      );
    if (ts - Date.parse(data.checked) / 1000 > 3 * 86400)
      warnings.push("Source checks are over three days old.");
    if (!data.latest_common)
      warnings.push("No period covers all requested markets in this window.");
    if (data.missing_markets.length)
      warnings.push("No observations for " + data.missing_markets.join(", "));
    if (Object.values(data.values).some((v) => v.includes(null)))
      warnings.push("Missing values remain null.");
    if (data.periods.length < a.periods)
      warnings.push("Requested window starts before first observation.");
  } else if (Object.hasOwn(industryDefs, name)) {
    warnings.push(...monthlyWarnings(data));
    if (data.months.length < a.months)
      warnings.push("Requested window starts before first observation.");
  } else if (name === "hk_car_registrations") {
    if (data.months.some((x) => x.registrations === null))
      warnings.push("Make absent in one or more months. No zero imputation.");
    if (ts - Date.parse(data.through + "-01") / 1000 > 120 * 86400)
      warnings.push(
        "Monthly edition is over 120 days old. Check source for updates.",
      );
  } else if (ts - Date.parse(data.through) / 1000 > 7 * 86400)
    warnings.push("Last observation is over seven days old.");
  if (data.missing_dates?.length)
    warnings.push(
      "Incomplete daily series. Missing observations are not zero.",
    );
  if (data.series && data.change_pct === null)
    warnings.push("Incomplete comparison or zero prior total.");
  if (data.benchmark && data.correlation_60d === null)
    warnings.push("Insufficient return variation.");
  if (
    name.startsWith("factor_") &&
    data.rows.some((row) => row.volume_ratio_5_20 === null)
  )
    warnings.push("Zero baseline volume. Volume ratio unavailable.");
  if (
    name === "margin_activity" &&
    (data.net_5d === null || data.balance_change_5d_pct === null)
  )
    warnings.push("Incomplete financing window.");
  const id = token();
  try {
    await save(
      db,
      await digest([owner, id]),
      { signal: e, hash: await digest([e, data]), ts, warnings },
      600,
    );
  } catch {
    return result(
      data,
      "Replay unavailable",
      [...warnings, "Could not persist snapshot"],
      null,
      ts,
    );
  }
  return result(data, name + " · " + data.through, warnings, id, ts);
}
