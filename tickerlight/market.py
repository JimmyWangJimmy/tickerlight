"""Read-only snapshot ingestion and deterministic minute replay."""

import json
import math
import random
import re
from datetime import datetime, timedelta
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

ZONES = {
    "us": "America/New_York",
    "hk": "Asia/Hong_Kong",
    "sh": "Asia/Shanghai",
    "sz": "Asia/Shanghai",
}
CATALOG = {
    "usNVDA": ("英伟达", 138.20),
    "usAAPL": ("苹果", 223.30),
    "hk00700": ("腾讯控股", 418.40),
    "sh600519": ("贵州茅台", 1510.0),
    "sz300750": ("宁德时代", 252.42),
    "usTSLA": ("特斯拉", 269.77),
    "hk09988": ("阿里巴巴", 119.40),
    "usMSFT": ("微软", 430.18),
    "usAMD": ("超威半导体", 160.45),
    "hk01810": ("小米集团", 40.52),
    "sh601318": ("中国平安", 52.05),
    "sz002594": ("比亚迪", 285.77),
    "usQQQ": ("纳指100ETF", 500.0),
}


def symbol(raw):
    code = str(raw).strip().replace(".", "").upper()
    if code.isalpha() and not code.startswith("US"):
        code = "US" + code
    if not re.fullmatch(r"US[A-Z]{1,5}|HK[0-9]{5}|HK800000|(?:SH|SZ)[0-9]{6}", code):
        raise ValueError("请输入 US.NVDA、HK.00700、SH.600519 或 SZ.300750")
    return code[:2].lower() + code[2:]


def local(code, ts):
    return datetime.fromtimestamp(ts, ZoneInfo(ZONES[code[:2]]))


def session(code, dt):
    if dt.weekday() >= 5:
        return None
    m = dt.hour * 60 + dt.minute
    periods = {"us": [(570, 960)], "hk": [(570, 720), (780, 960)]}
    for a, b in periods.get(code[:2], [(570, 690), (780, 900)]):
        if a <= m < b:
            return dt.date(), a
    return None


PROVIDERS = {
    "demo": "演示回放",
    "opend": "富途 OpenD",
    "tencent": "腾讯财经",
    "mixed": "美港富途 + 沪深腾讯",
}


def provider(mode, code):
    if mode == "mixed":
        return "opend" if code[:2] in ("hk", "us") else "tencent"
    return mode


def status(q, now, delayed=False):
    if not q:
        return "offline"
    if q["demo"]:
        return "demo"
    if q.get("blocked"):
        return q["blocked"]
    c, t = q["code"], q["ts"]
    current = session(c, local(c, now))
    if not current:
        return "closed"
    if session(c, local(c, t)) != current or now - t < -15:
        return "stale"
    if now - t <= 120:
        return "fresh"
    return "delayed" if delayed and now - t <= 1200 else "stale"


def snapshot(c, name, last, prev, ts, volume, demo=False):
    if (
        not all(math.isfinite(x) and 0 < x < 1e12 for x in [last, prev, ts])
        or not 0 <= volume < 1e20
    ):
        raise ValueError("快照无效")
    return dict(
        code=c,
        name=name[:32],
        last=last,
        prev=prev,
        ts=int(ts),
        change=round(100 * (last / prev - 1), 4),
        demo=demo,
        volume=volume,
        history=[[int(ts), last, volume]],
    )


def decode(body, codes):
    result = {}
    for line in body.decode("gb18030", "replace").splitlines():
        key, _, raw = line.partition('="')
        c = key.removeprefix("v_")
        if c not in codes:
            continue
        f = raw.split("~")
        try:
            if f[2].split(".")[0] != c[2:] or not f[1]:
                continue
            dt = datetime.strptime(re.sub(r"\D", "", f[30]), "%Y%m%d%H%M%S")
            ts = dt.replace(tzinfo=ZoneInfo(ZONES[c[:2]])).timestamp()
            result[c] = snapshot(
                c, f[1], float(f[3]), float(f[4]), ts, int(float(f[6]))
            )
            start, high, low = map(float, (f[5], f[33], f[34]))
            if (
                0
                < low
                <= min(start, result[c]["last"])
                <= max(start, result[c]["last"])
                <= high
                < 1e12
            ):
                result[c].update(open=start, high=high, low=low)
        except (IndexError, OverflowError, ValueError):
            continue
    return result


