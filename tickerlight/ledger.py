"""A bounded, read-only point-in-time data contract. No model or network dependency."""

import hashlib
import json
import math
from datetime import date

from . import intraday, market, opend
from .dialogue import relevant, terms
from .engine import check

SCHEMA = "tickerlight.observations/1"
VENUES = {
    "us": ("US", "USD", "美股"),
    "hk": ("HK", "HKD", "港股"),
    "sh": ("CN", "CNY", "沪市"),
    "sz": ("CN", "CNY", "深市"),
}
STATES = {
    "demo": "演示",
    "fresh": "盘中",
    "closed": "休市",
    "break": "午休",
    "stale": "过期",
    "delayed": "延迟",
    "halted": "停牌",
    "unknown": "状态未知",
    "offline": "无报价",
    "denied": "无权限",
    "future": "时点不符",
    "conflict": "数据冲突",
}
READY = {"demo", "fresh", "closed", "break"}


def digest(value):
    raw = json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()


def number(x):
    return type(x) in (int, float) and -1e20 < x < 1e20 and math.isfinite(x)


def block(c, t):
    dt = market.local(c, t)
    if not intraday.regular(c, dt):
        return None
    return dt.date().isoformat(), 2 if not c.startswith("us") and dt.hour >= 13 else 1


def regular_cutoff(c, t):
    """Quotes may keep ticking in a recess, while regular bars stop on the bell."""
    dt = market.local(c, t)
    minute = dt.hour * 60 + dt.minute
    close = 900 if c[:2] in ("sh", "sz") else 960
    if not c.startswith("us") and minute < 780:
        close = 720 if c.startswith("hk") else 690
    bell = dt.replace(hour=close // 60, minute=close % 60, second=0, microsecond=0)
    return min(t, int(bell.timestamp()))


def stamp(c, t):
    return market.local(c, t).strftime("%m/%d %H:%M %Z") if t else "—"


def item(code, provider, event, at, **fields):
    return dict(
        code=code,
        provider=provider,
        event_at=event,
        known_at=at,
        fetched_at=at,
        **fields,
    )


def collect(
    state, *, news=None, financials=None, received=None, proxies=None, asof=None
):
    """Capture a minimal portable input. Unknown first-seen times use capture, never publication."""
    mode = state["source"]
    now = int(state["now"])
    check(mode in market.PROVIDERS)
    rows = []
    watches = {r["code"] for r in state["rows"]}
    for q in [*state["rows"], *(proxies or [])]:
        c = market.symbol(q["code"])
        if any(row["code"] == c for row in rows):
            continue
        src = market.provider(mode, c)
        is_proxy = c not in watches
        seen = (received or {}).get(c, {})
        t = q.get("ts")
        err = q.get("error")
        quote = item(
            c,
            src,
            t,
            q.get("received_at") or now,
            last=q.get("last"),
            prev=q.get("prev"),
            state=q.get("state", "unknown"),
            error="denied" if err == opend.DENIED else "offline" if err else "",
        )
        points = []
        volumes = q.get("minute_volume")
        previous = None
        for ts, p, total in q.get("history", [])[-400:]:
            v = volumes.get(ts // 60) if volumes is not None else None
            if (
                volumes is None
                and previous
                and ts // 60 - previous[0] // 60 == 1
                and total >= previous[2]
            ):
                v = total - previous[2]
            points.append([ts, p, v])
            previous = ts, p, total
        # Enriched bars may contain the latest quote. Use the later receipt
        # as the conservative availability of this assembled series.
        tape = item(
            c,
            src,
            points[-1][0] if points else None,
            max(quote["fetched_at"], seen.get("tape", now)),
            kind=q.get("minute_kind") or ("演示" if src == "demo" else "快照"),
            adjustment="原始报价",
            points=points,
        )
        stories = []
        for ref in (news or {}).get(c, [])[:10] if mode != "demo" else []:
            stories.append(
                item(
                    c,
                    "headline",
                    ref["ts"],
                    ref.get("received_at", now),
                    site=ref["site"],
                    title=ref["title"],
                    link=ref["link"],
                )
            )
        filings = []
        if src == "opend" or mode == "mixed":
            for f in (financials or {}).get(c, [])[-6:]:
                filings.append(
                    item(
                        c,
                        "opend",
                        None,
                        seen.get("fin", now),
                        **{
                            k: f.get(k)
                            for k in (
                                "date",
                                "currency",
                                "sales",
                                "margin",
                                "eps",
                                "cash",
                            )
                        },
                    )
                )
        rows.append(
            dict(
                code=c,
                name=q.get("name", c[2:]),
                reference=is_proxy,
                quote=quote,
                tape=tape,
                requests={
                    k: seen[k]
                    for k in ("news", "finance")
                    if k in seen and mode != "demo"
                },
                news=stories,
                filings=filings,
            )
        )
    return dict(
        schema=SCHEMA,
        source=mode,
        captured_at=now,
        asof=int(asof) if asof is not None else now,
        rows=rows,
    )


def available(entry, cutoff):
    return (
        all(
            number(entry.get(k)) and 0 < entry[k] <= cutoff
            for k in ("known_at", "fetched_at")
        )
        and entry["known_at"] >= entry["fetched_at"]
    )


def normalize(packet):
    """Fail closed on inconsistent records and never use an unobserved future item."""
    mode = packet["source"]
    cutoff = packet["asof"]
    check(
        packet["schema"] == SCHEMA
        and mode in market.PROVIDERS
        and type(cutoff) is int
        and 0 < cutoff <= packet["captured_at"] < 4102444800,
        "快照版本或截止时间无效",
    )
    check(1 <= len(packet["rows"]) <= 20, "单次最多 20 个标的")
    result = {}
    for row in packet["rows"]:
        c = market.symbol(row["code"])
        check(c not in result, "重复标的，请先核对来源")
        src = market.provider(mode, c)
        group, currency, venue = VENUES[c[:2]]
        q = row["quote"]
        tape = row["tape"]
        t = q.get("event_at")
        state = q.get("state", "unknown")
        warns = []
        if (
            q["code"] != c
            or q["provider"] != src
            or state not in STATES
            or (state == "demo") != (mode == "demo")
        ):
            state = "conflict"
        elif q.get("error"):
            state = "denied" if q["error"] == "denied" else "offline"
        elif not t:
            state = "offline"
        elif not available(q, cutoff) or not number(t) or not 0 < t <= q["known_at"]:
            state = "future"
        elif not all(number(q.get(k)) and 0 < q[k] < 1e12 for k in ("last", "prev")):
            state = "conflict"
        elif state in READY and mode != "demo":
            dt = market.local(c, cutoff)
            age = cutoff - t
            if state == "fresh" and (
                age > 120
                or not market.session(c, dt)
                or market.session(c, dt) != market.session(c, market.local(c, t))
            ):
                state = "stale"
            elif state == "closed":
                minutes = dt.hour * 60 + dt.minute
                if age > 4 * 86400 or (market.session(c, dt) and age > 120):
                    state = "stale"
                elif (
                    c[:2] != "us"
                    and dt.date() == market.local(c, t).date()
                    and (720 if c.startswith("hk") else 690) <= minutes < 780
                ):
                    state = "break"
        ok = state in READY
        x = result[c] = dict(
            code=c,
            name=str(row["name"])[:32],
            group=group,
            venue=venue,
            currency=currency,
            zone=market.ZONES[c[:2]],
            provider=market.PROVIDERS[src],
            volume_unit="演示量"
            if src == "demo"
            else "手"
            if src == "tencent" and group == "CN"
            else "股"
            if src == "opend"
            else "源口径",
            reference=row["reference"],
            state=state,
            status=STATES[state],
            eligible=ok,
            issues=warns,
            points=[],
            news=[],
            filing=None,
            at=t if ok else None,
            received=q["fetched_at"] if ok else None,
            change=None,
            kind=None,
            missing=None,
            price=None,
        )
        if not ok:
            warns.append(STATES[state] + "，停止推断")
            continue
        x.update(
            price=q["last"],
            prev=q["prev"],
            change=round(100 * (q["last"] / q["prev"] - 1), 4),
        )
        valid = {}
        if (
            tape["code"] != c
            or tape["provider"] != src
            or tape["adjustment"] != "原始报价"
        ):
            warns.append("分钟来源或复权冲突")
        elif not available(tape, cutoff):
            warns.append("分钟尚不可知")
        else:
            for ts, price, v in tape["points"][:400]:
                if (
                    not number(ts)
                    or not 0 < ts <= min(t, tape["known_at"])
                    or not number(price)
                    or price <= 0
                    or not block(c, ts)
                    or market.local(c, ts).date() != market.local(c, t).date()
                ):
                    warns.append("排除无效或异时分钟")
                    continue
                m = int(ts // 60)
                if m in valid and (valid[m][1] != price or valid[m][2] != v):
                    warns.append("同分钟价量冲突")
                    valid.clear()
                    break
                valid[m] = [ts, price, v if number(v) and v >= 0 else None]
            if valid:
                x["kind"] = tape["kind"]
                x["bar_received"] = tape["fetched_at"]
                x["points"] = [valid[m] for m in sorted(valid)]
                first = market.local(c, min(valid) * 60)
                start = min(valid) - first.hour * 60 - first.minute + 571
                x["missing"] = sum(
                    1
                    for m in range(start, max(valid) + 1)
                    if m not in valid
                    and block(c, m * 60)
                    and (
                        c.startswith("us")
                        or market.local(c, m * 60).strftime("%H:%M") != "13:00"
                    )
                )
                if x["missing"]:
                    warns.append(f"缺 {x['missing']} 分钟")
        if len(valid) < 2:
            warns.append("分时样本不足")
        if valid and regular_cutoff(c, t) - x["points"][-1][0] > 120:
            warns.append("分时落后常规交易时段超过 2 分钟，暂停量价推断")
            x["points"] = []
        if src != "demo":
            for entry in row["news"][:10]:
                if (
                    entry["code"] != c
                    or entry["provider"] != "headline"
                    or not available(entry, cutoff)
                    or not 0 < entry["event_at"] <= entry["known_at"]
                ):
                    continue
                title, site = entry["title"], entry["site"]
                if not relevant(
                    [(title, entry["link"], entry["event_at"], site)],
                    terms(c, x["name"]),
                    cutoff,
                ) or any(
                    a["link"] == entry["link"] or a["title"] == title for a in x["news"]
                ):
                    continue
                x["news"].append(
                    dict(
                        title=title,
                        site=site[:32],
                        link=entry["link"],
                        ts=entry["event_at"],
                        received=entry["fetched_at"],
                        after=entry["event_at"] > t,
                    )
                )
            x["news"] = sorted(x["news"], key=lambda n: -n["ts"])[:3]
        if src == "opend" or mode == "mixed":
            for f in row["filings"][-6:]:
                if (
                    f["code"] != c
                    or f["provider"] != "opend"
                    or not available(f, cutoff)
                    or not number(f["sales"])
                ):
                    continue
                try:
                    day = date.fromisoformat(f["date"][:10])
                except (TypeError, ValueError):
                    continue
                if day <= market.local(c, cutoff).date() and (
                    not x["filing"] or x["filing"]["period"] < day.isoformat()
                ):
                    x["filing"] = dict(
                        period=day.isoformat(),
                        sales=f["sales"],
                        currency=f["currency"],
                        received=f["fetched_at"],
                    )
        status = {}
        for k, label in [("news", "资讯"), ("finance", "财报")]:
            seen_at, attempt = row.get("requests", {}).get(k, (0, "pending"))
            if seen_at > cutoff:
                attempt = "pending"
            if mode == "demo":
                status[k] = "演示不查询" + label
            elif k == "finance" and mode == "tencent":
                status[k] = "当前来源未启用财报"
            elif x["news"] if k == "news" else x["filing"]:
                status[k] = label + (
                    "来自缓存，最近刷新失败" if attempt == "failed" else "已核对"
                )
            else:
                status[k] = label + {
                    "denied": "未授权",
                    "failed": "获取失败",
                    "pending": "尚未查询",
                    "empty": "未返回匹配项",
                    "ok": "无合格记录",
                }.get(attempt, "未知")
        x["availability"] = status
        x["issues"] = list(dict.fromkeys(warns))
    return result
