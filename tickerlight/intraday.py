"""Same-provider intraday chart enrichment. No history quota, alerts or account access."""

import json
import subprocess
import sys
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from . import market, opend

PROXY = {"hk": ("hk800000", "恒生指数"), "us": ("usSPY", "SPY")}


def minutes(code, records):
    values = {}
    for row in records:
        if row.get("code") != opend.futu_code(code) or row.get("is_blank") is not False:
            continue
        try:
            dt = datetime.fromisoformat(row["time"]).replace(
                tzinfo=ZoneInfo(market.ZONES[code[:2]])
            )
            price, volume = float(row["cur_price"]), int(row["volume"])
            if 0 < price < 1e10 and 0 <= volume < 1e18:
                values[int(dt.timestamp())] = (price, volume)
        except (ValueError, TypeError, KeyError, OverflowError):
            continue
    out, total = [], 0
    for t, (price, volume) in sorted(values.items()):
        if (
            out
            and market.local(code, t).date() != market.local(code, out[-1][0]).date()
        ):
            out, total = [], 0
        total += volume
        out.append([t, price, total])
    return out[-400:]


def bars(code, records):
    """Unadjusted RTH K_1M bars use end-of-minute labels and per-bar shares."""
    return minutes(
        code,
        (
            dict(
                code=r.get("code"),
                time=r.get("time_key"),
                cur_price=r.get("close"),
                volume=r.get("volume"),
                is_blank=r.get("is_blank", False),
            )
            for r in records
        ),
    )


def coverage(code, rows, stamp):
    """Rank partial cold starts below complete sessions. Never join two feeds."""
    if not rows:
        return False
    first = market.local(code, rows[0][0])
    last = market.local(code, rows[-1][0])
    if first.hour * 60 + first.minute > 571:
        return False
    if stamp:
        at = market.local(code, stamp)
        if last.date() != at.date() or (
            market.session(code, at) and stamp - rows[-1][0] > 120
        ):
            return False
    return all(
        b[0] - a[0] == 60
        or (
            not code.startswith("us")
            and market.local(code, a[0]).strftime("%H:%M")
            == ("12:00" if code.startswith("hk") else "11:30")
            and market.local(code, b[0]).strftime("%H:%M") in ("13:00", "13:01")
        )
        for a, b in zip(rows, rows[1:])
    )


def worker(codes, ref, stamps=None):
    import futu

    ctx = futu.OpenQuoteContext(host=opend.HOST, port=opend.PORT)
    try:
        quotes = opend.query(ctx, [ref])[0] if ref else {}
        out = {}
        stamps = stamps or {}
        for fallback in (False, True):
            pending = {}
            for c in codes:
                if c in out and coverage(c, out[c][1], stamps.get(c)):
                    continue
                fc = opend.futu_code(c)
                # RTH RT_DATA is often empty after the US close. For HK and
                # mainland shares RT_DATA normally hydrates more quickly.
                kline = c.startswith("us") != fallback
                kind = futu.SubType.K_1M if kline else futu.SubType.RT_DATA
                ret, _ = ctx.subscribe(
                    [fc], [kind], subscribe_push=False, session=futu.Session.RTH
                )
                if not ret:
                    pending[c] = (fc, kline)
            for delay in (0, 0.6, 1.5, 3):
                if not pending:
                    break
                time.sleep(delay)
                for c, (fc, kline) in list(pending.items()):
                    ret, data = (
                        ctx.get_cur_kline(
                            fc, 400, ktype=futu.KLType.K_1M, autype=futu.AuType.NONE
                        )
                        if kline
                        else ctx.get_rt_data(fc)
                    )
                    if ret or not len(data):
                        continue
                    rows = (bars if kline else minutes)(c, data.to_dict("records"))
                    now = time.time()
                    ready = [r for r in rows if r[0] <= now]
                    if not ready or (
                        c in stamps
                        and market.local(c, ready[-1][0]).date()
                        != market.local(c, stamps[c]).date()
                    ):
                        continue
                    if c not in out or len(ready) >= len(out[c][1]):
                        out[c] = ["1分K" if kline else "分时", ready]
                    if coverage(c, ready, stamps.get(c)):
                        del pending[c]
        return quotes, out
    finally:
        # Only this short-lived quote connection owns these subscriptions.
        ctx.close()


