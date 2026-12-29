function worldMetric(metric) {
  const [group, label, unit, frequency, code, type] =
    worldIndex.catalog[metric];
  const scope = {
    in: "欧盟 27 国自各地进口",
    out: "欧盟 27 国向各地出口",
    ember: "各地电力月表",
    wdi: "各地年度总量或比率",
  }[type];
  return { metric, group, label, unit, frequency, code, scope };
}
function worldList() {
  return {
    metrics: Object.keys(worldIndex.catalog).map(worldMetric),
    markets: worldIndex.markets,
    notes: [
      "Use ISO-2 codes. The universe is a union. Availability varies by period and metric.",
      "HS _in = EU27 imports from partner, _out = EU27 exports to partner, including intra-EU trade. Do not add overlapping headings. Values are not unit shipments.",
      "Yearly WDI imports/exports cover all partners. TW trade and port totals use 12 local monthly releases. Electricity demand is distinct from final use.",
    ],
  };
}
function worldCredits(metric) {
  const [, , , , code, kind] = worldIndex.catalog[metric];
  if (kind === "ember")
    return {
      source:
        "Ember · Monthly Electricity Data · CC BY 4.0 · TickerLight 整理与计算",
      source_urls: [
        "https://ember-energy.org/data/monthly-electricity-data/",
        "https://creativecommons.org/licenses/by/4.0/",
      ],
      note: "单位为太瓦时。电力需求与终端用电口径有别，各来源的覆盖和估计方法可能不同。",
    };
  if (kind === "wdi") {
    const tw = ["ports", "imports", "exports"].includes(metric);
    return {
      source:
        "World Bank · WDI · " +
        code +
        " · CC BY 4.0" +
        (tw
          ? (metric === "ports" ? " · 台湾港务公司" : " · 台湾地区财政部门") +
            " · 政府資料開放授權條款第 1 版"
          : "") +
        " · TickerLight 整理与计算",
      source_urls: [
        "https://data.worldbank.org/indicator/" + code,
        "https://creativecommons.org/licenses/by/4.0/",
        ...(tw
          ? [
              "https://data.gov.tw/dataset/" +
                (metric === "ports" ? "8368" : "8378"),
              "https://data.gov.tw/license",
            ]
          : []),
      ],
      note:
        (metric === "ports"
          ? "按标准箱统计，各地港口覆盖范围可能不同。"
          : tw
            ? "各地对全球的货物贸易，按当年美元计价。"
            : "按世界银行年度序列统计，统计年份和修订进度可能不同。") +
        (tw ? "台湾地区使用当地月报汇总，仅展示满 12 个月的年度。" : ""),
    };
  }
  return {
    source:
      "Eurostat · Comext DS-045409 · EU27_2020 · HS " +
      code +
      " · TickerLight 翻译与计算，Eurostat 不对处理结果负责。",
    source_urls: [
      "https://ec.europa.eu/eurostat/databrowser/view/ds-045409/default/table?lang=en",
      "https://ec.europa.eu/eurostat/help/copyright-notice",
    ],
    note: "只统计欧盟 27 国申报的伙伴贸易额，含欧盟内部贸易。不能据此推算全球出货量或市占率。HS 大类和子类不可相加。",
  };
}
function worldIssue(a) {
  if (!Object.hasOwn(worldIndex.catalog, a.metric))
    return "Unknown series. See world_catalog.";
  if (
    new Set(a.markets).size !== a.markets.length ||
    a.markets.some((c) => !worldIndex.markets.includes(c))
  )
    return "Select distinct ISO-2 markets from world_catalog.";
}
function worldCompare(e) {
  const { indicator, delivery, checked } = e;
  const { source, source_urls, note } = worldCredits(e.metric);
  return {
    ...alignWorld(
      e.times,
      e.rows,
      e.markets,
      e.through,
      e.periods,
      indicator.unit,
    ),
    indicator,
    delivery,
    checked,
    source,
    source_urls,
    methodology: {
      scope: indicator.scope + " · " + note,
      alignment:
        "Calendar periods ending at through. latest_common covers every selected market. Null means missing.",
      change:
        "Year-on-year % on a positive baseline. Percentage series use percentage point differences.",
    },
  };
}
function validWorld(data, metric) {
  if (
    !data ||
    data.metric !== metric ||
    !/^20\d\d-\d\d-\d\d$/.test(data.checked) ||
    !(Date.parse(data.checked) <= Date.now())
  )
    return false;
  const p = data.periods,
    m = worldIndex.catalog[metric][3] === "M";
  if (
    !Array.isArray(p) ||
    p.length < (m ? 18 : 5) ||
    p.length > 60 ||
    !p.every(
      (t, i) =>
        (m ? /^20\d\d-(0[1-9]|1[0-2])$/ : /^20\d\d$/).test(t) &&
        t <= data.checked &&
        (!i || t > p[i - 1]),
    )
  )
    return false;
  const rows = Object.entries(data.rows || {});
  return (
    rows.length >= 10 &&
    rows.every(
      ([c, a]) =>
        worldIndex.markets.includes(c) &&
        Array.isArray(a) &&
        a.length === p.length &&
        a.every((x) => x === null || Number.isFinite(x)),
    )
  );
}
const worldPending = new Map();
async function worldLoad(db, metric) {
  if (!worldPending.has(metric))
    worldPending.set(
      metric,
      worldFetch(db, metric).finally(() => worldPending.delete(metric)),
    );
  return worldPending.get(metric);
}
async function worldFetch(db, metric) {
  const key = "world:v1:" + metric;
  const cache = await get(db, key).catch(() => null);
  if (cache?.retry > now()) return cache;
  let data = cache?.data,
    delivery = "cached";
  try {
    const response = await fetch(
      "https://raw.githubusercontent.com/JimmyWangJimmy/tickerlight/global-data/" +
        metric +
        ".json",
      { signal: AbortSignal.timeout(4800), redirect: "error" },
    );
    if (response.ok) {
      const body = await response.text();
      const next = body.length < 200000 && JSON.parse(body);
      if (
        validWorld(next, metric) &&
        (!data ||
          (next.checked >= data.checked &&
            next.periods.at(-1) >= data.periods.at(-1))) &&
        next.checked >= worldIndex.checked
      ) {
        data = next;
        delivery = "published";
      }
    }
  } catch {}
  if (!data) {
    delivery = "bundled";
    const bytes = Uint8Array.from(atob(worldArchive[metric]), (v) =>
      v.charCodeAt(0),
    );
    data = await new Response(
      new Response(bytes).body.pipeThrough(new DecompressionStream("gzip")),
    ).json();
  }
  const edition = {
    data,
    delivery,
    retry: now() + (delivery === "published" ? 3600 : 300),
  };
  await save(db, key, edition, 30 * 86400).catch(() => {});
  return edition;
}
async function worldPublic(db, metric) {
  if (!Object.hasOwn(worldIndex.catalog, metric))
    return new Response(null, { status: 404 });
  const { data, delivery } = await worldLoad(db, metric);
  return Response.json(
    {
      ...data,
      delivery,
      indicator: worldMetric(metric),
      ...worldCredits(metric),
    },
    { headers: { "Cache-Control": "public, max-age=300" } },
  );
}
