"""Local read-only attention queue. No account access, orders or model decisions."""

import json
import os
import re
import statistics
import threading
import time
from pathlib import Path

from . import market, intraday
from .dialogue import relevant, terms
from .engine import check, uid
from .terminal import Scene, A, L, G, B, label, pct, region, short, unit

MATERIAL = re.compile(
    r"财报|业绩|净利|盈利预警|营收|回购|增持|减持|并购|收购|监管|调查|诉讼|禁令|处罚|获批|中标|签约|停产|召回|下调指引|上调指引|分红|配股|发债|earnings|guidance|buyback|acquisition",
    re.I,
)
TTL = 86400


def hm(c, t):
    return market.local(c, t).strftime("%H:%M")


def change(x, y):
    return 100 * (x / y - 1)


def session_points(q):
    c = q["code"]
    day = market.local(c, q["ts"]).date()
    end = 960 if c[:2] in ("us", "hk") else 900
    out = []
    for t, p, v in q["history"]:
        dt = market.local(c, t)
        if (
            dt.date() == day
            and t <= q["ts"]
            and (market.session(c, dt) or dt.hour * 60 + dt.minute == end)
        ):
            out.append([t, p, v])
    return out


def recap(q, now):
    if q["state"] != "closed" or q.get("error"):
        return False
    c = q["code"]
    dt = market.local(c, now)
    close = dt.replace(
        hour=16 if c[:2] in ("us", "hk") else 15, minute=0, second=0, microsecond=0
    ).timestamp()
    return (
        dt.weekday() < 5
        and close + 600 <= now
        and close - 60 <= q["ts"] <= min(now, close + 5400)
    )


