"""Bounded, transient quote lookup. Previewing never changes the watchlist."""

import re
import subprocess
import time
from collections import OrderedDict

from . import intraday, market, opend
from .engine import LABEL
from .terminal import A, L, Scene, VIEWS, pct, unit, short

# Avoid matching QQQ inside TQQQ, SQQQ or QQQM.
QQQ = re.compile(
    r"(?<![a-z0-9])(?:三[个只]?\s*Q|Q[\s，,、.]*Q[\s，,、.]*Q|纳(?:斯达克|指)\s*(?:100|一百)\s*ETF)(?![a-z0-9])",
    re.I,
)
PREVIOUS = re.compile("昨收|昨天收盘|上个交易日收盘|前收盘")
QUERY = re.compile(
    r"(?:请|帮我|给我|我想|麻烦|查|搜|搜索|看|下|显示|调出|现在|今天|美股|股票|代码|一下|最新|的|行情|价格|股价)*"
    r"(?P<code>US\.?[A-Z]{1,5}|HK\.?\d{5}|S[HZ]\.?\d{6}|[A-Z]{1,5}|\d{5,6})"
    r"(?:的|目前|最新|现在|今天|昨收|昨天收盘|上个交易日收盘|前收盘|价|价格|股价|报价|行情|走势|分时图?|多少|钱|涨跌幅?|涨了|跌了|如何|怎么样|是多少|呢|吧|QTE|[。？！!?])*",
    re.I,
)


def code_for(text):
    text = QQQ.sub("QQQ", text.strip())
    text = re.sub(r"\s+QTE$", "", text, flags=re.I)
    if re.search(r"[a-z]\s+[a-z]", text, re.I):
        return
    text = re.sub(r"\s+", "", text)
    m = QUERY.fullmatch(text)
    if not m:
        return
    token = m["code"].upper()
    if token in VIEWS or token in {
        "ETF",
        "AI",
        "PE",
        "EPS",
        "HELLO",
        "USD",
        "HKD",
        "G",
        "OK",
    }:
        return
    if token.isdigit():
        if len(token) == 5:
            token = "HK" + token
        elif token[0] in "036":
            token = ("SH" if token[0] == "6" else "SZ") + token
        else:
            return
    if token == "US":
        return
    return market.symbol(token)


