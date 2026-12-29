"""Shared terminal scenes. Numbers and captions are calculated once for LCD, web and speech."""

import base64
import math
import statistics
import subprocess
import time
import threading
import zlib
import io
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from . import market, research, intraday
from .engine import check, LABEL, stamp
from .dialogue import News

VIEWS = dict(
    QTE="自选报价",
    MAP="市场广度",
    REL="相对强弱",
    PNL="组合贡献",
    FIN="经营验证",
    VAL="隐含增长",
    CAL="事件倒计时",
    GLO="跨市场",
    VOL="成交节奏",
    EVT="价格与事件",
    RSK="压力测试",
    DD="盘中回撤",
    COR="相关性",
    EPS="盈利质量",
    MON="监测条件",
    YLD="利率曲线",
    BRF="离开之后",
)
PAGES = "MAP REL PNL FIN VAL CAL GLO VOL EVT RSK DD COR EPS MON YLD BRF QTE".split()
KEYS = dict(zip("123456789ertfghj0", PAGES))
DEFAULTS = dict(
    page="QTE",
    shock=-5,
    goal=8,
    pe=24,
    margin=24,
    sales=10,
    weight=0,
    period=5,
    bench=0,
)
LIMITS = dict(
    shock=(-30, -1),
    goal=(0, 30),
    pe=(3, 100),
    margin=(-50, 95),
    sales=(-80, 200),
    weight=(0, 100),
    period=(1, 30),
    bench=(0, 1),
)
W = "#eef3f5"
A = "#ffb456"
B = "#72bdff"
P = "#c09bff"
L = "#9fb2bd"
G = "#243a48"
BG = "#090f14"
U = "#4bdbaf"
D = "#ff7b75"


def short(s, n=16):
    s = str(s).replace("\n", " ")
    return s if len(s) <= n else s[: n - 1] + "…"


def label(r):
    return short(r["name"], 6)


def clock(q):
    return (
        market.local(q["code"], q["ts"]).strftime("%m/%d %H:%M")
        if q.get("ts")
        else "--"
    )


def chart_clock(q):
    if q.get("chart_end") and q["ts"] - q["chart_end"] > 120:
        return market.local(q["code"], q["chart_end"]).strftime("%m/%d %H:%M")
    return clock(q)


def unit(c):
    return {"hk": "港元", "us": "美元"}.get(c[:2], "元")


def region(c):
    return "cn" if c[:2] in ("sh", "sz") else c[:2]


def pct(x):
    return f"{x:+.2f}%"


