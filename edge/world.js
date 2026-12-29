function worldMetric(metric) {
  const [group, label, unit, frequency, code, type] =
    worldIndex.catalog[metric];
  const scope = {
    in: "欧盟 27 国自各地进口",
    out: "欧盟 27 国向各地出口",
    ember: "各地电力月表",
    census: "美国制造业月报 · 季调美元",
    psd: "USDA 各地市场年度（含估计及预测）",
    pink: "世界银行月度基准价",
    twse: "台湾上市公司披露",
    oecd: "各经济体对全球货物贸易 · 未季调",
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
      "For tw_sales and tw_ytd use TWSE IDs such as 2330, 2454. Search by name. price_oil: BRENT, WTI, DUBAI. price_gas: USGAS, EUGAS, JPLNG. price_metals: COPPER ALUMINUM TIN ZINC NICKEL LEAD. price_grain: CORN SOY WHEAT RICE MEAL. US M3 us_shipments, us_new_orders, us_backlog and us_inventory: ELECTRONICS, MACHINERY, ELECTRICAL, TRANSPORT. Other metrics use ISO-2. Agricultural years are marketing years including estimates.",
      "Yearly WDI imports/exports cover all partners. TW trade and port totals use 12 local monthly releases. Electricity demand is distinct from final use.",
    ],
  };
}
function worldCredits(metric) {
  const [, , , , code, kind] = worldIndex.catalog[metric];
  if (kind === "census")
    return {
      source:
        "U.S. Census Bureau · Manufacturers’ Shipments, Inventories, and Orders (M3), retrieved from FRED, Federal Reserve Bank of St. Louis · " +
        ["A34S", "A33S", "A35S", "A36S"].map((x) => x + code).join(", "),
      source_urls: [
        "https://www.census.gov/manufacturing/m3/historical/timeseries.html",
        ...["A34S", "A33S", "A35S", "A36S"].map(
          (x) => "https://fred.stlouisfed.org/series/" + x + code,
        ),
      ],
      note: "美国行业汇总，按季节调整，原表百万美元换算为美元。计算机与电子产品新增订单不含半导体订单。库存与未交付订单是期末存量，出货和新增订单是当月流量。",
    };
  if (kind === "psd")
    return {
      source:
        "USDA Foreign Agricultural Service · Production, Supply and Distribution · " +
        code,
      source_urls: [
        "https://apps.fas.usda.gov/psdonline/app/index.html#/app/downloads",
      ],
      note: "各地市场年度起始月不同，含估计与预测，可能修订。库存为期末存量，消费含国内用途。不可把市场年度当作自然年。",
    };
  if (kind === "twse")
    return {
      source:
        "台湾证券交易所 · 上市公司每月营业收入汇总表 · 政府資料開放授權條款第 1 版",
      source_urls: [
        "https://data.gov.tw/dataset/18420",
        "https://data.gov.tw/license",
      ],
      note: "单位为千新台币。仅纳入台湾上市公司。首次披露只覆盖本期、可用上期及去年同期，之后逐月积累。营收不能代表利润。",
    };
  if (kind === "pink")
    return {
      source:
        "World Bank · Commodity Price Data (Pink Sheet) · TickerLight 整理",
      source_urls: [
        "https://www.worldbank.org/en/research/commodity-markets",
        "https://www.worldbank.org/en/about/legal/terms-of-use-for-datasets",
      ],
      note: "名义美元月度基准价。bbl 为桶，mt 为公吨，mmbtu 为百万英热单位。各报价的品质、交货条件和地点不同。",
    };
  if (kind === "oecd")
    return {
      source:
        "OECD · International Merchandise Trade Statistics (DSD_IMTS) · 台湾地区财政部门 · 香港统计处及金管局 · " +
        hkOwner,
      source_urls: [
        "https://data-explorer.oecd.org/vis?df%5Bag%5D=OECD.SDD.TPS&df%5Bid%5D=DSD_IMTS%40DF_IMTS",
        "https://www.oecd.org/en/about/terms-conditions.html",
        "https://data.gov.tw/dataset/8378",
        "https://data.gov.tw/license",
        ...csdInfo("410-50001"),
        "https://apidocs.hkma.gov.hk/documentation/market-data-and-statistics/monthly-statistical-bulletin/er-ir/er-eeri-periodaverage/",
      ],
      note: "各地报告的全球货物贸易，OECD 月表剔除已标示估算和预测。台湾地区取当地美元月报。香港以金管局月均汇率换算，非官方美元值。差额为出口减进口。",
    };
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
    a.markets.some((c) =>
      /^(tw_|price_|us_)/.test(a.metric)
        ? !/^[A-Z0-9]{2,12}$/.test(c)
        : !worldIndex.markets.includes(c),
    )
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
    labels: e.labels,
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
    p.length < (metric.startsWith("tw_") ? 13 : m ? 18 : 5) ||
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
    rows.length >=
      (metric.startsWith("tw_")
        ? 700
        : ["pink", "census", "psd"].includes(worldIndex.catalog[metric][5])
          ? 3
          : 10) &&
    rows.every(
      ([c, a]) =>
        (/^(tw_|price_|us_)/.test(metric)
          ? (metric.startsWith("tw_") ? /^\d{4,6}$/ : /^[A-Z]{2,12}$/).test(
              c,
            ) &&
            typeof data.labels?.[c] === "string" &&
            data.labels[c].length < 50
          : worldIndex.markets.includes(c)) &&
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
  const key = "world:v2:" + metric;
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
      const next = body.length < 600000 && JSON.parse(body);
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
    { headers: noStore },
  );
}

