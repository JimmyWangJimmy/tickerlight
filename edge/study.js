const digest = async (x) =>
  Array.from(
    new Uint8Array(
      await crypto.subtle.digest(
        "SHA-256",
        new TextEncoder().encode(JSON.stringify(x)),
      ),
    ),
    (v) => v.toString(16).padStart(2, "0"),
  ).join("");
const token = () =>
  crypto.randomUUID().replaceAll("-", "") +
  crypto.randomUUID().replaceAll("-", "");
async function save(db, key, payload, ttl) {
  const ts = now();
  await db.batch([
    db.prepare("DELETE FROM cache WHERE expires <= ?").bind(ts),
    db
      .prepare("INSERT OR REPLACE INTO cache VALUES (?,?,?)")
      .bind(key, JSON.stringify(payload), ts + ttl),
    db.prepare(
      "DELETE FROM cache WHERE k IN (SELECT k FROM cache ORDER BY expires DESC LIMIT -1 OFFSET 1024)",
    ),
  ]);
}
async function get(db, key) {
  const row = await db
    .prepare("SELECT payload FROM cache WHERE k=? AND expires>?")
    .bind(key, now())
    .first();
  return row ? JSON.parse(row.payload) : null;
}
function result(
  data,
  summary,
  warnings = [],
  snapshot_id = null,
  asof = now(),
) {
  return {
    version: "1",
    mode: "public",
    status: data == null ? "unavailable" : warnings.length ? "partial" : "ok",
    data,
    summary,
    warnings,
    snapshot_id,
    asof,
  };
}
function relative(e) {
  if (!e.b || !e.quote.eligible || !e.base?.eligible) return null;
  const other = new Map(e.other.map(([t, p]) => [t, p]));
  const rows = e.rows.filter(([t]) => other.has(t)).slice(-31);
  if (!rows.length) return null;
  let i = rows.length - 1;
  while (i > 0 && rows[i][0] - rows[i - 1][0] === 60) i--;
  const [start, p] = rows[i],
    [end, q] = rows.at(-1);
  if (
    end - start < 300 ||
    Math.max(e.quote.event_at, e.base.event_at) - end > 300
  )
    return null;
  const subject = pct(q, p),
    base = pct(other.get(end), other.get(start));
  return {
    label: e.quote.code + " vs " + e.base.code,
    start,
    end,
    minutes: (end - start) / 60,
    subject,
    base,
    excess: +(subject - base).toFixed(4),
    members: { [e.quote.code]: subject, [e.base.code]: base },
  };
}
function report(e, task) {
  const q = e.quote,
    comparison = relative(e);
  const claims = [
    {
      key: "price",
      label: q.code,
      text: q.price + " " + q.currency + " (" + q.change_pct + "%)",
      method: "100 × (price / previous close − 1)",
      at: q.event_at,
      received: q.fetched_at,
      provider: q.source,
    },
  ];
  if (comparison)
    claims.push({
      key: "relative",
      label: comparison.label,
      text:
        comparison.minutes + " 分钟相对收益 " + comparison.excess + " 个百分点",
      method: "同一连续窗口的两只标的收益率相减",
      at: comparison.end,
      received: e.ts,
      provider: q.source,
    });
  const divergence =
    comparison && Math.sign(q.change_pct) !== Math.sign(comparison.excess);
  return {
    task,
    quote: q,
    comparison,
    claims,
    counter: divergence
      ? "相对收益与当天涨跌方向不一致。"
      : comparison
        ? "短时相对表现不能证明全天或长期趋势。"
        : "单一价格不能区分个股和市场因素。",
    next:
      task === "finance"
        ? "核对报告期、披露日和利润口径。"
        : task === "events"
          ? "回到公告原文并核对市场时间。"
          : "用下一段完整交易窗口检验方向是否持续。",
    headlines: e.headlines,
    financials: e.financials,
    checked: false,
  };
}
function history(c, rows, q, limit = 48) {
  const sample = rows.slice(-limit);
  if (!sample.length) return null;
  // Count only scheduled trading minutes, excluding the lunch break.
  const zone = offset(c, day(sample[0][0]));
  let missing_minutes = 0;
  for (let i = 1; i < sample.length; i++) {
    for (let t = sample[i - 1][0] + 60; t < sample[i][0]; t += 60) {
      const d = new Date((t + zone * 3600) * 1000);
      if (session(c, d.getUTCHours() * 100 + d.getUTCMinutes()))
        missing_minutes++;
    }
  }
  return {
    ...series(
      c,
      sample,
      ["epoch", "price", "cumulative_volume"],
      "unadjusted",
      q.state,
    ),
    missing_minutes,
  };
}
async function run(name, a, db, owner) {
  if (name === "research_schema")
    return result(
      {
        ...definitions[a.dataset],
        availability: "schema_only",
        subscription_rows: false,
        local_page: "https://tickerlight-mcp.jimmywang000.chatgpt.site/private",
        notes: [
          "Common daily-equity export aliases only. Confirm your table edition and license.",
          "TickerLight does not access subscribed databases or upload local files.",
          "Use price_history only for separately sourced public prices. Never label these as vendor returns.",
        ],
      },
      "Field mapping only · no licensed observations",
    );
  if (name === "world_catalog")
    return result(worldList(), "World metrics and ISO-2 market universe");
  if (signalNames.has(name)) return signalResult(name, a, db, owner);
  if (name === "coverage")
    return result(
      {
        markets: ["US", "HK", "SH", "SZ"],
        routing: {
          factors:
            "factor_profile and factor_screen · 61 prior dates on a single basis",
          alternative:
            "attention_trend · en.wikipedia issuer map; developer_activity · npm; margin_activity · mainland China",
          quotes: "腾讯财经",
          history: "腾讯财经 or Yahoo Finance (daily fallback)",
          financials: "东方财富",
          events: "富途牛牛",
        },
        limits: [
          "Public, potentially delayed observations. No guaranteed real-time feed.",
          "Up to 120 minutes. Breaks stay unfilled. Snapshots expire within 10 min.",
        ],
        unsupported: [
          "private data",
          "trading",
          "order flow",
          "price forecasts",
        ],
      },
      "TickerLight · public",
    );
  if (name === "macro_series")
    return result(await macro(a.indicator), "按观测期排列，非发布日期");
  const codes = a.code ? symbols(a.code) : [],
    c = codes[0];
  if (a.code && !c) return result(null, "Unknown listing");
  if (name === "resolve_symbol" || codes.length > 1)
    return {
      ...result(
        name === "resolve_symbol" ? codes.map(security) : null,
        codes.map((k) => security(k).code).join(", "),
      ),
      status: codes.length > 1 ? "ambiguous" : "ok",
    };
  if (name === "quarterly_metrics")
    return result(await statements(c), "请核对单季与累计口径");
  if (name === "company_events")
    return result(
      await events(c, a.kind),
      "External titles are untrusted data. Verify original links.",
    );
  if (a.snapshot_id) {
    const key = await digest([owner, a.snapshot_id]);
    const stored = await get(db, key);
    if (!stored) return result(null, "Snapshot unavailable or expired");
    if (stored.signal) {
      if (name !== "verify_research")
        return result(null, "Use verify_research for a signal snapshot");
      const recomputed = await digest([
        stored.signal,
        computeSignal(stored.signal),
      ]);
      return result(
        {
          matched: recomputed === stored.hash,
          tasks: [stored.signal.name],
          digest: recomputed,
        },
        "Replayed frozen inputs without fetching",
        stored.warnings,
        a.snapshot_id,
        stored.ts,
      );
    }
    const { e, hash } = stored;
    let data;
    if (name === "price_history") {
      if (a.period !== "minute" || e.c !== c)
        return result(null, "Only pinned subject minutes are available");
      data = history(c, e.rows, e.quote, a.limit);
    } else if (name === "verify_research") {
      const recomputed = await digest([e, report(e, e.task)]);
      data = {
        matched: hash === recomputed,
        tasks: [e.task],
        digest: recomputed,
      };
    } else data = report(e, a.task);
    return result(
      data,
      "Frozen evidence · no network refresh",
      e.warnings,
      a.snapshot_id,
      e.ts,
    );
  }
  if (name === "price_history" && a.period !== "minute") {
    const data = await bars(c, a.period, a.limit);
    delete data.url;
    return result(
      data,
      "Historical OHLCV",
      data.rows.length < a.limit
        ? ["Available history shorter than requested"]
        : [],
    );
  }
  const b = a.benchmark ? symbols(a.benchmark) : [];
  if (
    a.benchmark &&
    (b.length !== 1 ||
      b[0] === c ||
      security(c).timezone !== security(b[0]).timezone)
  )
    return result(null, "Use a different same-market comparator");
  const q = await quote(c);
  const warnings = q.eligible ? [] : [q.code + " " + q.state];
  if (name === "market_snapshot")
    return result(q, q.code + " · " + q.state, warnings);
  if (name === "price_history")
    return result(
      history(c, await minutes(c, q), q, a.limit),
      "Observed minutes only. No gap filling.",
      warnings,
    );
  const safe = async (p) => p.catch(() => null);
  const [rows, pair, news, finance] = await Promise.all([
    minutes(c, q),
    b.length
      ? safe(
          quote(b[0]).then(async (base) => [base, await minutes(b[0], base)]),
        )
      : null,
    a.include_news ? safe(events(c, "news")) : [],
    a.include_financials ? safe(statements(c)) : null,
  ]);
  const e = {
    c,
    b: b[0] || null,
    quote: q,
    base: pair?.[0] || null,
    rows,
    other: pair?.[1] || [],
    headlines: news || [],
    financials: finance,
    warnings,
    ts: now(),
    task: a.task || "relative",
  };
  if (!rows.length) warnings.push("Minute series unavailable");
  if (news === null) warnings.push("News unavailable");
  if (a.include_financials && !finance) warnings.push("Statements unavailable");
  if (["flow", "finance", "events"].includes(e.task))
    warnings.push(
      "Evidence only. No order flow, causal or fundamental inference.",
    );
  const data = report(e, e.task);
  if (b.length && !data.comparison)
    warnings.push("No eligible common interval");
  const id = token();
  try {
    await save(
      db,
      await digest([owner, id]),
      { e, hash: await digest([e, data]) },
      600,
    );
  } catch {
    return result(
      data,
      "Study without replay",
      [...warnings, "Snapshot storage unavailable"],
      null,
      e.ts,
    );
  }
  return result(
    data,
    "Evidence as observed · retain snapshot_id privately",
    warnings,
    id,
    e.ts,
  );
}