def impulse(q, points):
    """Use completed consecutive exchange minutes only for volume comparisons."""
    c = q["code"]
    rows = points[-22:]
    if len(rows) < 6 or rows[-1][0] != q["ts"]:
        return None, None

    def adjacent(seq):
        return all(
            b[0] // 60 - a[0] // 60 == 1 and 0 < b[0] - a[0] <= 100
            for a, b in zip(seq, seq[1:])
        )

    if not adjacent(rows[-6:]) or not 270 <= rows[-1][0] - rows[-6][0] <= 330:
        return None, None
    move = change(rows[-1][1], rows[-6][1])
    dt = market.local(c, q["ts"])
    m = dt.hour * 60 + dt.minute
    if (
        len(rows) < 22
        or not adjacent(rows)
        or m >= (955 if c[:2] in ("hk", "us") else 895)
        or (c[:2] != "us" and (685 if c[:2] != "hk" else 715) <= m < 780)
    ):
        return move, None
    if "minute_volume" in q:
        volumes = [q["minute_volume"].get(t // 60) for t, _, _ in rows[1:-1]]
    else:
        volumes = [b[2] - a[2] for a, b in zip(rows, rows[1:-1])]
    if any(v is None or v < 0 for v in volumes):
        return move, None
    baseline = statistics.median(volumes[:-1])
    return move, volumes[-1] / baseline if baseline else None


def reaction(c, ts, points):
    # A price must be observed strictly before publication. Never bridge lunch or a halt.
    period = market.session(c, market.local(c, ts))
    valid = [
        (t, p)
        for t, p, *_ in points
        if period and market.session(c, market.local(c, t)) == period
    ]
    # Exclude the entire publication minute, whose bar may include later trades.
    before = [r for r in valid if r[0] // 60 == ts // 60 - 1]
    if not before:
        return []
    t0, p0 = before[-1]
    out = [[0, t0, p0, 0]]
    for minutes in (5, 15, 30):
        after = [r for r in valid if 0 <= r[0] - ts - minutes * 60 <= 75]
        if not after:
            continue
        t, p = after[0]
        span = [r[0] for r in valid if t0 <= r[0] <= t]
        if all(b - a <= 100 for a, b in zip(span, span[1:])):
            out.append([minutes, t, p, round(change(p, p0), 4)])
    return out if len(out) > 1 else []


NOISE = re.compile(
    "【视频】|技术分析丨|个股异动解读|测评|试驾|抽奖|广告推广|限时优惠|股价预测|续航.{0,8}公里|座布局|搭载.{0,8}电池|券商聚焦|维持.{0,8}评级"
)


def matches(q, items, now):
    c = q["code"]
    result = relevant(
        [
            (r["title"], r["link"], r["ts"], r["site"])
            for r in items
            if r.get("link")
            and not NOISE.search(r["title"])
            and market.local(c, q["ts"]).date() == market.local(c, r["ts"]).date()
            and r["ts"] <= q["ts"]
        ],
        terms(c, q["name"]),
        now,
        limit=10,
    )
    # Prefer a time that is actually inside the trading session. Never present
    # an after-close story as evidence for an earlier move.
    return sorted(
        result,
        key=lambda x: (
            not bool(market.session(c, market.local(c, x["ts"]))),
            bool(re.search("券商聚焦|技术分析|看好评级|维持评级", x["title"])),
            -x["ts"],
        ),
    )


def news_line(c, refs):
    if not refs:
        return "暂未匹配到当日相关标题，涨跌原因待核实。"
    r = refs[0]
    return f"相关报道 · {hm(c, r['ts'])} {r['site']}《{r['title']}》。仅核对标题，不能据此判断涨跌原因。"


def make_report(q, points, refs, kind, reason, score, mode, now, proxy=None):
    c = q["code"]
    close = kind == "收盘复盘"
    value = q["change"]
    local = market.local(c, q["ts"])
    stamp = local.strftime("%m/%d %H:%M")
    source = f"{q['provider']} · {stamp} {local.tzname()} · {'收盘复盘' if close else '盘中快照'}"
    headline = f"{label(q)} {pct(value)}"
    facts = [f"{q['name']}报 {q['last']:g} {unit(c)}，较昨收 {pct(value)}。"]
    if (
        proxy
        and proxy.get("blocked") in (None, "closed")
        and abs(proxy["ts"] - q["ts"]) <= (1200 if close else 120)
        and (close or market.status(proxy, now) == "fresh")
    ):
        gap = value - proxy["change"]
        reason2 = (
            f"{'落后' if gap < 0 else '领先'}{proxy['name']} {abs(gap):.2f} 个百分点"
        )
        facts.append(f"{proxy['name']} {pct(proxy['change'])}，个股{reason2}。")
        if close:
            reason = reason2
    if points:
        high = max(points, key=lambda r: r[1])
        low = min(points, key=lambda r: r[1])
        facts.append(
            f"日内采样区间 {low[1]:g}–{high[1]:g}，距 {hm(c, high[0])} 高点 {pct(change(q['last'], high[1]))}。"
        )
    if not close:
        facts.insert(
            0,
            reason
            + "。"
            + (
                "分钟量取上一完整分钟，和此前 19 分钟的中位数比较。"
                if kind == "量价异动"
                else ""
            ),
        )
    pin = None
    study = []
    if refs:
        r = refs[0]
        pin = r["ts"]
        study = reaction(c, pin, points)
    facts.append(news_line(c, refs))
    if close and not reason:
        reason = (
            f"距采样高点 {pct(change(q['last'], high[1]))}"
            if value < 0
            else f"较采样低点 {pct(change(q['last'], low[1]))}"
        )
    series = [[int(t), p] for t, p, *_ in points]
    return dict(
        id=uid(),
        code=c,
        name=label(q),
        ts=now,
        quote=q["ts"],
        mode=mode,
        source=source,
        kind=kind,
        reason=reason,
        headline=headline,
        answer="\n".join(facts),
        score=score,
        refs=refs[:1],
        series=series,
        study=study,
        pin=pin,
        change=value,
        last=q["last"],
        prev=q["prev"],
        skipped=False,
    )


def narration(r):
    c = r["code"]
    dt = market.local(c, r["quote"])
    when = f"{dt.month}月{dt.day}日"
    if r["kind"] != "收盘复盘":
        when += f"{dt.hour}点{dt.minute}分的快照。"
    delta = r["change"]
    direction = "上涨" if delta > 0 else "下跌" if delta < 0 else "持平"
    move = direction + (f"{abs(delta):.2f}%" if delta else "")
    text = f"{when}{r['kind']}。{r['name']}报{r['last']:g}{unit(c)}，较昨收{move}。{r['reason']}。"
    if r["pin"]:
        t = market.local(c, r["pin"])
        text += (
            f"{t.hour}点{t.minute}分，{r['refs'][0]['site']}报道，"
            + short(r["refs"][0]["title"], 29)
            + "。"
        )
        points = reaction(c, r["pin"], r["series"])
        if points:
            m, _, _, x = points[-1]
            text += (
                f"约{m}分钟后，比发布前"
                + (f"{'低' if x < 0 else '高'}{abs(x):.2f}%" if x else "持平")
                + "。"
            )
        text += "不能据此判断因果。"
    return text + "按住机身按钮，可以继续问。"


def draw(item, invert, study=False):
    c = item["code"]
    sc = Scene("RAD", invert)
    data = item["series"]
    ref = next(iter(item["refs"]), None)
    title = item["name"] + " · " + ("消息前后" if study else item["kind"])
    if study:
        rows = item["study"]
        for i, (m, t, p, x) in enumerate(rows):
            y = 32 + i * 22
            sc.text(6, y, "发布前" if not m else f"+{m} 分钟", 11, A if not m else L)
            sc.text(89, y, hm(c, t), 10, L, True)
            sc.text(162, y, f"{p:g}", 13, right=True)
            sc.text(234, y, pct(x) if m else "基准", 12, sc.hue(x), True)
        return sc.finish(
            title,
            hm(c, item["pin"]) + " 发布",
            short(ref["site"], 8) + " · 时间相邻不代表因果",
            "",
        )
    sc.text(5, 34, f"{item['last']:g}", 19)
    sc.text(235, 34, pct(item["change"]), 17, sc.hue(item["change"]), True)
    if data:
        ts = [t // 60 for t, p in data]
        values = [p for t, p in data]
        lo, hi = min(values), max(values)
        for y in (52, 70, 88):
            sc.line(5, y, 235, y, G)
        if lo < item["prev"] < hi:
            y = 88 - 36 * (item["prev"] - lo) / (hi - lo)
            for i in range(6, 230, 6):
                sc.line(i, y, i + 2, y, L)
        axis = intraday.axis(c, ts)
        sc.plot(values, 6, 52, 227, 36, B, ts=axis)
        pin = item["pin"]
        if (
            pin
            and ts[0] <= pin // 60 <= ts[-1]
            and ts[-1] > ts[0]
            and any(abs(t - pin) < 90 for t, p in data)
        ):
            tick = intraday.axis(c, [ts[0], pin // 60])[-1]
            x = 6 + 227 * (tick - axis[0]) / (axis[-1] - axis[0])
            sc.line(x, 52, x, 90, A)
            sc.rect(x - 2, 49, 5, 5, A)
            sc.text(x + 5 if x < 199 else x - 5, 56, hm(c, pin), 9, A, x >= 199)
    sc.text(5, 102, short(item["reason"], 21), 11)
    foot = (
        (hm(c, item["pin"]) + " " + short(ref["title"], 15))
        if ref
        else "按住 G0 追问 · 无相关报道"
    )
    return sc.finish(
        title, market.local(c, item["quote"]).strftime("%m/%d %H:%M"), foot, ""
    )


class Radar:
    def __init__(self, rt, path):
        self.rt = rt
        self.path = Path(path).with_name("radar.json") if path else None
        self.items = []
        self.auto = True
        self.last_push = 0
        self.since = {}
        self.error = ""
        self.last_touch = time.time()
        self.started = time.time()
        if self.path and self.path.exists():
            try:
                data = json.loads(self.path.read_text())
                self.auto = data["auto"]
                self.last_push = data["last_push"]
                self.items = [
                    r for r in data["items"] if 0 <= time.time() - r["ts"] < TTL
                ][:24]
            except (ValueError, KeyError, TypeError, OSError):
                self.error = "上次观察记录无法读取"

    def save(self):
        if not self.path:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        tmp = self.path.with_suffix(".tmp")
        with tmp.open("w") as f:
            os.fchmod(f.fileno(), 0o600)
            json.dump(
                dict(auto=self.auto, last_push=self.last_push, items=self.items),
                f,
                ensure_ascii=False,
                allow_nan=False,
            )
        os.replace(tmp, self.path)

    def available(self, now):
        cfg = self.rt.e.cfg
        return [
            r
            for r in self.items
            if not r["skipped"]
            and 0 <= now - r["ts"] < TTL
            and r["mode"] == cfg["source"]
            and r["code"] in cfg["watch"]
        ]

    def view(self):
        with self.rt.lock:
            now = time.time()
            rows = []
            for r in self.available(now):
                d = {
                    k: r[k]
                    for k in (
                        "id",
                        "kind",
                        "headline",
                        "reason",
                        "source",
                        "quote",
                        "change",
                        "code",
                    )
                }
                vs = r["series"]
                d["plot"] = [p for t, p in vs[:: max(1, len(vs) // 68)]] + [vs[-1][1]]
                d["review"] = r.get("review")
                d["news"] = r["refs"][0]["title"] if r["refs"] else ""
                rows.append(d)
            cfg = self.rt.e.cfg
            return dict(
                auto=self.auto, quiet=cfg["quiet"], error=self.error, items=rows
            )

    def control(self, data):
        if "auto" in data:
            check(type(data["auto"]) is bool)
            self.auto = data["auto"]
            if not self.auto and (self.rt.desk.live() or {}).get("auto"):
                self.rt.desk.dismiss()
            self.save()
        else:
            r = next(
                (r for r in self.available(time.time()) if r["id"] == data.get("id")),
                None,
            )
            check(r, "汇报已过期，请刷新")
            if data.get("play") is True:
                self.rt.voice.announce(r, narration(r), data.get("boost") is True)
            elif data.get("skip") is True:
                r["skipped"] = True
                if (self.rt.desk.context or {}).get("report") == r["id"]:
                    self.rt.desk.dismiss()
                self.save()
            else:
                self.show(r)
        return dict(ok=True)

    def attach_news(self, now):
        # Enrich an already verified snapshot even if the current feed is offline.
        # Only pre-snapshot headlines can be pinned. Never trigger a second alert.
        dirty = False
        for r in self.available(now):
            if r["kind"] != "收盘复盘":
                continue
            c = r["code"]
            bad = r["refs"] and NOISE.search(r["refs"][0]["title"])
            if r["refs"] and not bad:
                continue
            q = dict(code=c, name=market.CATALOG.get(c, (r["name"],))[0], ts=r["quote"])
            refs = matches(q, self.rt.terminal.headlines.get(c, []), now)
            if not refs and not bad:
                continue
            pin = refs[0]["ts"] if refs else None
            r.update(
                refs=refs[:1],
                pin=pin,
                study=reaction(c, pin, r["series"]) if pin else [],
                answer=r["answer"].rsplit("\n", 1)[0] + "\n" + news_line(c, refs),
            )
            dirty = True
        if dirty:
            self.save()

    def scan(self, s):
        now = s["now"]
        mode = s["source"]
        rt = self.rt
        old = len(self.items)
        self.items = [r for r in self.items if 0 <= now - r["ts"] < TTL]
        if old != len(self.items):
            self.save()
        if mode == "demo":
            return
        self.attach_news(now)
        ranked = {}
        for q in s["rows"]:
            c = q["code"]
            close = recap(q, now)
            token = (mode, c)
            if q["state"] != "fresh" or q.get("error"):
                self.since.pop(token, None)
                if not close:
                    continue
            if not q.get("ts"):
                continue
            dt = market.local(c, q["ts"])
            points = session_points(q)
            if len(points) < 2:
                continue
            refs = matches(q, rt.terminal.headlines.get(c, []), now)
            kind = "收盘复盘"
            reason = ""
            day = dt.date()
            if close:
                if (
                    now - self.started < 40
                    or len(points) < 20
                    or not 0 <= q["ts"] - points[-1][0] <= 5400
                ):
                    continue
                group = "close" + region(c)
                score = abs(q["change"]) + min(1, len(points) / 300) + bool(refs) * 0.6
                previous = next(
                    (
                        r
                        for r in self.items
                        if r["mode"] == mode
                        and r["kind"] == kind
                        and region(r["code"]) == region(c)
                        and market.local(c, r["quote"]).date() == day
                    ),
                    None,
                )
                if previous:
                    continue
            else:
                period = market.session(c, dt)
                first, prev, last_session = self.since.get(token, (now, 0, None))
                if (
                    not period
                    or period != last_session
                    or not 0 <= q["ts"] - prev <= 120
                ):
                    self.since[token] = (now, q["ts"], period)
                    continue
                if q["ts"] <= prev:
                    continue
                self.since[token] = (first, q["ts"], period)
                if any(
                    r["mode"] == mode and r["code"] == c and now - r["ts"] < 1800
                    for r in self.items
                ):
                    continue
                group = "live"
                move, volume = impulse(q, points)
                refs = [r for r in refs if now - r["ts"] <= 3600]
                material = next(
                    (
                        r
                        for r in refs
                        if first <= r["ts"]
                        and now - r["ts"] <= 900
                        and MATERIAL.search(r["title"])
                        and not any(
                            x["refs"] and x["refs"][0]["title"] == r["title"]
                            for x in self.items
                        )
                    ),
                    None,
                )
                score = 0
                if (
                    move is not None
                    and q["ts"] >= first + 300
                    and (
                        abs(move) >= 1 or (abs(move) >= 0.45 and volume and volume >= 3)
                    )
                ):
                    kind = "量价异动" if volume and volume >= 3 else "短线异动"
                    reason = f"约5分钟 {pct(move)}"
                    if kind == "量价异动":
                        reason += f" · 分钟量 {volume:.1f} 倍"
                    score = (
                        10 + min(abs(move), 6) + (kind == "量价异动") * 2 + bool(refs)
                    )
                if material:
                    refs = [material]
                    if not score:
                        kind = "公司动态"
                        reason = "新报道 · " + short(material["title"], 15)
                    score = max(10, score) + 2
                if not score:
                    continue
            if group not in ranked or ranked[group]["score"] < score:
                ranked[group] = make_report(
                    q,
                    points,
                    refs,
                    kind,
                    reason,
                    score,
                    mode,
                    now,
                    rt.terminal.proxies.get(c)
                    if market.provider(mode, c) == "opend"
                    else None,
                )
        if not ranked:
            return
        new = sorted(ranked.values(), key=lambda x: -x["score"])
        # Stash the facts available at discovery. Later news/price changes
        # must not rewrite the evidence for a follow-up on that observation.
        packet = rt.journal.capture(s)
        token = rt.journal.keep(packet)
        for observation in new:
            observation["review"] = token
        self.items = (new + self.items)[:24]
        r = new[0]
        idle = (
            rt.voice.stage in ("idle", "off")
            and not rt.desk.live()
            and now - self.last_touch >= 45
        )
        # A late startup may create a recap in the inbox, but never pop up old news.
        eligible = (
            r["kind"] != "收盘复盘"
            or self.started < r["quote"]
            and now - r["quote"] < 1800
        )
        if (
            self.auto
            and eligible
            and idle
            and not s["quiet"]
            and not s["alert"]
            and now - self.last_push >= 900
        ):
            if rt.e.device.get("edge") == 1 and rt.e.device.get("connected"):
                rt.edge.gate(r)
            else:
                self.show(r, auto=True)
                self.last_push = now
        self.save()

    def show(self, r, study=False, auto=False):
        answer = r["answer"]
        title = r["kind"]
        c = r["code"]
        if study and r["pin"]:
            r = dict(r, study=reaction(c, r["pin"], r["series"]))
        if study and r["pin"] and r["kind"] != "收盘复盘":
            q = next(
                (q for q in self.rt.terminal.chart_view()["rows"] if q["code"] == c),
                None,
            )
            if (
                q
                and not q["error"]
                and q["state"] in ("fresh", "closed")
                and q["ts"] >= r["quote"]
            ):
                updated = reaction(c, r["pin"], session_points(q))
                if len(updated) > len(r["study"]):
                    r = dict(
                        r,
                        study=updated,
                        source=r["source"] + " · 追踪至 " + hm(c, updated[-1][1]),
                    )
        takeaway = ""
        if study:
            title = "消息前后"
            rows = r["study"]
            if rows:
                t = hm(c, r["pin"])
                first, last = rows[1][-1], rows[-1][-1]
                if len(rows) >= 3:
                    if first > 0 and last < 0:
                        takeaway = "先涨后跌，回到发布前价格下方"
                    elif first < 0 and last > 0:
                        takeaway = "先跌后涨，回到发布前价格上方"
                    elif all(x[3] > 0 for x in rows[1:]):
                        takeaway = "各观察点均高于发布前价格"
                    elif all(x[3] < 0 for x in rows[1:]):
                        takeaway = "各观察点均低于发布前价格"
                    elif first == last == 0 and all(x[3] == 0 for x in rows):
                        takeaway = "各观察点价格均未变化"

                answer = (
                    f"{t} 发布，以 {hm(c, rows[0][1])} 的 {rows[0][2]:g} 为基准。"
                    + "，".join(f"约 {m} 分钟后 {pct(x)}" for m, _, _, x in rows[1:])
                    + "。\n只比较同一交易时段内的连续采样，时间相邻不能证明因果。"
                )
            else:
                answer = (
                    "这份快照没有足够的连续采样，无法比较新闻前后。"
                    if r["refs"]
                    else "这份快照没有匹配到相关报道，无法比较新闻前后。"
                )
                study = False
        question = (
            r["name"] + " · " + takeaway
            if takeaway
            else r["headline"] + "　" + r["reason"]
        )
        if study:
            spoken = (
                r["name"]
                + "，"
                + (
                    takeaway + f"。约{rows[-1][0]}分钟后，{pct(rows[-1][-1])}。"
                    if takeaway
                    else answer.split("\n")[0]
                )
                + "仅供对照。"
            )
        elif title == "消息前后":
            spoken = answer
        else:
            spoken = title + "，" + r["headline"] + "，" + r["reason"] + "。"
            if r["refs"]:
                x = r["refs"][0]
                spoken += "同期标题，" + short(x["title"], 24) + "。不能确认因果。"
            else:
                spoken += "还没有匹配到相关报道。"

        spoken = (
            re.sub(r"(\d{2}):(\d{2})", r"\1点\2分", spoken)
            .replace("\n", " ")
            .replace("+", "正")
            .replace("-", "负")
        )
        scene = draw(r, self.rt.e.cfg["invert"], study)
        buttons = (
            ["消息后怎么走"]
            if r["refs"] and not study
            else ["展开汇报"]
            if study
            else ["成交量"]
        ) + ["相对强弱", "日内回撤"]
        if (
            self.available(time.time())
            and self.available(time.time())[-1]["id"] != r["id"]
        ):
            buttons.append("下一条")
        if r["kind"] == "收盘复盘" and not study:
            buttons.append("盘后消息")
        return self.rt.desk.present(
            scene,
            "RAD",
            c,
            title,
            answer,
            spoken,
            r["source"],
            r["refs"],
            {},
            question,
            report=r["id"],
            review=r.get("review")
            if r.get("review") in self.rt.journal.packets
            else None,
            auto=auto,
            next=buttons,
        )

    def request(self, text, ctx, named):
        items = self.available(time.time())
        r = next((r for r in items if r["id"] == ctx.get("report")), None)
        if re.search(
            "值得.{0,4}(关注|看|留意)|主动汇报|收盘复盘|今天复盘|盘后复盘|新发现|有什么异动|给我汇报|盯盘汇报|刚才.{0,3}汇报",
            text,
        ):
            options = [
                i
                for i in items
                if (i["kind"] == "收盘复盘" or "复盘" not in text)
                and (not named or i["code"] in named)
            ]
            if options:
                return self.show(options[0])
            return self.rt.desk.plain(
                "过去一天暂时没有满足条件的汇报。演示、延迟和失效行情不参与筛选。"
            )
        if not r or (named and named != [r["code"]]):
            return
        if ctx.get("title") == "盘后报道" and re.search(
            "(消息|新闻|报道|发布|事件).{0,6}(前后|之后|后|影响|反应)|后来怎么走", text
        ):
            return self.rt.desk.plain(
                "这条报道发布于收盘后。这份复盘没有覆盖其后的交易时段，无法比较。"
            )
        if (
            re.search(
                "盘后.{0,4}(消息|新闻|报道|动态)|收盘后.{0,4}(消息|新闻|报道|动态)",
                text,
            )
            and r["kind"] == "收盘复盘"
        ):
            c = r["code"]
            articles = matches(
                dict(code=c, name=r["name"], ts=time.time()),
                self.rt.terminal.headlines.get(c, []),
                time.time(),
            )
            later = [
                article
                for article in articles
                if article["ts"] > r["quote"]
                and market.local(c, article["ts"]).date()
                == market.local(c, r["quote"]).date()
            ]
            if later:
                x = max(later, key=lambda x: x["ts"])
                answer = f"{hm(c, x['ts'])} {x['site']}《{x['title']}》。报道晚于收盘快照，不能用作盘中涨跌的解释。"
                scene = Scene("RAD")
                for i in range(4):
                    scene.text(6, 33 + i * 21, x["title"][i * 18 : (i + 1) * 18], 12)
                scene.finish(
                    r["name"] + " · 盘后报道",
                    hm(c, x["ts"]),
                    short(x["site"], 8) + " · 晚于收盘",
                    "",
                )
                return self.rt.desk.present(
                    scene,
                    "RAD",
                    c,
                    "盘后报道",
                    answer,
                    "盘后报道。" + short(x["title"], 42),
                    r["source"],
                    [x],
                    {},
                    r["name"] + "盘后有什么消息？",
                    report=r["id"],
                    next=["展开汇报", "日内回撤"],
                )
            return self.rt.desk.plain("已查到的标题中，暂无这份复盘同日的盘后消息。")
        if re.search("下一条|还有什么|再来一条", text) and not re.search(
            "新闻|报道|消息|动态", text
        ):
            i = items.index(r) + 1
            if i < len(items):
                return self.show(items[i])
            return self.rt.desk.plain("已经是最后一条了。")
        if re.fullmatch(
            "(?:这[条个])?(?:先)?(?:略过|跳过|不感兴趣)(?:这条|吧|了)?[。！! ]*",
            text.strip(),
        ):
            self.control(dict(id=r["id"], skip=True))
            return self.rt.desk.plain("已略过这条汇报。")
        if re.search(
            "(消息|新闻|报道|发布|事件).{0,6}(前后|之后|后|影响|反应)|后来怎么走", text
        ):
            return self.show(r, study=True)
        if re.search(
            "展开汇报|展开这条|看看证据|为什么关注|为什么提醒|为什么[涨跌]|什么原因|^为什么[？?。]?$|具体说说",
            text,
        ):
            return self.show(r)

    def run(self):
        while True:
            time.sleep(5)
            try:
                with self.rt.lock:
                    self.scan(self.rt.terminal.chart_view(with_volume=True))
                    self.error = ""
            except Exception as exc:
                self.error = "观察中断，正在重试 · " + type(exc).__name__

    def start(self):
        threading.Thread(target=self.run, daemon=True).start()
