// A fixed official edition, shared by the browser and the MCP implementation.
function carInput(table, make, fuel) {
  const { series, ...provenance } = table;
  const index = fuel === "electric" ? 1 : 0;
  const rows = Object.entries(series).map(([month, all]) => [
    month,
    all[make]?.[index] ?? null,
    all.ALL[index],
  ]);
  if (rows.every(([, n]) => n === null)) return null;
  return { name: "hk_car_registrations", make, fuel, rows, ...provenance };
}
function carReport(e) {
  const { source, source_urls, source_sha256, make, fuel, rows } = e;
  const round = (x) => +x.toFixed(4);
  const share = ([, n, total]) =>
    n === null || total === 0 ? null : (100 * n) / total;
  const months = rows.slice(12).map((row, i) => {
    const [month, registrations, market] = row;
    const previous = rows[i + 1][1],
      prior = rows[i][1],
      marketShare = share(row),
      priorShare = share(rows[i]);
    const change = (base) =>
      registrations === null || !base
        ? null
        : round(100 * (registrations / base - 1));
    return {
      month,
      registrations,
      market,
      previous_year: prior,
      share_pct: marketShare === null ? null : round(marketShare),
      yoy_pct: change(prior),
      mom_pct: change(previous),
      share_yoy_pp:
        marketShare === null || priorShare === null
          ? null
          : round(marketShare - priorShare),
    };
  });
  return {
    make,
    fuel,
    months,
    source,
    source_urls,
    source_sha256,
    through: months.at(-1).month,
    methodology: {
      scope:
        "Hong Kong private cars, first registrations across all statuses and body types. Official make, not corporate group. Not sales, deliveries or orders.",
      fuel: "electric uses ELECTRIC only. all includes every fuel. Market is all makes for the selected fuel.",
      comparisons:
        "YoY and MoM use calendar months. Share change in percentage points. Missing makes and zero denominators yield null, not imputed growth.",
      vintage:
        "Fixed monthly snapshot. through is the last observation month, not publication date or real-time data. Not point-in-time backtest data.",
    },
  };
}
