// Shared by the website and the replayable Worker tool. Missing months stay empty.
export function alignWorld(times, rows, markets, through, count, unit) {
  const end = through ? times.indexOf(through) + 1 : times.length,
    start = Math.max(0, end - count);
  const periods = times.slice(start, end),
    values = {},
    change = {},
    missing_markets = [];
  const previous = periods.map((t) =>
    times.indexOf(String(Number(t.slice(0, 4)) - 1) + t.slice(4)),
  );
  for (const c of markets) {
    const v = rows[c] || [];
    values[c] = periods.map((_, i) => v[start + i] ?? null);
    if (values[c].every((x) => x === null)) missing_markets.push(c);
    change[c] = values[c].map((x, i) => {
      const b = v[previous[i]];
      if (x == null || b == null) return null;
      return unit === "%"
        ? +(x - b).toFixed(4)
        : b > 0
          ? +((x / b - 1) * 100).toFixed(4)
          : null;
    });
  }
  const latest_common =
    periods.findLast((_, i) => markets.every((c) => values[c][i] != null)) ??
    null;
  return {
    periods,
    values,
    change,
    change_unit: unit === "%" ? "pp" : "%",
    missing_markets,
    latest_common,
    through: periods.at(-1),
  };
}