class Lookup:
    def __init__(self, rt):
        self.rt = rt
        self.cache = OrderedDict()
        self.charts = OrderedDict()
        self.chart_next = 0
        self.next = 0

    def request(self, text, epoch=None):
        rt = self.rt
        c = code_for(text)
        with rt.lock:
            ctx = rt.desk.context or {}
            if epoch is not None and epoch != rt.voice.epoch:
                raise ValueError("对话已取消")
            if (
                not c
                and (ctx.get("preview") or ctx.get("edge_id"))
                and time.time() - ctx["ts"] < 600
            ):
                if re.fullmatch(
                    r"(?:那|它|这个|再|查|现在|最新|的|多少|呢|股价|价格|报价|行情|刷新|更新|一下|涨跌幅?|昨收|昨天收盘|上个交易日收盘|前收盘|价|是|钱|[。？！!?])+",
                    text,
                ):
                    c = ctx["code"]
            if not c:
                return
            if c in rt.e.cfg["watch"]:
                if not rt.e.quotes.get(c):
                    return rt.desk.plain(
                        f"{opend.futu_code(c)} 已在自选。"
                        + (rt.e.errors.get(c) or "等待第一笔报价。")
                    )
                result = rt.desk.compose("QTE", c, text, [c], {})
                if PREVIOUS.search(text):
                    q = rt.e.quotes[c]
                    detail = f"{q['name']}的昨收是 {q['prev']:.2f} {unit(c)}。"
                    if q.get("demo"):
                        detail = "演示数据。" + detail
                    result["answer"] = detail + "\n" + result["answer"]
                    result["spoken"] = detail
                    result["visual"].update(answer=result["answer"], spoken=detail)
                return result
            mode = rt.e.cfg["source"]
            src = market.provider(mode, c)
            token = rt.desk.generation
            now = time.monotonic()
            rt.radar.last_touch = time.time()
            cached = self.cache.get((mode, c))
            q = cached[1] if cached and now - cached[0] < 18 else None
            if src == "demo":
                return rt.desk.plain(
                    f"{opend.futu_code(c)} 不在演示自选。请切换到真实行情查询。"
                )
            if not q:
                if now < self.next:
                    return rt.desk.plain("正在查询，请稍后重试。")
                self.next = now + 1.5
        # Network and SDK work must never block the board's heartbeat.
        if not q:
            if src == "opend":
                batch, errors = opend.read([c], rt.opend_python, timeout=12)
                if not batch and errors.get(c) == opend.TIMEOUT:
                    # A slow SDK startup can outlast the first request. Never retry
                    # permission/invalid-symbol failures, or revive cancelled speech.
                    with rt.lock:
                        if (
                            token != rt.desk.generation
                            or mode != rt.e.cfg["source"]
                            or (epoch is not None and epoch != rt.voice.epoch)
                        ):
                            return rt.desk.plain("已取消本次查价。")
                    batch, errors = opend.read([c], rt.opend_python, timeout=9)
            else:
                try:
                    batch = market.quotes([c])
                except (ValueError, OSError):
                    batch = {}
                errors = {}
            q = batch.get(c)
            if not q or q.get("code") != c:
                return rt.desk.plain(
                    f"{opend.futu_code(c)} · {market.PROVIDERS[src]}。"
                    + errors.get(c, "未返回报价，请检查代码和行情权限。")
                )
        chart = None
        if re.search("分时|走势", text) and not PREVIOUS.search(text):
            key = (src, c, market.local(c, q["ts"]).date())
            with rt.lock:
                if (
                    token != rt.desk.generation
                    or mode != rt.e.cfg["source"]
                    or (epoch is not None and epoch != rt.voice.epoch)
                ):
                    return rt.desk.plain("已取消本次查价。")
                now = time.monotonic()
                expires, chart = self.charts.get(key, (0, None))
                request = now >= expires and now >= self.chart_next
                if request:
                    self.chart_next = now + 15
                    self.charts[key] = now + 180, chart
                    self.charts.move_to_end(key)
                    while len(self.charts) > 16:
                        self.charts.popitem(last=False)
            if request:
                try:
                    if src == "opend":
                        _, batch = intraday.fetch(
                            [c], None, rt.opend_python, {c: q["ts"]}, timeout=16
                        )
                        result = batch.get(c)
                    else:
                        result = ("分时", market.minutes(q))
                    if result and result[1]:
                        chart = result
                        with rt.lock:
                            self.charts[key] = (
                                now + (1800 if q.get("blocked") == "closed" else 180),
                                chart,
                            )
                except (
                    OSError,
                    subprocess.SubprocessError,
                    ValueError,
                    KeyError,
                    TypeError,
                    OverflowError,
                    IndexError,
                ):
                    pass
        with rt.lock:
            if (
                token != rt.desk.generation
                or mode != rt.e.cfg["source"]
                or (epoch is not None and epoch != rt.voice.epoch)
            ):
                return rt.desk.plain("已取消本次查价。")
            if not cached or cached[1] is not q:
                self.cache[mode, c] = time.monotonic(), q
                self.cache.move_to_end((mode, c))
                while len(self.cache) > 16:
                    self.cache.popitem(last=False)
            if chart:
                q = dict(q)
                intraday.enrich(q, chart[1], chart[0])
            return self.preview(q, src, text)

    def preview(self, q, src, text):
        c = q["code"]
        symbol = opend.futu_code(c)
        name = q["name"]
        dt = market.local(c, q["ts"])
        state = LABEL[market.status(q, time.time(), self.rt.e.cfg["delayed"])]
        provider = market.PROVIDERS[src]
        stamp = dt.strftime("%m/%d %H:%M:%S %Z")
        line = f"{provider} · {stamp} · {state}"
        value = f"{q['last']:.2f}"
        delta = pct(q["change"])
        answer = f"{name} · {value} {unit(c)}，昨收 {q['prev']:.2f}，涨跌 {delta}。\n临时快照，加入自选后可持续跟踪和积累分时。\n{line}"
        voice_name = "纳指一百基金，Q Q Q" if c == "usQQQ" else name
        spoken = f"{voice_name}。{state}，{dt.month}月{dt.day}日，交易地{dt.hour}点{dt.minute}分的快照，{value}{unit(c)}，较昨收{delta}。"
        previous = bool(PREVIOUS.search(text))
        prev = f"{q['prev']:.2f}"
        if previous:
            spoken = f"{voice_name}的昨收是{prev}{unit(c)}。"
            answer = f"{name} · 昨收 {prev} {unit(c)}，快照价 {value} {unit(c)}，涨跌 {delta}。\n{line}"
        sc = Scene("QTE", self.rt.e.cfg["invert"])
        title = "昨收" if previous else "快照"
        foot = dt.strftime("%m/%d %H:%M %Z")
        if not previous and len(q["history"]) > 1 and q.get("minute_kind"):
            title = q["minute_kind"]
            sc.quote(
                q,
                q["history"],
                sc.hue(q["change"])
                if state in (LABEL["fresh"], LABEL["closed"])
                else L,
            )
            first, last = (
                market.local(c, q["history"][i][0]).strftime("%H:%M") for i in (0, -1)
            )
            foot = (
                f"{first}–{last} 缺{q['missing']}"
                if q.get("missing")
                else dt.strftime("%m/%d") + f" {first}–{last}"
            )
            missing = f"缺 {q['missing']} 分钟。" if q.get("missing") else ""
            answer = answer.replace(
                "临时快照，加入自选后可持续跟踪和积累分时。",
                f"常规盘{title} {first}–{last}，共 {len(q['history'])} 点。{missing}未加入自选。",
            )
        else:
            if not previous and re.search("分时|走势", text):
                answer = answer.replace(
                    "临时快照，加入自选后可持续跟踪和积累分时。",
                    "本次未取得同日分时，仅显示快照。",
                )
            sc.text(6, 35, short(name, 19), 12, L)
            sc.text(6, 64, prev if previous else value, 26)
            if previous:
                sc.text(234, 64, "昨收 · " + unit(c), 14, A, True)
            else:
                sc.text(234, 64, delta, 17, sc.hue(q["change"]), True)
            sc.line(6, 84, 234, 84)
            sc.text(
                6,
                99,
                (f"快照 {value}" if previous else f"昨收 {prev}") + " " + unit(c),
                11,
            )
            sc.text(234, 99, "未加入自选", 10, A, True)
        sc.finish(
            symbol + " · " + title,
            state,
            ("OpenD" if src == "opend" else "腾讯") + " " + foot,
            answer,
        )
        return self.rt.desk.present(
            sc,
            "QTE",
            c,
            "代码查价",
            answer,
            spoken,
            line,
            [],
            {},
            symbol + "  " + name,
            preview=True,
            next=[],
        )
