const now = () => Math.floor(Date.now() / 1000);
const pct = (p, q) => +(100 * (p / q - 1)).toFixed(4);
const day = (t) => new Date(t * 1000).toISOString().slice(0, 10);
const names = {
  usQQQ: "纳指100ETF",
  usSPY: "SPY",
  usNVDA: "英伟达",
  usTSLA: "特斯拉",
  usMSFT: "微软",
  usAAPL: "苹果",
  hk00700: "腾讯控股",
  sh600519: "贵州茅台",
  sz300750: "宁德时代",
  hk01810: "小米集团",
  hk09988: "阿里巴巴",
  usBABA: "Alibaba",
  sh000001: "上证指数",
  sz000001: "平安银行",
  hk01211: "比亚迪股份",
  sz002594: "比亚迪",
};
function symbols(raw) {
  const s = raw.toUpperCase().trim();
  const aliases = {
    腾讯: ["hk00700"],
    茅台: ["sh600519"],
    小米: ["hk01810"],
    "000001": ["sh000001", "sz000001"],
    阿里: ["hk09988", "usBABA"],
    阿里巴巴: ["hk09988", "usBABA"],
    比亚迪: ["sz002594", "hk01211"],
  };
  if (Object.hasOwn(aliases, s)) return aliases[s];
  const key = Object.keys(names).find((k) => names[k] === s);
  if (key) return [key];
  const code = s.replace(/^([A-Z]{1,5}|\d{4,6})\.(HK|SZ|SH|US)$/, "$2.$1");
  if (/^(HK\.?)?\d{4,5}$/.test(code))
    return ["hk" + code.replace(/^HK\.?/, "").padStart(5, "0")];
  if (/^(SH|SZ)\.?\d{6}$/.test(code))
    return [code.slice(0, 2).toLowerCase() + code.slice(-6)];
  if (/^[036]\d{5}$/.test(code))
    return [(code[0] === "6" ? "sh" : "sz") + code];
  if (/^us[A-Z]{1,5}$/.test(raw)) return [raw];
  if (/^(US\.)?[A-Z]{1,5}$/.test(code))
    return ["us" + code.replace(/^US\./, "")];
  return [];
}
function security(c) {
  const m = c.slice(0, 2);
  return {
    code: m.toUpperCase() + "." + c.slice(2),
    name: names[c] || c.slice(2),
    currency: m === "us" ? "USD" : m === "hk" ? "HKD" : "CNY",
    timezone:
      m === "us"
        ? "America/New_York"
        : m === "hk"
          ? "Asia/Hong_Kong"
          : "Asia/Shanghai",
  };
}
async function limited(body, max) {
  const reader = body.getReader(),
    parts = [];
  let size = 0;
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      size += value.length;
      if (size > max) throw Error("oversize");
      parts.push(value);
    }
  } finally {
    await reader.cancel().catch(() => {});
  }
  const out = new Uint8Array(size);
  let pos = 0;
  for (const chunk of parts) {
    out.set(chunk, pos);
    pos += chunk.length;
  }
  return out;
}
async function readFeed(url, raw = false) {
  const request = () =>
    fetch(url, {
      redirect: "error",
      signal: AbortSignal.timeout(6000),
      headers: {
        "User-Agent":
          "TickerLight/1.0 (https://github.com/JimmyWangJimmy/tickerlight)",
      },
    });
  // Retry a transient transport or gateway failure once, never a quota denial.
  let res;
  try {
    res = await request();
  } catch {}
  if (!res || [502, 503, 504].includes(res.status)) {
    if (res?.body) await res.body.cancel();
    res = await request();
  }
  if (!res.ok) throw Error("upstream");
  const bytes = await limited(res.body, 700000);
  if (raw) return new TextDecoder().decode(bytes);
  return JSON.parse(new TextDecoder().decode(bytes));
}
const finite = (v) => (typeof v === "number" && Number.isFinite(v) ? v : null);
const positive = (v) => v > 0 && v < 1e12;
const gt = "https://web.ifzq.gtimg.cn/appstock/app/";
async function tick(c) {
  const raw = await readFeed("https://qt.gtimg.cn/q=" + c, true);
  const f = raw.split("~");
  if (
    !raw.startsWith("v_" + c + '="') ||
    f[2]?.split(".")[0] !== c.slice(2) ||
    !positive(+f[3]) ||
    !positive(+f[4])
  )
    throw Error("quote");
  return f;
}
function offset(c, date) {
  if (!c.startsWith("us")) return 8;
  const h = new Intl.DateTimeFormat("en-US", {
    hour: "numeric",
    hourCycle: "h23",
    timeZone: "America/New_York",
  }).format(new Date(date + "T16:00Z"));
  return Number(h) - 16;
}
function session(c, hm) {
  if (c.startsWith("us")) return hm >= 930 && hm <= 1600;
  return (
    hm >= 930 &&
    (hm <= (c.startsWith("hk") ? 1200 : 1130) ||
      (hm >= 1300 && hm <= (c.startsWith("hk") ? 1600 : 1500)))
  );
}
async function quote(c) {
  const f = await tick(c),
    date = f[30].replace(/\D/g, "");
  if (!/^\d{14}$/.test(date)) throw Error("timestamp");
  const ymd =
    date.slice(0, 4) + "-" + date.slice(4, 6) + "-" + date.slice(6, 8);
  const t =
    Date.parse(
      ymd +
        "T" +
        date.slice(8, 10) +
        ":" +
        date.slice(10, 12) +
        ":" +
        date.slice(12) +
        "Z",
    ) /
      1000 -
    offset(c, ymd) * 3600;
  const ts = now(),
    age = ts - t;
  if (!Number.isFinite(t) || age < -90) throw Error("timestamp");
  const local = new Date((ts + offset(c, day(ts)) * 3600) * 1000);
  const open =
    local.getUTCDay() % 6 !== 0 &&
    session(c, local.getUTCHours() * 100 + local.getUTCMinutes());
  const state =
    age > 4 * 86400
      ? "stale"
      : c.startsWith("hk")
        ? "delayed"
        : !open
          ? "closed"
          : age > 180
            ? "delayed"
            : "recent";
  return {
    ...security(c),
    source: "腾讯财经",
    state,
    event_at: t,
    fetched_at: ts,
    age_seconds: age,
    eligible: ["recent", "closed"].includes(state),
    price: +f[3],
    previous: +f[4],
    change_pct: pct(+f[3], +f[4]),
  };
}
async function minutes(c, q) {
  const date = day(q.event_at + offset(c, day(q.event_at)) * 3600);
  const start = Date.parse(date + "T00:00Z") / 1000 - offset(c, date) * 3600;
  const rows = [];
  for (const endpoint of c.startsWith("us")
    ? ["UsMinute", "minute"]
    : ["minute"]) {
    try {
      const b = (await readFeed(gt + endpoint + "/query?code=" + c)).data[c]
        .data;
      if (b.date !== date.replaceAll("-", "")) continue;
      for (const r of b.data.slice(0, 500)) {
        if (typeof r !== "string") continue;
        const [hm, p, v] = r.split(/\s+/);
        const t = start + 3600 * Math.floor(+hm / 100) + 60 * (+hm % 100);
        if (
          /^\d{4}$/.test(hm) &&
          +hm % 100 < 60 &&
          session(c, +hm) &&
          t <= q.event_at &&
          t > (rows.at(-1)?.[0] || 0) &&
          positive(+p) &&
          +v >= 0 &&
          +v < 1e18
        )
          rows.push([t, +p, +v]);
      }
      if (rows.length) break;
    } catch {}
  }
  return rows.slice(-120);
}
function series(c, rows, columns, adjustment, state) {
  const s = security(c);
  return {
    columns,
    rows,
    source: "腾讯财经",
    unit: s.currency,
    timezone: s.timezone,
    adjustment,
    code: s.code,
    state,
  };
}
// Choose one complete series. Mixing providers inside a period can fabricate a move.
async function bars(c, period, limit) {
  try {
    return await tencentBars(c, period, limit);
  } catch {
    return yahooBars(c, period, limit);
  }
}
async function yahooBars(c, period, limit) {
  const m = c.slice(0, 2),
    symbol = c.slice(2);
  const ticker =
    m === "hk"
      ? String(Number(symbol)).padStart(4, "0") + ".HK"
      : symbol + { us: "", sz: ".SZ", sh: ".SS" }[m];
  // Only resolve unambiguous exchange symbols. Never map a mainland index to a stock.
  if (
    c === "sh000001" ||
    (m === "sh" && !symbol.startsWith("6")) ||
    (m === "sz" && !/^[03]/.test(symbol))
  )
    throw Error("unsupported");
  const url =
    "https://query1.finance.yahoo.com/v8/finance/chart/" +
    ticker +
    "?range=1y&interval=1d";
  const payload = await readFeed(url);
  const { meta, timestamp, indicators } = payload.chart.result[0];
  if (meta.symbol !== ticker || meta.currency !== security(c).currency)
    throw Error("listing");
  const q = indicators.quote[0];
  const daily = [];
  for (const [i, t] of timestamp.entries()) {
    if (!Number.isSafeInteger(t) || t > now()) continue;
    const values = [q.open[i], q.close[i], q.high[i], q.low[i], q.volume[i]];
    if (values.every(Number.isFinite))
      daily.push([day(t + offset(c, day(t)) * 3600), ...values]);
  }
  return {
    ...aggregate(
      c,
      period,
      limit,
      daily.slice(-250),
      "Yahoo Finance",
      "provider OHLC (no adjusted-close substitution)",
    ),
    url,
  };
}
async function tencentBars(c, period, limit) {
  let key = c;
  if (c.startsWith("us")) {
    const venue = (await tick(c))[2];
    if (!/^[A-Z]{1,5}\.[A-Z]{1,4}$/.test(venue)) throw Error("venue");
    key = "us" + venue;
  }
  const url = gt + "fqkline/get?param=" + key + ",day,,,250,qfq";
  const b = (await readFeed(url)).data[key];
  return {
    ...aggregate(
      c,
      period,
      limit,
      b.qfqday?.length ? b.qfqday : b.day,
      "腾讯财经",
      b.qfqday?.length ? "qfq" : "unadjusted",
    ),
    url,
  };
}
function aggregate(c, period, limit, observations, source, adjustment) {
  const rows = [];
  let last = "",
    week = "";
  const today = day(now() + offset(c, day(now())) * 3600);
  for (const r of observations) {
    const [d] = r,
      [o, close, h, l, v] = r.slice(1, 6).map(Number);
    if (
      !/^\d{4}-\d\d-\d\d$/.test(d) ||
      d <= last ||
      d > today ||
      !positive(l) ||
      !(
        l <= Math.min(o, close) &&
        Math.max(o, close) <= h &&
        positive(h) &&
        v >= 0 &&
        v < 1e18
      )
    )
      continue;
    last = d;
    const mon = day(
      Date.parse(d) / 1000 - ((new Date(d).getUTCDay() + 6) % 7) * 86400,
    );
    if (period === "week" && mon === week) {
      const a = rows.pop();
      rows.push([
        d,
        a[1],
        Math.max(a[2], h),
        Math.min(a[3], l),
        close,
        a[5] + v,
      ]);
    } else rows.push([d, o, h, l, close, v]);
    week = mon;
  }
  if (!rows.length) throw Error("bars");
  return {
    ...series(
      c,
      rows.slice(-limit),
      ["date", "open", "high", "low", "close", "volume"],
      adjustment,
      "historical",
    ),
    source,
  };
}
async function dataset(reportName, sortColumns, filter = "") {
  const base = reportName.includes("F10")
    ? "https://datacenter.eastmoney.com/securities"
    : "https://datacenter-web.eastmoney.com";
  const params = new URLSearchParams({
    reportName,
    columns: "ALL",
    pageSize: "16",
    filter,
    sortTypes: "-1",
    sortColumns,
    source: "F10",
    client: "PC",
  });
  const data = (await readFeed(base + "/api/data/v1/get?" + params)).result
    .data;
  if (!data?.length) throw Error("dataset");
  return data;
}
async function statements(c) {
  const us = c.startsWith("us"),
    hk = c.startsWith("hk"),
    cn = !us && !hk;
  const report = us
    ? "RPT_USF10_FN_GMAININDICATOR"
    : hk
      ? "RPT_HKF10_FN_MAININDICATOR"
      : "RPT_LICO_FN_CPD";
  const col = cn ? "REPORTDATE" : "REPORT_DATE",
    code = c.slice(2);
  const rows = await dataset(report, col, '(SECURITY_CODE="' + code + '")');
  const records = [];
  for (const r of rows) {
    if (
      r.SECURITY_CODE !== code ||
      (us && r.DATE_TYPE !== "单季报") ||
      (cn &&
        r.SECUCODE &&
        r.SECUCODE !== code + "." + c.slice(0, 2).toUpperCase())
    )
      continue;
    const end = r[col]?.slice(0, 10),
      notice_date = r.NOTICE_DATE?.slice(0, 10) || null,
      today = day(now());
    if (!end || end > today || (notice_date && notice_date > today)) continue;
    const unit = cn ? "CNY" : r.CURRENCY_ABBR || r.CURRENCY;
    records.push({
      end,
      start: cn
        ? end.slice(0, 4) + "-01-01"
        : r.START_DATE?.slice(0, 10) || null,
      notice_date,
      basis: us ? "quarter" : "cumulative",
      currency: /^[A-Z]{3}$/.test(unit) ? unit : null,
      revenue: finite(cn ? r.TOTAL_OPERATE_INCOME : r.OPERATE_INCOME),
      parent_profit: finite(
        us
          ? r.PARENT_HOLDER_NETPROFIT
          : hk
            ? r.HOLDER_PROFIT
            : r.PARENT_NETPROFIT,
      ),
      basic_eps: finite(r.BASIC_EPS),
    });
  }
  if (!records.length) throw Error("statements");
  return {
    code: security(c).code,
    source: "东方财富",
    fetched_at: now(),
    dataset: report,
    records: records.slice(0, 4),
  };
}
async function macro(indicator) {
  const us = indicator === "us_yield_curve",
    col = us ? "SOLAR_DATE" : "REPORT_DATE";
  const data = await dataset(
    us ? "RPTA_WEB_TREASURYYIELD" : "RPT_ECONOMY_CPI",
    col,
  );
  const keys = us
    ? ["EMG00001306", "EMG00001308", "EMG00001310", "EMG00001312"]
    : ["NATIONAL_SAME", "NATIONAL_SEQUENTIAL"];
  const rows = data
    .reverse()
    .filter((r) => r[col]?.slice(0, 10) <= day(now()))
    .map((r) => [
      r[col].slice(0, us ? 10 : 7),
      ...keys.map((k) => finite(r[k])),
    ])
    .filter((r) => r.slice(1).some((x) => x !== null));
  if (!rows.length) throw Error("macro");
  return {
    rows,
    columns: us
      ? ["date", "2Y", "5Y", "10Y", "30Y"]
      : ["month", "yoy_pct", "mom_pct"],
    unit: "%",
    source: "东方财富",
    timezone: us ? "America/New_York" : "Asia/Shanghai",
    state: "historical",
    adjustment: "none",
  };
}
async function events(c, kind) {
  const notice = kind === "notice",
    keyword = c === "usQQQ" ? "QQQ" : security(c).name;
  const params = new URLSearchParams({
    keyword,
    size: "30",
    news_type: notice ? "2" : "1",
    lang: "zh-CN",
    sort_type: "2",
  });
  const json = await readFeed(
    "https://ai-news-search.futunn.com/news_search?" + params,
  );
  if (json.code !== 0 || !Array.isArray(json.data)) throw Error("events");
  const out = [];
  for (const row of json.data) {
    const title = String(row.title)
        .replace(/<\/?em>/gi, "")
        .trim(),
      link = row.url,
      ts = Math.floor(row.publish_time / (row.publish_time >= 1e12 ? 1000 : 1)),
      age = now() - ts;
    if (
      !/^https:\/\/news\.futunn\.com\/[^\s<>]{1,700}$/.test(link) ||
      !title.includes(keyword) ||
      title.length > 160 ||
      /[<>\x00-\x1f]/.test(title) ||
      !(age >= 0 && age < 86400 * (notice ? 180 : 1)) ||
      out.some((x) => x.title === title)
    )
      continue;
    if (
      notice &&
      (!title.startsWith(keyword) || /ADR|认购证|认沽证|窝轮/i.test(title))
    )
      continue;
    out.push({ title, link, ts, site: "富途牛牛" });
  }
  return out.sort((a, b) => b.ts - a.ts).slice(0, 5);
}