def fetch(codes, ref, python, stamps=None, timeout=45):
    result = subprocess.run(
        [python, "-m", "tickerlight.intraday"],
        input=json.dumps([codes, ref, stamps or {}]),
        capture_output=True,
        text=True,
        timeout=timeout,
        check=True,
    )
    for line in reversed(result.stdout.splitlines()):
        if line.startswith("TL_MIN "):
            return json.loads(line[7:])
    return {}, {}


def restore(q, chart):
    """Recover only this provider's complete, well-formed rows for the quote day."""
    if not isinstance(chart, list) or len(chart) != 2:
        return None
    kind, rows = chart
    if (
        kind not in ("分时", "1分K")
        or not isinstance(rows, list)
        or not 0 < len(rows) <= 400
    ):
        return None
    day = market.local(q["code"], q["ts"]).date()
    previous = 0
    for row in rows:
        if (
            not isinstance(row, list)
            or len(row) != 3
            or not all(type(x) in (int, float) for x in row)
        ):
            return None
        t, price, volume = row
        if not (previous < t <= q["ts"] and 0 < price < 1e12 and 0 <= volume < 1e20):
            return None
        if market.local(q["code"], t).date() != day:
            return None
        previous = t
    return kind, rows


def regular(code, dt):
    m = dt.hour * 60 + dt.minute
    if dt.weekday() >= 5:
        return False
    return (
        570 <= m <= 960
        if code.startswith("us")
        else 570 <= m <= (720 if code.startswith("hk") else 690)
        or 780 <= m <= (960 if code.startswith("hk") else 900)
    )


def axis(code, ticks):
    """Compress only scheduled lunch. Keep two empty slots and never bridge it."""
    if not ticks or code.startswith("us"):
        return ticks
    start = market.local(code, ticks[0] * 60)
    end = 720 if code.startswith("hk") else 690
    noon = ticks[0] - start.hour * 60 - start.minute + end
    return [t if t <= noon else t - (780 - end - 3) for t in ticks]


def enrich(q, series, kind="分时"):
    if not q.get("ts") or q.get("demo"):
        return
    c = q["code"]
    day = market.local(c, q["ts"]).date()

    def index(rows):
        return {
            int(r[0] // 60): r
            for r in rows
            if r[0] <= q["ts"]
            and (dt := market.local(c, r[0])).date() == day
            and regular(c, dt)
        }

    raw = index(q["history"])
    points = index(series or [])
    if not raw and not points:
        q["history"] = q["history"][-1:]
        q["minute_kind"] = "快照"
        return

    # Within-source deltas only. SDK bars are in shares, mainland Tencent
    # snapshots and minute totals both in lots. Never subtract across streams.
    def increments(table):
        return {
            m: row[2] - table[m - 1][2]
            for m, row in table.items()
            if m - 1 in table and row[2] >= table[m - 1][2]
        }

    q["minute_volume"] = {**increments(raw), **increments(points)}
    q["minute_kind"] = kind if points else "快照"
    merged = {**raw, **points}
    latest = q["ts"] // 60
    if latest in raw:
        merged[latest] = raw[latest]
    times = sorted(merged)
    q["history"] = [merged[t] for t in times]
    q["chart_end"] = q["history"][-1][0]
    start = market.local(c, times[0] * 60)
    # US regular K lines use 09:31 for the first completed minute.
    opening = times[0] - start.hour * 60 - start.minute + 571
    q["missing"] = sum(
        regular(c, market.local(c, m * 60))
        for m in range(opening, times[-1] + 1)
        if m not in merged
        and (c.startswith("us") or market.local(c, m * 60).strftime("%H:%M") != "13:00")
    )


def badge(q):
    if q.get("missing"):
        return f" 缺{q['missing']}"
    if q.get("minute_kind") == "快照":
        return " 采样"
    if q.get("chart_end") and q["ts"] - q["chart_end"] > 120:
        return " 常规"
    return ""


if __name__ == "__main__":
    codes, ref, stamps = json.load(sys.stdin)
    print(
        "TL_MIN "
        + json.dumps(
            worker(
                [market.symbol(c) for c in codes[:4]],
                market.symbol(ref) if ref else None,
                stamps,
            ),
            allow_nan=False,
        ),
        flush=True,
    )