const researchHome =
  "https://tickerlight-mcp.jimmywang000.chatgpt.site/global#";
function defaultsFor(metric, data) {
  if (metric.startsWith("tw_"))
    return ["2330", "2454", "2317", "2303", "3711", "2382"].filter(
      (c) => data.rows[c],
    );
  if (metric.startsWith("price_") || metric.startsWith("us_"))
    return Object.keys(data.rows);
  if (worldIndex.catalog[metric][5] === "psd")
    return ["CN", "US", "IN", "BR", "AR", "JP"].filter((c) => data.rows[c]);
  return ["CN", "US", "KR", "TW", "JP", "HK"];
}
function docsTools() {
  return [
    [
      "search",
      "query",
      "Use this when finding TickerLight statistical series by identifier, topic or TWSE issuer code/name. Returns document IDs and source links.",
    ],
    [
      "fetch",
      "id",
      "Use this when reading a statistical series document returned by search. Includes sample observations, dates, units and source links. For other entities use compare_markets.",
    ],
  ].map(([name, p, description]) => ({
    name,
    description,
    inputSchema: {
      type: "object",
      properties: { [p]: { type: "string", minLength: 1, maxLength: 100 } },
      required: [p],
      additionalProperties: false,
    },
    outputSchema:
      name === "search"
        ? {
            type: "object",
            properties: {
              results: {
                type: "array",
                items: {
                  type: "object",
                  properties: {
                    id: { type: "string" },
                    title: { type: "string" },
                    url: { type: "string" },
                  },
                  required: ["id", "title", "url"],
                },
              },
            },
            required: ["results"],
          }
        : {
            type: "object",
            properties: {
              id: { type: "string" },
              title: { type: "string" },
              text: { type: "string" },
              url: { type: "string" },
            },
            required: ["id", "title", "text", "url"],
          },
    annotations: {
      readOnlyHint: true,
      openWorldHint: true,
      destructiveHint: false,
      idempotentHint: true,
    },
  }));
}
async function documentTool(name, a, db) {
  const ok = (data) => ({
    structuredContent: data,
    content: [{ type: "text", text: JSON.stringify(data) }],
  });
  if (name === "search") {
    const q = a.query.trim().toLowerCase(),
      results = [];
    if (!q) return ok({ results });
    if (/^[0-9]{4,6}$|[\u3400-\u9fff]/.test(q) || q === "tsmc") {
      const { data } = await worldLoad(db, "tw_sales");
      for (const [code, title] of Object.entries(data.labels)) {
        if (
          (code + " " + title).includes(
            q.replace("台积电", "台積電").replace("tsmc", "2330"),
          )
        )
          results.push({
            id: "tw_sales." + code,
            title: title + " · " + code + " 月营收",
            url: researchHome + "tw_sales." + code,
          });
        if (results.length >= 8) break;
      }
    }
    for (const m of worldList().metrics) {
      const desc = [
        m.metric,
        m.metric.replaceAll("_", " "),
        m.group,
        m.label,
        m.code,
        m.scope,
        {
          census: "manufacturing electronics machinery US",
          psd: "inventory stocks supply demand 农业",
          pink: "prices commodity",
          twse: "revenue sales",
          oecd: "global trade customs",
        }[worldIndex.catalog[m.metric][5]] || "",
      ]
        .join(" ")
        .toLowerCase();
      if (q.split(/\s+/).every((t) => desc.includes(t)))
        results.push({
          id: m.metric,
          title: m.label + " · " + m.scope,
          url: researchHome + m.metric,
        });
    }
    return ok({ results: results.slice(0, 30) });
  }
  const [metric, firm, ...more] = a.id.split(".");
  const invalid = {
    isError: true,
    content: [{ type: "text", text: "Use a document ID returned by search." }],
  };
  if (
    more.length ||
    !Object.hasOwn(worldIndex.catalog, metric) ||
    (firm !== undefined && (metric !== "tw_sales" || !/^\d{4,6}$/.test(firm)))
  )
    return invalid;
  const { data, delivery } = await worldLoad(db, metric);
  if (firm && !data.rows[firm]) return invalid;
  const markets = firm ? [firm] : defaultsFor(metric, data);
  const indicator = worldMetric(metric);
  const result = worldCompare({
    indicator,
    checked: data.checked,
    times: data.periods,
    delivery,
    metric,
    markets,
    rows: data.rows,
    labels: Object.fromEntries(markets.map((c) => [c, data.labels?.[c] || c])),
    periods: 6,
  });
  return ok({
    id: a.id,
    title:
      indicator.label + " · " + (firm ? data.labels[firm] : indicator.scope),
    url: researchHome + a.id,
    text: JSON.stringify(result),
  });
}
