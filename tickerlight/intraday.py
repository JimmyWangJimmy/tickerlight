"""OpenD intraday chart enrichment. No history quota, alerts or account access."""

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


def worker(codes, ref):
    import futu

    ctx = futu.OpenQuoteContext(host=opend.HOST, port=opend.PORT)
    try:
        quotes = opend.query(ctx, [ref])[0] if ref else {}
        out = {}
        for c in codes:
            fc = opend.futu_code(c)
            ret, _ = ctx.subscribe(
                [fc],
                [futu.SubType.RT_DATA],
                subscribe_push=False,
                session=futu.Session.RTH,
            )
            if ret:
                continue
            for _ in range(3):
                ret, data = ctx.get_rt_data(fc)
                if not ret and len(data):
                    out[c] = minutes(c, data.to_dict("records"))
                    break
                time.sleep(0.5)
        return quotes, out
    finally:
        ctx.close()


def fetch(codes, ref, python):
    result = subprocess.run(
        [python, "-m", "tickerlight.intraday"],
        input=json.dumps([codes, ref]),
        capture_output=True,
        text=True,
        timeout=45,
        check=True,
    )
    for line in reversed(result.stdout.splitlines()):
        if line.startswith("TL_MIN "):
            return json.loads(line[7:])
    return {}, {}


def enrich(q, series):
    if not series or not q.get("ts"):
        return
    c = q["code"]
    day = market.local(c, q["ts"]).date()
    points = {
        r[0] // 60: r
        for r in series
        if r[0] <= q["ts"] and market.local(c, r[0]).date() == day
    }
    if not points:
        return
    # Keep the authoritative snapshot. Never infer increments across volume sources.
    q["minute_volume"] = {
        m: row[2] - points[m - 1][2] for m, row in points.items() if m - 1 in points
    }
    for r in q["history"]:
        points.setdefault(r[0] // 60, r)
    points[q["ts"] // 60] = q["history"][-1]
    q["history"] = [v for _, v in sorted(points.items())][-400:]


if __name__ == "__main__":
    codes, ref = json.load(sys.stdin)
    print(
        "TL_MIN "
        + json.dumps(
            worker(
                [market.symbol(c) for c in codes[:4]],
                market.symbol(ref) if ref else None,
            ),
            allow_nan=False,
        ),
        flush=True,
    )