def align(rows):
    series = [
        {t // 60: (p / q["prev"] - 1) * 100 for t, p, _ in q["history"]} for q in rows
    ]
    common = sorted(set.intersection(*(set(d) for d in series))) if rows else []
    return common, [[d[t] for t in common] for d in series]


def returns(ts, vs):
    return [
        p / q - 1
        for i, (q, p) in enumerate(zip(vs, vs[1:]))
        if ts[i + 1] == ts[i] + 1 and q > 0
    ]


class Scene:
    def __init__(self, key, reverse=False):
        self.id = key
        self.ops = []
        self.up, self.down = (D, U) if reverse else (U, D)
        self.note = ""
        self.refs = []

    def hue(self, v):
        return self.up if v > 0 else self.down if v < 0 else L

    def text(self, x, y, t, size=11, c=W, right=False):
        self.ops.append(("t", x, y, str(t), size, c, right))

    def rect(self, x, y, w, h, c):
        self.ops.append(("r", x, y, w, h, c))

    def line(self, x, y, x2, y2, c=G, w=1):
        self.ops.append(("l", x, y, x2, y2, c, w))

    def plot(self, vs, x, y, w, h, c, lo=None, hi=None, ts=None):
        if not vs:
            return
        lo = min(vs) if lo is None else lo
        hi = max(vs) if hi is None else hi
        t = ts or list(range(len(vs)))
        points = [
            (
                x + w * (t[i] - t[0]) / max(1, t[-1] - t[0]),
                y + h * (0.5 if lo == hi else (hi - v) / (hi - lo)),
            )
            for i, v in enumerate(vs)
        ]
        for i, (a, b) in enumerate(points):
            if i and (not ts or t[i] - t[i - 1] == 1):
                self.line(*points[i - 1], a, b, c, 1.5)
            else:
                self.rect(a - 1, b - 1, 2, 2, c)
        self.rect(points[-1][0] - 1.4, points[-1][1] - 1.4, 3, 3, c)

    def guide(self, x, end, y, color=L):
        for left in range(x, end, 7):
            self.line(left, y, min(left + 3, end), y, color)

    def quote(self, q, history, hue):
        """Same scale and previous-close reference on both quote surfaces."""
        value, move = f"{q['last']:.2f}", pct(q["change"])
        self.text(5, 39, value, min(25, 212 / len(value)))
        self.text(235, 39, move, min(18, 147 / len(move)), hue, True)
        prev = q["prev"]
        if len(history) < 2:
            self.text(6, 82, "单笔快照 · 暂无分时", 12, L)
            self.text(235, 72, "昨收", 10, L, True)
            self.text(235, 91, f"{prev:.2f}", 11, W, True)
            return
        values = [p[1] for p in history]
        times = intraday.axis(q.get("code", "us"), [int(p[0] // 60) for p in history])
        low, high = min(prev, min(values)), max(prev, max(values))

        def ordinate(v):
            return 82 if high == low else 105 - 46 * (v - low) / (high - low)

        self.guide(6, 173, ordinate(prev), "#8296a4")
        self.plot(values, 7, 59, 164, 46, hue, low, high, times)
        end = 171 if times[-1] != times[0] else 7
        self.rect(end - 2, ordinate(values[-1]) - 2, 4, 4, hue)
        self.line(180, 59, 180, 106)
        self.guide(188, 209, 65)
        self.text(235, 65, "昨收", 10, L, True)
        self.text(235, 82, f"{prev:.2f}", min(12, 81 / len(f"{prev:.2f}")), W, True)
        diff = f"{q['last'] - prev:+.2f}"
        self.text(235, 101, diff, min(12, 81 / len(diff)), hue, True)

    def finish(self, title, right, foot, note, color=A):
        self.text(5, 9, short(title, 13), 12)
        self.text(235, 9, right, 10, color, True)
        self.line(5, 20, 235, 20)
        self.line(5, 113, 235, 113)
        self.text(5, 124, short(foot, 23), 10, L)
        self.note = note
        return self

    def empty(self, reason, hint, footer=""):
        self.text(6, 48, short(reason, 16), 14, A)
        self.text(6, 83, short(hint, 20), 11, L)
        return self.finish(
            VIEWS.get(self.id, self.id),
            "—",
            footer or "TickerLight  /  " + self.id,
            reason + "。" + hint,
        )

    def rows(self, items):
        for i, (left, right, color) in enumerate(items[:5]):
            y = 31 + i * 17
            self.text(5, y, short(left, 13), 10.5)
            self.text(235, y, short(right, 12), 10, color, True)


@lru_cache(64)
def font(n, mono):
    from PIL import ImageFont

    paths = (
        [
            "/System/Library/Fonts/Menlo.ttc",
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        ]
        if mono
        else [
            "/System/Library/Fonts/STHeiti Medium.ttc",
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
            "C:/Windows/Fonts/msyh.ttc",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]
    )
    return ImageFont.truetype(next(p for p in paths if Path(p).is_file()), n)


@lru_cache(55)
def paint(ops):
    from PIL import Image, ImageDraw

    k = 3
    img = Image.new("RGB", (240 * k, 135 * k), BG)
    draw = ImageDraw.Draw(img)
    for kind, x, y, a, b, c, *extra in ops:
        if kind == "t":
            n = round(b * k)
            right = extra[0]
            while True:
                face = font(n, a.isascii())
                if n <= 23 or face.getlength(a) <= (x if right else 239 - x) * k:
                    break
                n -= 1
            draw.text(
                (x * k, y * k), a, fill=c, font=face, anchor="rm" if right else "lm"
            )
        elif kind == "r":
            draw.rectangle((x * k, y * k, (x + a) * k - 1, (y + b) * k - 1), fill=c)
        else:
            draw.line((x * k, y * k, a * k, b * k), fill=c, width=round(extra[0] * k))
    f = io.BytesIO()
    img.save(f, format="PNG", compress_level=2)
    return f.getvalue()


def image_frame(png):
    from PIL import Image

    im = Image.open(io.BytesIO(png)).resize((240, 135), Image.Resampling.LANCZOS)
    raw = bytes((r & 224) | ((g >> 3) & 28) | (b >> 6) for r, g, b in im.getdata())
    return zlib.adler32(raw), tuple(
        base64.b64encode(raw[i : i + 1800]).decode() for i in range(0, len(raw), 1800)
    )


def scenes(s, opts, fin, events, rates, offset=0, zoom=False):
    watch = s["rows"]
    q = next(r for r in watch if r["code"] == s["selected"])
    c = q["code"]
    name = label(q)
    state = LABEL[q["state"]]
    now = s["now"]
    demo = s["source"] == "demo"
    src = (
        "演示"
        if demo
        else "OpenD"
        if market.provider(s["source"], c) == "opend"
        else "腾讯"
    )
    footer = f"{src} {chart_clock(q)} {state}"
    group = [r for r in watch if region(r["code"]) == region(c)]
    active = [r for r in watch if r["state"] in ("demo", "fresh")]
    same = [r for r in group if r in active]
    # Closed snapshots are for review only, never for triggers.
    closed = [
        r
        for r in watch
        if r["state"] == "closed" and r.get("ts") and -15 <= now - r["ts"] <= 7 * 86400
    ]
    active = active + closed
    review = "含休市快照" if closed else "盘中"

    history = q["history"]
    out = {k: Scene(k, s["invert"]) for k in VIEWS}
    rows = out["QTE"]
    if not history:
        for k in ("QTE", "VOL", "EVT", "DD"):
            out[k].empty(name + " · 无报价", q["error"] or "等待最新快照", footer)
    else:
        vals = [r[1] for r in history]
        t0 = intraday.axis(c, [r[0] // 60 for r in history])
        hue = rows.hue(q["change"]) if q in active else L
        rows.quote(q, history, hue)
        rows.finish(
            name + " " + c[2:],
            state,
            f"{src} {chart_clock(q)} {unit(c)}" + intraday.badge(q),
            f"{name} {q['last']:.2f}{unit(c)}，较昨收{pct(q['change'])}。{footer}。",
            hue,
        )
        dd = out["DD"]
        if len(vals) < 2:
            dd.empty("回撤样本不足", "等待更多同日快照", footer)
        else:
            peak = 0
            curve = []
            for v in vals:
                peak = max(v, peak)
                curve.append((v / peak - 1) * 100)
            dd.text(5, 38, pct(curve[-1]), 18, dd.hue(curve[-1]))
            dd.text(235, 38, "最大 " + pct(min(curve)), 12, L, True)
            dd.guide(6, 235, 56)
            dd.plot(curve, 7, 56, 225, 49, dd.down, min(-0.01, min(curve)), 0, t0)
            dd.finish(
                name + " · 回撤",
                "距观测高点",
                footer,
                f"已采集的 {len(vals)} 个同日价格点中，最大回撤 {pct(min(curve))}，距观测高点 {pct(curve[-1])}。非全天或历史最大回撤。",
                dd.down,
            )
        vol = out["VOL"]
        bars = [
            (
                q["minute_volume"].get(b[0] // 60)
                if "minute_volume" in q
                else max(0, b[2] - a[2])
            )
            if b[0] // 60 == a[0] // 60 + 1 and b[0] - a[0] <= 119
            else None
            for a, b in zip(history, history[1:])
        ][-38:]
        while bars and bars[-1] is None:
            bars.pop()
        good = [i for i in bars if i is not None]
        if not good or not max(good):
            vol.empty("暂无连续成交量", "仅使用连续的累计量差分", footer)
        else:
            mean = statistics.mean(good)
            width = 224 / len(bars)
            ratio = f"{bars[-1] / mean:.2f}x"
            vol.text(5, 37, ratio, 19, A if bars[-1] > mean else B)
            vol.text(81, 37, "最近一段", 11, L)
            vol.guide(161, 181, 37, W)
            vol.text(235, 37, "窗口均量", 11, W, True)
            for i, v in enumerate(bars):
                if v is None:
                    continue
                h = 52 * v / max(good)
                vol.rect(
                    7 + i * width,
                    107 - max(1, h),
                    width - 1,
                    max(1, h),
                    A if v > mean else B,
                )
            y = 107 - 52 * mean / max(good)
            vol.guide(6, 234, y, W)
            vol.finish(
                name + " · 量能",
                f"样本 {len(good)} 段",
                footer,
                "按相邻分钟采样的累计成交量差分。最近一段为窗口平均的 "
                + ratio
                + "。未完结分钟可能低估。",
            )
        draw_events(out["EVT"], q, events, opts["period"], offset, zoom, footer)
    broad = out["MAP"]
    shown = watch[:16]
    columns = 2 if len(shown) <= 4 else 3 if len(shown) <= 9 else 4
    dx = 231 // columns
    dy = 88 // math.ceil(len(shown) / columns)
    for i, r in enumerate(shown):
        x = 5 + i % columns * dx
        y = 24 + i // columns * dy
        valid = r in active
        color = broad.hue(r["change"]) if valid else L
        broad.rect(
            x,
            y,
            dx - 2,
            dy - 2,
            "#123932" if color == U else "#492426" if color == D else "#17232d",
        )
        broad.text(
            x + 3,
            y + dy * 0.24,
            short(label(r), 4) + (" 休" if r in closed else ""),
            9.5 if dy < 28 else 11,
            W,
        )
        broad.text(
            x + dx - 5,
            y + dy * 0.70,
            pct(r["change"]) if valid else LABEL[r["state"]],
            9 if dy < 28 else 13,
            color,
            True,
        )
    n = sum(r["change"] > 0 for r in active)
    broad.finish(
        "自选广度",
        f"{n} 涨 / {len(active)} 有效",
        ("演示回放" if demo else review + f" {len(closed)}休")
        + f" · 排除 {len(watch) - len(active)}",
        f"自选共 {len(watch)} 只，{len(active)} 只有效，其中 {n} 只上涨。含 {len(closed)} 只休市快照，各市场日期可能不同。灰色项不纳入比例。",
    )
    g = out["GLO"]
    items = []
    for region_code, title in [("hk", "港股"), ("cn", "A 股"), ("us", "美股")]:
        pool = [r for r in watch if region(r["code"]) == region_code]
        valid = [r for r in pool if r in active]
        ch = statistics.mean(r["change"] for r in valid) if valid else None
        i = len(items)
        y = 37 + 28 * i
        g.text(6, y, title + " " + str(len(valid)) + "/" + str(len(pool)), 10)
        g.line(123, y - 10, 123, y + 10, L)
        if ch is not None:
            w = max(1, min(55, abs(ch) * 12))
            g.rect(123 if ch >= 0 else 123 - w, y - 5, w, 10, g.hue(ch))
        result = (
            pct(ch) if ch is not None else LABEL[pool[0]["state"]] if pool else "无自选"
        )
        items.append(
            title
            + " "
            + result
            + (" 休市 " + clock(valid[0]) if valid and valid[0] in closed else "")
        )
        g.text(235, y, result, 10, g.hue(ch) if ch is not None else L, True)
    g.finish(
        "跨市场 · 自选",
        "等权",
        "演示回放" if demo else review + " · 分市场 · 非指数",
        "，".join(items) + "。各地自选的有效报价等权计算，不代表指数。",
    )
    compare(out, q, same, group, opts, footer, s.get("proxy"))
    fundamentals(out, q, opts, fin, footer)
    agenda(out, s, now, events, rates)
    return out


def compare(out, q, same, group, o, footer, proxy=None):
    # A closed market is useful for an explicitly labelled close-only comparison.
    eligible = same
    if q["state"] == "closed":
        eligible = [
            r for r in group if r["state"] == "closed" and clock(r)[:5] == clock(q)[:5]
        ]
    pool = [q] + [r for r in eligible if r != q] if q in eligible else []
    rel = out["REL"]
    corr = out["COR"]
    pnl = out["PNL"]
    risk = out["RSK"]
    c = q["code"]
    pct_weight = o["weight"] or 100 / len(group)
    shock = o["shock"]
    risk.rows(
        [
            (
                f"{label(q)} {v:+}%",
                pct(v * pct_weight / 100),
                A if v == shock else risk.hue(v),
            )
            for v in sorted(set([-10, -7, -5, -3, shock]))
        ]
    )
    risk.finish(
        "单股压力测试",
        pct(shock * pct_weight / 100),
        f"假设权重 {pct_weight:.1f}% · 非持仓",
        f"假设{q['name']}权重 {pct_weight:.1f}%，单独变化 {shock}%，其他资产不动，组合变化 {pct(shock * pct_weight / 100)}。非实际持仓。",
    )
    if len(pool) != len(group):
        pnl.empty("报价不齐 · 暂停计算", "不把缺失权重分给其他标的", footer)
    else:
        vals = [
            (
                r,
                (pct_weight if r == q else (100 - pct_weight) / max(1, len(group) - 1))
                * r["change"]
                / 100,
            )
            for r in pool
        ]
        scale = max(max(abs(v) for r, v in vals), 0.001)
        for i, (r, v) in enumerate(sorted(vals, key=lambda x: -abs(x[1]))[:5]):
            y = 24 + (i + 0.5) * 85 / min(5, len(vals))
            w = max(1, abs(v) / scale * 47)
            pnl.text(6, y, label(r), 10)
            pnl.line(115, y - 6, 115, y + 6, L)
            pnl.rect(115 if v >= 0 else 115 - w, y - 4, w, 8, pnl.hue(v))
            pnl.text(234, y, f"{v:+.2f} pp", 10, pnl.hue(v), True)
        net = sum(v for r, v in vals)
        pnl.finish(
            "自选模拟 · 非持仓",
            pct(net),
            f"{LABEL[q['state']]} · {region(c).upper()} 同市场 {len(vals)} 只",
            f"同市场自选 {len(vals)} 只。{label(q)}假设权重 {pct_weight:.1f}%，其余等权，只有一只时余额为现金。按较昨收变动计算为 {pct(net)}。仅列贡献绝对值前五项。",
            pnl.hue(net),
        )
    external = ""
    if (
        len(group) == 1
        and len(pool) == 1
        and proxy
        and proxy["code"] != c
        and proxy["state"] == q["state"]
        and market.local(c, proxy["ts"]).date() == market.local(c, q["ts"]).date()
    ):
        external = proxy["name"]
        pool.append(proxy)
    if len(pool) < 2:
        for sc in (corr, rel):
            sc.empty("缺少同市场样本", "请再添加同市场有效自选", footer)
        return
    ts, paths = align(pool)
    include = o["bench"] and not external
    peer = pool if include else pool[1:]
    agg = statistics.mean if include else statistics.median
    ref = agg(r["change"] for r in peer)
    delta = q["change"] - ref
    if len(ts) >= 2:
        refline = [agg(r) for r in zip(*(paths if include else paths[1:]))]
        lo = min(paths[0] + refline)
        hi = max(paths[0] + refline)
        if lo < 0 < hi:
            rel.guide(6, 160, 29 + 74 * hi / (hi - lo), G)
        axis = intraday.axis(c, ts)
        rel.plot(paths[0], 7, 29, 151, 74, A, lo, hi, axis)
        rel.plot(refline, 7, 29, 151, 74, B, lo, hi, axis)
    else:
        rel.text(8, 65, "等待共同分钟点", 11, L)
    rel.line(165, 28, 165, 105)
    rel.text(235, 34, short(q["name"], 6), 10, A, True)
    rel.text(235, 52, pct(q["change"]), 13, A, True)
    rel.text(
        235,
        79,
        short(external, 6) if external else ("等权" if include else "自选中位"),
        10,
        B,
        True,
    )
    rel.text(235, 97, pct(ref), 13, B, True)
    bench = external or ("含自身等权" if include else "其他自选中位")
    rel.finish(
        label(q) + " · 相对",
        ("领先 " if delta > 0 else "落后 " if delta < 0 else "")
        + f"{abs(delta):.2f} pp",
        LABEL[q["state"]] + " · " + bench,
        f"{label(q)}{pct(q['change'])}，{bench}{pct(ref)}，"
        + (
            ("领先" if delta > 0 else "落后") + f"{abs(delta):.2f} 个百分点。"
            if abs(delta) >= 0.005
            else "差距不足 0.01 个百分点。"
        )
        + "按各自昨收比较，曲线仅绘制共同采样时点。",
        rel.hue(delta),
    )
    ts, paths = align(pool[:4])
    series = [returns(ts, [100 + x for x in path]) for path in paths]
    n = len(series[0])
    if n < 10:
        return corr.empty(f"共同收益样本 {n}/10", "等待更多连续分钟数据", footer)
    corr_fact = ""
    for i, r in enumerate(pool[:4]):
        corr.text(79 + 43 * i, 30, short(label(r), 3), 9, W, True)
        corr.text(6, 45 + 18 * i, short(label(r), 3), 9)
        for j, v in enumerate(series):
            try:
                num = statistics.correlation(series[i], v)
            except statistics.StatisticsError:
                num = None
            if i == 0 and j == 1 and num is not None:
                corr_fact = (
                    f"{label(q)}和{label(pool[1])}的分钟收益相关系数为 {num:.2f}。"
                )
            x = 46 + j * 43
            y = 38 + i * 18
            corr.rect(
                x,
                y,
                40,
                16,
                G if i == j or num is None else "#245981" if num >= 0 else "#5b427d",
            )
            corr.text(
                x + 36,
                y + 8,
                "—" if num is None or i == j else f"{num:.2f}",
                9,
                W,
                True,
            )
    corr.finish(
        "收益相关性",
        str(n) + " 分钟",
        LABEL[q["state"]] + " · 蓝正 紫负",
        corr_fact + f"按 {n} 组共同连续分钟简单收益计算皮尔逊相关。常量序列不计算。",
    )


def fundamentals(out, q, o, fin, footer):
    v = out["VAL"]
    p = q.get("pe")
    if not p or p <= 0:
        v.empty("无正的滚动市盈率", "不使用默认估值补齐", footer)
    else:
        pe = o["pe"]
        goal = o["goal"]

        def req(m, g):
            return 100 * ((1 + g / 100) * (p / m) ** (1 / 3) - 1)

        for i, m in enumerate([pe - 2, pe, pe + 2]):
            v.text(101 + i * 62, 30, f"{m}x", 10, L, True)
            for j, g in enumerate([goal - 2, goal, goal + 2]):
                y = 37 + j * 23
                x = 48 + i * 62
                chosen = i == j == 1
                if not i:
                    v.text(38, y + 10, str(g) + "%", 10, L, True)
                v.rect(x, y, 59, 20, A if chosen else G)
                v.text(
                    x + 54, y + 10, f"{req(m, g):.1f}%", 10, BG if chosen else W, True
                )
        v.finish(
            label(q) + " · 年增长",
            f"{req(pe, goal):.1f}%",
            f"{LABEL[q['state']]} PE {p:.1f}x · 三年情景",
            f"{footer}，滚动市盈率 {p:.2f} 倍。若三年后为 {pe} 倍，要求年化价格回报 {goal}%，每股收益需年均变化 {req(pe, goal):.2f}%。未计股息税费。行是回报率，列是期末市盈率。",
        )
    if not fin:
        for x in ["FIN", "EPS"]:
            out[x].empty(
                "未取得财务指标",
                "请核对来源、报告期和权限",
                label(q) + " · 暂无可核实数据",
            )
        return
    latest = fin[-1]
    f = out["FIN"]
    e = out["EPS"]
    ok = 0
    facts = []
    for i, (field, title) in enumerate(
        [("sales", "每股营收同比"), ("margin", "经营利润率")]
    ):
        val = latest[field]
        target = o[field]
        y = 34 + i * 44
        f.text(5, y, title, 11)
        if val is None:
            f.text(234, y, "缺数据", 10, L, True)
            facts.append(title + "缺数据")
            continue
        ok += val >= target
        facts.append(f"{title} {val:.2f}%，门槛 {target}%")
        col = U if val >= target else A
        f.text(234, y, f"{val:.1f}% / {target}%", 10, col, True)
        lo = min(0, val, target)
        hi = max(val, target, 1) * 1.2
        x = lambda n: 6 + 225 * (n - lo) / (hi - lo)
        f.rect(6, y + 10, 225, 9, G)
        f.rect(min(x(0), x(val)), y + 10, max(1, abs(x(val) - x(0))), 9, col)
        f.line(x(target), y + 6, x(target), y + 23, W, 2)
    f.finish(
        label(q) + " " + latest["period"],
        str(ok) + "/2 达标",
        "富途 · 实际值 / 自设门槛",
        label(q)
        + "，富途返回的"
        + latest["period"]
        + " 指标。"
        + "。".join(facts)
        + "。",
    )
    data = [
        r
        for r in fin
        if r["eps"] is not None
        and r["cash"] is not None
        and r["currency"] == latest["currency"]
    ]
    if not data or data[-1] != latest:
        return e.empty("缺少同口径现金流", "暂不计算现金含量")
    mx = max(max(abs(r["eps"]), abs(r["cash"])) for r in data) or 1
    dy = 35 / mx
    dx = 227 / len(data)
    e.line(6, 60, 234, 60, L)
    for i, r in enumerate(data):
        for j, field in enumerate(["eps", "cash"]):
            v = r[field]
            e.rect(
                7 + dx * i + dx * j * 0.4,
                min(60, 60 - v * dy),
                dx * 0.35,
                max(1, abs(v * dy)),
                [B, A][j],
            )
        e.text(5 + dx * i, 104, r["period"].replace("20", "", 1), 8.5, L)
    ratio = f"{latest['cash'] / latest['eps']:.2f}x" if latest["eps"] > 0 else "不适用"
    e.finish(
        label(q) + " · 每股",
        ratio,
        "富途 · 蓝收益 橙经营现金流",
        f"{latest['period']}，每股收益 {latest['eps']:.2f}，每股经营现金流 {latest['cash']:.2f}，币种 {latest['currency']}。富途原始报告期，未必连续。",
    )


def draw_events(sc, q, events, period, offset, zoom, footer):
    hist = q["history"]
    step = period * 60
    bars = defaultdict(list)
    for t, p, v in hist:
        bars[t // step].append(p)
    start = max(bars) - 23
    prices = [p for k in bars if k >= start for p in bars[k]]
    low = min(prices)
    high = max(prices)

    def y(v):
        return 104 - 55 * (v - low) / (high - low or 1)

    for i, a in bars.items():
        if i < start:
            continue
        x = 11 + (i - start) * 9.4
        color = sc.hue(a[-1] - a[0])
        sc.line(x, y(max(a)) - 1, x, y(min(a)) + 1, color)
        sc.rect(
            x - 2.6, min(y(a[0]), y(a[-1])), 5.2, max(1, abs(y(a[0]) - y(a[-1]))), color
        )
    match = [
        r
        for r in events
        if hist[0][0] <= r["ts"] <= hist[-1][0]
        and r["ts"] // step in bars
        and r["ts"] // step >= start
    ]
    selected = match[offset % len(match)] if match else None
    groups = defaultdict(list)
    for e in match:
        groups[e["ts"] // step].append(e)
    for i, pins in groups.items():
        x = 11 + (i - start) * 9.4
        highlight = selected in pins
        col = A if highlight else B
        sc.line(x, 35, x, y(max(bars[i])) - 3, col)
        sc.rect(x - 4, 27, 8, 10, col)
        if len(pins) > 1:
            sc.text(x - 3, 32, str(min(9, len(pins))), 8, BG)
    desc = "依据分钟快照聚合，不是交易所完整 K 线。"
    foot = footer
    if selected:
        t = selected["ts"]
        sc.refs = [selected]
        foot = (
            market.local(q["code"], t).strftime("%H:%M")
            + " "
            + short(selected["title"], 14)
        )
        data = {t // 60: p for t, p, _ in hist}
        before = next((p for ts, p, _ in reversed(hist) if 0 <= t - ts <= 90), None)
        desc = foot + "。" + selected["site"] + "。同一时段出现不能证明因果。"
        if zoom:
            sc.ops = []
            if before is None:
                return sc.empty("事件时点缺少有效报价", "不使用后续价格替代", foot)
            pts = sorted(
                (k, p)
                for k, p in data.items()
                if -7 <= k - t // 60 <= 15 and k != t // 60
            )
            pts = sorted(pts + [(t // 60, before)])
            sc.plot([p for k, p in pts], 8, 27, 222, 50, A, ts=[k for k, p in pts])
            x = 8 + 222 * (t // 60 - pts[0][0]) / max(1, pts[-1][0] - pts[0][0])
            sc.line(x, 26, x, 79, B)
            for i, delta in enumerate([0, 5, 15]):
                v = data.get(t // 60 + delta)
                txt = (
                    f"{before:.2f}"
                    if not delta
                    else pct(100 * (v / before - 1))
                    if v
                    else "—"
                )
                sc.text(6 + i * 78, 89, "当时" if not delta else f"+{delta} 分", 9, L)
                sc.text(6 + i * 78, 104, txt, 10)
    sc.finish(
        label(q) + " · 事件",
        f"{period}分 / {len(match)}针" if not zoom or not match else "局部",
        foot,
        desc + (" 无同期事件。" if not match else ""),
    )


def agenda(out, s, now, events, rates):
    g = out["CAL"]
    m = out["MON"]
    br = out["BRF"]
    y = out["YLD"]
    rules = [r for r in s["rules"] if r["enabled"]]
    todo = sorted(
        (r for r in rules if r["kind"] == "event" and r["at"] > now),
        key=lambda r: r["at"],
    )
    if todo:
        g.rows([(r["title"], stamp(r["at"]), A) for r in todo])
        r = todo[0]
        g.finish(
            "日程 · 北京",
            f"还有 {math.ceil((r['at'] - now) / 60)} 分",
            f"提前 {r['lead']} 分钟提醒",
            f"最近日程是 {r['title']}，{stamp(r['at'])}，提前 {r['lead']} 分钟提醒。",
        )
    else:
        g.empty("没有待办日程", "在控制台创建自定义事件")
    if rules:
        m.rows(
            [
                (
                    r.get(
                        "code", {"news": "新闻", "event": "日程"}.get(r["kind"], "")
                    ).upper(),
                    short(r["name"], 11),
                    A,
                )
                for r in rules
            ]
        )
        m.finish(
            "提醒规则",
            f"{len(rules)} 启用",
            "价格 · 日程 · 关键词",
            "当前启用 " + str(len(rules)) + " 条规则。" + rules[0]["name"],
        )
    else:
        m.empty("尚未启用提醒", "在控制台新建监测条件")
    recent = sorted(
        [
            dict(title=a["title"], ts=a["ts"], site=a["source"], link=a.get("link", ""))
            for a in s["log"]
            if a["kind"] != "test" and a["source"] != "演示回放"
        ]
        + [e for e in events if e.get("link")],
        key=lambda a: -a["ts"],
    )
    recent = [x for x in recent if 0 <= now - x["ts"] < 86400]
    if recent:
        br.rows([(x["title"], stamp(x["ts"])[-5:], B) for x in recent])
        br.refs = recent[:5]
        br.finish(
            "近期动态",
            "近24小时",
            "北京时间 · 标题不代表归因",
            stamp(recent[0]["ts"])
            + " "
            + recent[0]["site"]
            + "。"
            + recent[0]["title"],
        )
    else:
        br.empty("近一天暂无可核实动态", "可在控制台添加新闻关键词")
    if len(rates) < 1:
        y.empty("美债数据暂不可用", "未使用示例利率替代")
    else:
        day, a = rates[-1]
        before, b = rates[0]
        for vs, col in [(b, L), (a, B)]:
            y.plot(vs, 12, 35, 216, 52, col, min(a + b), max(a + b))
        for i, n in enumerate(["1M", "3M", "1Y", "2Y", "5Y", "10Y", "30Y"]):
            y.text(5 + i * 36, 102, n, 9, L)
        spread = (a[5] - a[3]) * 100
        y.finish(
            "美债 10Y−2Y",
            f"{spread:+.0f} bp",
            f"蓝 {day} 灰 {before[5:]}",
            f"美国财政部 {day}，十年期 {a[5]}%，两年期 {a[3]}%，利差 {spread:.0f} 个基点。灰线为 {before}。",
            B,
        )


class Terminal:
    def __init__(self, rt):
        self.rt = rt
        self.news = News()
        self.headlines = {}
        self.fin = {}
        self.intraday = {}
        self.receipts = {}
        self.proxies = {}
        self.rates = []
        self.offset = 0
        self.zoom = False
        self.frame = None
        self.last = None
        self.problem = ""
        self.wake = threading.Event()
        self.version = 0

    def options(self):
        return {**DEFAULTS, **self.rt.e.cfg.get("terminal", {})}

    def set(self, data):
        self.rt.desk.dismiss()
        opts = self.options()
        for k, v in data.items():
            if k == "page":
                check(v in VIEWS)
            elif k == "layout":
                check(
                    isinstance(v, list)
                    and len(v) == 6
                    and all(x in VIEWS for x in v)
                    and len(set(v)) == 6
                )
            else:
                check(
                    k in LIMITS and type(v) == int and LIMITS[k][0] <= v <= LIMITS[k][1]
                )
                if k == "period":
                    check(v in [1, 5, 15, 30])
            opts[k] = v
        if "page" in data:
            self.rt.hand.enabled = False
        self.rt.e.cfg["terminal"] = opts
        self.rt.e.save()
        self.changed()

    def changed(self):
        self.version += 1
        self.wake.set()

    def key(self, k):
        if self.rt.desk.live():
            self.rt.desk.dismiss()
            if k == "0":
                return
        opts = self.options()
        if k in KEYS:
            layout = opts.get("layout", PAGES[:6])
            self.zoom = False
            self.offset = 0
            self.set(dict(page=layout[int(k) - 1] if k in "123456" else KEYS[k]))
        elif k in ("w", "s"):
            n = PAGES.index(opts["page"])
            self.set(dict(page=PAGES[(n + (1 if k == "s" else -1)) % len(PAGES)]))
        elif k == "z":
            self.zoom = not self.zoom
            self.set(dict(page="EVT"))
        elif k in ("k", "l"):
            self.offset += 1 if k == "l" else -1
            self.set(dict(page="EVT"))

    def chart_view(self, with_volume=False):
        # Enrich only the detached copy. Do not feed historical prices into alerts.
        s = self.rt.e.view(time.time())
        for row in s["rows"]:
            src = market.provider(s["source"], row["code"])
            if src != "demo":
                kind, history = self.intraday.get((src, row["code"]), ("快照", []))
                intraday.enrich(row, history, kind)
                if not with_volume:
                    row.pop("minute_volume", None)
        return s

    def snapshot(self, code=None, overrides=None, subset=None):
        with self.rt.lock:
            s = self.chart_view(with_volume=True)
            c = code or s["selected"]
            s["selected"] = c
            if subset:
                s["rows"] = [r for r in s["rows"] if r["code"] in subset]
            opts = {**self.options(), **(overrides or {})}
            provider = market.provider(s["source"], c)
            if provider == "opend":
                proxy = self.proxies.get(c)
                if proxy:
                    ref = proxy.copy()
                    ref["state"] = market.status(ref, s["now"])
                    kind, history = self.intraday.get(
                        (provider, ref["code"]), ("快照", [])
                    )
                    intraday.enrich(ref, history, kind)
                    s["proxy"] = ref
            fin = (
                self.fin.get(c, [])
                if provider == "opend" or s["source"] == "mixed"
                else []
            )
            events = (
                [
                    x
                    for x in self.headlines.get(c, [])
                    if 0 <= s["now"] - x["ts"] <= 86400
                ]
                if provider != "demo"
                else []
            )
            events += [
                dict(
                    ts=x.get("published") or x["ts"],
                    site=x["source"],
                    title=x["title"],
                    link=x.get("link", ""),
                )
                for x in s["log"]
                if x["code"] == c
                and x["kind"] == "price"
                and x["source"].startswith(self.rt.e.source(c))
            ]
            rates = self.rates
            events.sort(key=lambda e: -e["ts"])
            offset, zoom = (
                (opts.get("offset", 0), opts.get("zoom", False))
                if code
                else (self.offset, self.zoom)
            )
        return s, opts, scenes(s, opts, fin, events, rates, offset, zoom)

    def view(self):
        s, options, pages = self.snapshot()
        for row in s["rows"]:
            row["points"] = len(row["history"])
            row["trend"] = [x[1] for x in row["history"][-90:]]
            row["minutes"] = intraday.axis(
                row["code"], [int(x[0] // 60) for x in row["history"][-90:]]
            )
        selected = next(r for r in s["rows"] if r["code"] == s["selected"])
        points = selected["history"]
        ticks = [int(p[0] // 60) for p in points]
        axis = intraday.axis(s["selected"], ticks)
        volumes = selected.get("minute_volume")
        graph = []
        for i, (ts, price, total) in enumerate(points):
            volume = None
            if i and ticks[i] - ticks[i - 1] == 1:
                if volumes is not None:
                    volume = volumes.get(ticks[i])
                elif total >= points[i - 1][2]:
                    volume = total - points[i - 1][2]
            graph.append([ts, price, volume, axis[i]])
        return dict(
            graph=graph,
            hand=self.rt.hand.view(),
            alerts=[
                dict(
                    id=r["id"],
                    name=r["name"],
                    enabled=r["enabled"],
                    code=r.get("code", ""),
                    kind=r["kind"],
                    lead=r.get("lead", 0),
                )
                for r in s["rules"]
            ],
            notice=s["alert"],
            model="本地 Qwen"
            if self.rt.voice.ai
            else "本地 Ollama"
            if self.rt.model
            else "",
            invert=s["invert"],
            headlines=[
                x
                for x in self.headlines.get(s["selected"], [])
                if s["source"] != "demo" and 0 <= s["now"] - x["ts"] < 86400
            ][:3],
            options=options,
            visual=self.rt.desk.live(),
            radar=self.rt.radar.view(),
            agent=self.rt.edge.view(),
            selected=s["selected"],
            source=s["source"],
            problem=self.problem,
            rows=[
                {
                    k: r.get(k)
                    for k in (
                        "name",
                        "code",
                        "provider",
                        "change",
                        "prev",
                        "zone",
                        "state",
                        "last",
                        "ts",
                        "error",
                        "points",
                        "minute_kind",
                        "missing",
                        "chart_end",
                        "trend",
                        "minutes",
                    )
                }
                for r in s["rows"]
            ],
            device={
                k: s["device"].get(k)
                for k in (
                    "connected",
                    "lcd",
                    "bitmap",
                    "shown",
                    "errors",
                    "transport",
                    "volume",
                )
            },
            pages={
                key: dict(
                    title=VIEWS[key],
                    note=page.note,
                    refs=page.refs,
                    image=zlib.adler32(repr(page.ops).encode()),
                )
                for key, page in pages.items()
            },
        )

    def render(self):
        while True:
            self.wake.clear()
            try:
                ver = self.version
                s, o, p = self.snapshot()
                self.rt.hand.render(s, ver)
                ops = tuple(p[o["page"]].ops)
                if (
                    self.last != ops
                    and self.rt.want
                    and self.rt.voice.stage not in ("listen", "hear", "think", "speak")
                ):
                    frame = image_frame(paint(ops))
                    if ver == self.version:
                        self.frame = frame
                        self.last = ops
                self.problem = ""
            except Exception as exc:
                self.problem = "画面不可用 · " + type(exc).__name__
            self.wake.wait(1)

    def refresh(self):
        due = {}
        rates = 0
        while True:
            try:
                with self.rt.lock:
                    e = self.rt.e
                    c = self.rt.desk.focus()
                    provider = market.provider(e.cfg["source"], c)
                    name = market.CATALOG.get(c, (c[2:],))[0]
                now = time.monotonic()
                if (
                    provider == "opend"
                    or (e.cfg["source"] == "mixed" and c[:2] in ("sh", "sz"))
                ) and now >= due.get(("fin", c), 0):
                    due["fin", c] = now + 900
                    try:
                        f = research.financials(c, self.rt.opend_python)
                        status = "ok" if f else "empty"
                    except PermissionError:
                        status = "denied"
                    except (
                        ValueError,
                        OSError,
                        RuntimeError,
                        subprocess.SubprocessError,
                    ):
                        status = "failed"
                    with self.rt.lock:
                        info = self.receipts.setdefault(c, {})
                        info["finance"] = [int(time.time()), status]
                        if status == "ok":
                            self.fin[c] = f
                            info["fin"] = int(time.time())
                            due["fin", c] = now + 21600
                        elif status == "denied":
                            self.fin.pop(c, None)
                if provider != "demo":
                    with self.rt.lock:
                        candidates = list(dict.fromkeys([c, *e.cfg["watch"]]))
                        target = next(
                            (x for x in candidates if due.get(x, 0) <= now), None
                        )
                        name = market.CATALOG.get(
                            target, (target[2:] if target else "",)
                        )[0]
                    if target:
                        due[target] = now + 240
                        data, ok = self.news.lookup(target, name, limit=10)
                        with self.rt.lock:
                            self.receipts.setdefault(target, {})["news"] = [
                                int(time.time()),
                                "ok" if ok and data else "empty" if ok else "failed",
                            ]
                            if ok and target in e.cfg["watch"]:
                                self.headlines[target] = [
                                    dict(x, received_at=int(time.time())) for x in data
                                ]
                if now >= rates and provider != "demo":
                    rates = now + 3600
                    self.rates = research.treasury()
            except Exception:
                pass
            time.sleep(2)

    def backfill(self, src):
        # One bounded loop per provider. Slow SDK subscriptions never block a
        # different source, live snapshot polling, or the device heartbeat.
        due = {}
        while True:
            time.sleep(2)
            with self.rt.lock:
                e = self.rt.e
                mode = e.cfg["source"]
                selected = self.rt.desk.focus()
                codes = [
                    c
                    for c in e.cfg["watch"]
                    if market.provider(mode, c) == src and c in e.quotes
                ]
                codes.sort(key=lambda c: (c != selected, region(c) != region(selected)))
                now = time.monotonic()
                request = {}
                for c in codes:
                    q = e.quotes[c]
                    closed = e.state(c, time.time()) == "closed"
                    key = (c, market.local(c, q["ts"]).date(), closed)
                    if now >= due.get(key, 0) and now >= due.get(c, 0):
                        request[c] = (key, dict(q))
                        due[key] = due[c] = now + (180 if src == "opend" else 60)
                        if len(request) == 4:
                            break
                if not request:
                    continue
                ref, name = (
                    intraday.PROXY.get(selected[:2], (None, ""))
                    if src == "opend"
                    and selected in request
                    and len(request) < 4
                    and sum(region(c) == region(selected) for c in e.cfg["watch"]) == 1
                    else (None, "")
                )
                if ref == selected or now < due.get(ref, 0):
                    ref = None
                if ref:
                    due[ref] = now + 180
            quotes, series = {}, {}
            if src == "opend":
                try:
                    quotes, series = intraday.fetch(
                        [*request] + ([ref] if ref else []),
                        ref,
                        self.rt.opend_python,
                        {c: q["ts"] for c, (_, q) in request.items()},
                    )
                except (OSError, subprocess.SubprocessError, ValueError):
                    continue
            else:
                for c, (_, q) in request.items():
                    with self.rt.lock:
                        if mode != e.cfg["source"] or c not in e.cfg["watch"]:
                            continue
                    try:
                        series[c] = ("分时", market.minutes(q))
                    except (
                        OSError,
                        ValueError,
                        KeyError,
                        TypeError,
                        OverflowError,
                        IndexError,
                    ):
                        continue
            with self.rt.lock:
                if mode != e.cfg["source"]:
                    continue
                if ref and ref in quotes:
                    self.proxies[selected] = dict(quotes[ref], name=name)
                for c, (kind, values) in series.items():
                    current = quotes.get(c) if c == ref else e.quotes.get(c)
                    if (
                        not current
                        or not values
                        or (c != ref and c not in e.cfg["watch"])
                    ):
                        continue
                    day = market.local(c, current["ts"]).date()
                    if market.local(c, values[-1][0]).date() != day:
                        continue
                    previous = self.intraday.get((src, c))
                    if (
                        previous
                        and market.local(c, previous[1][-1][0]).date() == day
                        and len(previous[1]) > len(values)
                    ):
                        continue
                    self.intraday[src, c] = kind, values
                    self.receipts.setdefault(c, {})["tape"] = int(time.time())
                    if (
                        c in request
                        and request[c][0][2]
                        and len(values) > 1
                        and intraday.coverage(c, values, current["ts"])
                    ):
                        due[request[c][0]] = now + 1800
                self.changed()

    def start(self):
        for task in [self.refresh, self.render]:
            threading.Thread(target=task, daemon=True).start()
        for src in ("opend", "tencent"):
            threading.Thread(target=self.backfill, args=(src,), daemon=True).start()