def fetch(url):
    with urlopen(
        Request(url, headers={"User-Agent": "TickerLight/1.0"}), timeout=6
    ) as f:
        return f.read(512000)


def quotes(codes):
    return decode(fetch("https://qt.gtimg.cn/q=" + ",".join(map(symbol, codes))), codes)


def minutes(q, *, reader=None, us_session=False):
    c = symbol(q["code"])
    endpoint = "UsMinute" if us_session and c.startswith("us") else "minute"
    data = json.loads(
        (reader or fetch)(f"https://web.ifzq.gtimg.cn/appstock/app/{endpoint}/query?code=" + c)
    )
    source = data["data"][c]["data"]
    day = local(c, q["ts"])
    if source["date"] != day.strftime("%Y%m%d"):
        return []
    out = []
    for row in source["data"][:500]:
        if not isinstance(row, str):
            continue
        try:
            hm, price, volume, *_ = row.split()
            if not re.fullmatch(r"[0-9]{4}", hm):
                continue
            dt = day.replace(hour=int(hm[:2]), minute=int(hm[2:]), second=0)
            t = int(dt.timestamp())
            value, cumulative = float(price), int(float(volume))
        except (ValueError, OverflowError):
            continue
        if (
            t <= q["ts"]
            and 0 < value < 1e10
            and 0 <= cumulative < 1e18
            and (not out or t > out[-1][0])
        ):
            out.append([t, value, cumulative])
    return out


def merge(q, old, history=()):
    c = q["code"]
    if old and local(c, old["ts"]).date() == local(c, q["ts"]).date():
        history = old["history"]
    # Keep at most one point per exchange minute, using the latest snapshot.
    points = {row[0] // 60: row for row in history if row[0] <= q["ts"]}
    points[q["ts"] // 60] = q["history"][-1]
    q["history"] = list(points.values())[-400:]
    return q


def replay(code, cursor):
    name, base = CATALOG.get(code, (code[2:], 100.0))
    seed = sum(ord(x) * (n + 2) for n, x in enumerate(code))
    rng = random.Random(seed)
    index = list(CATALOG).index(code) if code in CATALOG else seed
    direction = [1, -1, 1, -1, 1, -1, 1][index % 7]
    start = datetime(2025, 3, 18, 9, 30, tzinfo=ZoneInfo(ZONES[code[:2]]))
    volume = 0
    rows = []
    for i in range(cursor + 1):
        noise = rng.uniform(-0.15, 0.15)
        trend = 0.018 * i + 0.28 * math.sin(i / 6 + index) + 0.11 * math.cos(i / 2.4)
        spike = max(0, min(1, (i - 60 - (index * 17) % 30) / 5))
        pct = direction * (trend + 1.17 * spike + noise) * (1 - 0.14 * (index % 5))
        volume += int(rng.uniform(40, 250) * (3 if 0 < spike < 1 else 1))
        rows.append(
            [
                int((start + timedelta(minutes=i)).timestamp()),
                round(base * (1 + pct / 100), 2),
                volume,
            ]
        )
    ts, price, volume = rows[-1]
    q = snapshot(code, name, price, base, ts, volume, True)
    q["history"] = rows
    return q


def metrics(q):
    rows = q["history"][-21:]
    pairs = [(a, b) for a, b in zip(rows, rows[1:]) if b[0] - a[0] <= 100]
    sizes = [max(0, b[2] - a[2]) for a, b in pairs]
    avg = sum(sizes[:-1]) / max(1, len(sizes) - 1)
    activity = sizes[-1] / avg if len(sizes) >= 5 and avg else None
    changes = [(b[1] / a[1] - 1) * 100 for a, b in pairs[-10:]]
    vol = (
        math.sqrt(sum(x * x for x in changes) / len(changes))
        if len(changes) >= 3
        else None
    )
    base = next((v for t, v, _ in reversed(rows) if 270 <= q["ts"] - t <= 330), None)
    return dict(
        activity=activity,
        volatility=vol,
        move=(q["last"] / base - 1) * 100 if base else None,
    )
