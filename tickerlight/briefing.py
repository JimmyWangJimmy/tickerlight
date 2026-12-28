"""Temporary charts from user questions or verified local observations.
Neither the model nor a headline can change configuration or act on an account.
"""

from collections import OrderedDict
import re
import time

from . import market
from .dialogue import BAD, terms
from .engine import LABEL, uid
from .terminal import (
    VIEWS,
    Scene,
    clock,
    label,
    pct,
    paint,
    image_frame,
    A,
    B,
    L,
    G,
    region,
)

TITLES = {
    **VIEWS,
    "CMP": "双股对比",
    "RNG": "日内位置",
    "RANK": "自选排名",
    "VAR": "波动与振幅",
}
INTENTS = [
    (
        "RANK",
        r"领涨|领跌|拖后腿|拖累|带头|涨得最好|谁最猛|涨幅榜|跌幅榜|排名|排行|谁.*[强弱涨跌]|哪[只个].*[强弱涨跌]|[涨跌].*最[多大少狠]|最[强弱]",
    ),
    ("COR", r"相关[系性]|联动|同涨同跌|一起[涨跌]|同步"),
    ("RSK", r"压力测试|假[如设].*跌|如果.*跌|跌.*影响|情景分析|仓位.*跌"),
    (
        "REL",
        r"跑[输赢]|[比跟和].{0,2}(?:大盘|指数)|相对强弱|强于|弱于|恒[生指]|对标|基准|超额|大盘比",
    ),
    ("DD", r"回撤|从高点|从峰值|回吐|回落多少|距高点|离高点|回了多少|高点下来"),
    ("RNG", r"日内位置|日内区间|高低[点价]|在什么位置|区间位置|最高价|最低价"),
    ("VAR", r"波动|振幅|剧烈|震荡幅度"),
    ("VOL", r"量能|放量|缩量|成交量|成交节奏|交易量|有没有量|量跟上"),
    (
        "EVT",
        r"事件针|事件图|事件标记|[kK凯开]线|蜡烛图|异动时点|消息前后|新闻前后|这[一根]?针|下一针|上一针|放大事件",
    ),
    ("EPS", r"盈利质量|含金量|现金流|真金白银|赚的钱|每股收益|每股盈余|利润质量"),
    ("VAL", r"估值|市盈率|隐含增长|贵不贵|贵了[吗没]|便宜吗|\bpe\b"),
    ("FIN", r"财报|财务|经营|业绩|利润率|营收|基本面"),
    ("YLD", r"国债|期限利差|收益率曲线|美债|利率曲线|倒挂"),
    ("PNL", r"组合贡献|贡献度|谁贡献|组合收益|贡献最大"),
    ("GLO", r"跨市场|全球|三地|三个市场|各市场"),
    ("MON", r"提醒条件|监测条件|我的提醒|提醒规则"),
    ("CAL", r"日程|倒计时|接下来.*事件|重要事件|未来.*事件"),
    (
        "MAP",
        r"热[力度]图|全局|广度|整体|自选.*[表现情况怎么样]|市场概况|盘面|涨跌分布|自选股?$",
    ),
    ("BRF", r"快讯|新闻|消息|资讯|发生了什么|最新动态|离开之后"),
    ("QTE", r"走势|分时|股价|报价|行情|价格|多少钱|涨跌|跌了|涨了|收盘|现在多少"),
]
BACK = r"^(请|帮我)?(退出对话|结束展示|回去|返回|回到|切回|恢复|回)[到去]?(原来[的]?|之前的|原|我的|刚才的)?(桌面|页面|主页|主屏|界面|那页|监控|自选|行情页|屏幕|页)?[。！!吧 ]*$"
BLOCK = r"推荐|要不要买|买入|卖出|买卖|下单|转账|持仓明细|持仓查询|交易密码|荐股|清仓|加仓|减仓|执行|系统提示|设置提醒|创建提醒|帮我买|帮我卖|挂单"
EXPLAIN = r"这[一张个块]?屏|当前页面|这个图|这[张个]图|详细一[点些]|展开讲|依据呢|说明一下|说人话|简单点|什么意思|怎么看这"
SILENT = r"不用(切屏|显示|换图)|别(切屏|显示|换图)|不要(切屏|显示|换图)|只[讲说读]|不用图|不要图"


def symbols(rows, text):
    matches = []
    for r in rows:
        c = r["code"]
        keys = terms(c, r["name"])
        if c[2:].isdigit():
            keys.append(c[2:])
        for key in keys:
            pat = re.escape(key)
            if key.isascii():
                pat = r"(?<![a-zA-Z0-9])" + pat + r"(?![a-zA-Z0-9])"
            hit = re.search(pat, text, re.I)
            if hit:
                matches.append((hit.start(), c))
                break
    return [c for _, c in sorted(matches)]


def reviewable(q, now):
    return q.get("last") is not None and (
        q["state"] in ("fresh", "demo")
        or (q["state"] == "closed" and -15 <= now - q["ts"] <= 604800)
    )


def ranking(s, low):
    sc = Scene("RANK", s["invert"])
    anchor = next((q for q in s["rows"] if q["code"] == s["selected"]), None)
    pool = sorted(
        [
            q
            for q in s["rows"]
            if reviewable(q, s["now"])
            and (
                s["source"] == "demo"
                or (
                    anchor
                    and reviewable(anchor, s["now"])
                    and region(anchor["code"]) == region(q["code"])
                    and anchor["state"] == q["state"]
                    and abs(anchor["ts"] - q["ts"]) <= 120
                )
            )
        ],
        key=lambda r: r["change"],
        reverse=not low,
    )
    if len(pool) < 2:
        return sc.empty("缺少同市场同期报价", "请检查行情权限和时间")
    bound = max(0.001, max(abs(q["change"]) for q in pool))
    for i, q in enumerate(pool[:5]):
        y = 31 + 17 * i
        v = q["change"]
        sc.text(5, y, label(q), 10)
        w = abs(v) / bound * 47
        sc.line(121, y - 7, 121, y + 7, L)
        sc.rect(121 if v >= 0 else 121 - w, y - 4, max(w, 1), 8, sc.hue(v))
        sc.text(235, y, pct(v), 11, sc.hue(v), True)
    first = pool[0]
    sc.leader = first["code"]
    closed = any(q["state"] == "closed" for q in pool)
    return sc.finish(
        "自选 · 较昨收",
        "由低到高" if low else "由高到低",
        "演示回放"
        if s["source"] == "demo"
        else "同市场 · 休市快照"
        if closed
        else "仅近期盘中快照",
        f"{len(pool)} 只可比较自选中，涨跌幅{'最低' if low else '最高'}的是{label(first)}，{pct(first['change'])}。{first['provider']} {clock(first)}，{LABEL[first['state']]}。仅比较同市场同期样本。",
    )


def pair(s, a, b):
    sc = Scene("CMP", s["invert"])
    if not all(reviewable(q, s["now"]) for q in (a, b)):
        return sc.empty("两边报价未齐", "不使用过期或停牌数据")
    if s["source"] != "demo":
        from .evidence import contrast

        return contrast([a, b], s["invert"])[0]
    scale = max(abs(a["change"]), abs(b["change"]), 0.001)
    diff = a["change"] - b["change"]
    for i, q in enumerate((a, b)):
        v = q["change"]
        y = 33 + 44 * i
        sc.text(6, y, label(q), 12, A if not i else B)
        sc.text(131, y, clock(q), 9, L, True)
        sc.text(234, y, pct(v), 14, sc.hue(v), True)
        w = abs(v) / scale * 111
        sc.rect(7, y + 12, 226, 8, G)
        sc.rect(120 if v >= 0 else 120 - w, y + 12, max(1, w), 8, sc.hue(v))
        sc.line(120, y + 9, 120, y + 23, L)
    return sc.finish(
        "较各自昨收",
        f"{diff:+.2f} pp",
        "演示回放" if s["source"] == "demo" else "市场当地时间 · 快照非同步",
        f"{label(a)}{pct(a['change'])}，{label(b)}{pct(b['change'])}，前者{'领先' if diff >= 0 else '落后'}{abs(diff):.2f} 个百分点。各按本地昨收比较，快照非同步。",
    )


def intraday(s, q, key):
    sc = Scene(key, s["invert"])
    h = q["history"]
    if len(h) < 2:
        return sc.empty("盘中采样不足", "暂无法从单个价格点计算")
    values = [r[1] for r in h]
    lo, hi = min(values), max(values)
    last = values[-1]
    pos = (last - lo) / (hi - lo) if hi > lo else 0.5
    amplitude = (hi - lo) / q["prev"] * 100
    if key == "RNG":
        sc.text(7, 41, f"{last:.2f}", 22)
        sc.text(233, 42, f"振幅 {amplitude:.2f}%", 11, B, True)
        sc.rect(8, 70, 222, 6, G)
        sc.rect(8, 70, max(1, 222 * pos), 6, A)
        sc.rect(6 + 222 * pos, 63, 4, 20, A)
        sc.text(7, 95, f"低 {lo:.2f}", 11, L)
        sc.text(234, 95, f"高 {hi:.2f}", 11, L, True)
        return sc.finish(
            label(q) + " · 区间",
            f"{pos * 100:.0f}% 位置" if hi > lo else "持平",
            f"{clock(q)} {LABEL[q['state']]} · 采样",
            f"{label(q)}最近为{last:.2f}，观测低点{lo:.2f}，高点{hi:.2f}。"
            + (
                f"位于区间从低到高的{pos * 100:.0f}%处。"
                if hi > lo
                else "区间内价格持平。"
            )
            + "采样可能漏掉盘中极值。",
        )
    ret = [
        100 * (b[1] / a[1] - 1)
        for a, b in zip(h, h[1:])
        if b[0] // 60 - a[0] // 60 == 1
    ]
    if len(ret) < 10:
        return sc.empty("分钟样本不足", "至少需要十组连续分钟收益")
    from statistics import stdev

    sigma = stdev(ret)
    bars = ret[-55:]
    limit = max(0.001, max(map(abs, bars)))
    sc.line(6, 74, 234, 74, L)
    for i, v in enumerate(bars):
        height = abs(v) / limit * 30
        sc.rect(
            7 + i * 226 / len(bars),
            74 - height if v > 0 else 74,
            max(1, 226 / len(bars) - 1),
            max(1, height),
            sc.hue(v),
        )
    sc.text(7, 32, f"分钟波动 {sigma:.3f}%", 11)
    sc.text(233, 32, f"振幅 {amplitude:.2f}%", 10, B, True)
    return sc.finish(
        label(q) + " · 波动",
        str(len(ret)) + " 组",
        f"{clock(q)} {LABEL[q['state']]} · 非年化",
        f"{label(q)}日内采样振幅为{amplitude:.2f}%，按昨收计算。{len(ret)}组相邻分钟收益的样本标准差为{sigma:.3f}%，未年化。",
    )


def plain(text):
    return dict(id=uid(), answer=text, spoken=text, refs=[], ts=time.time())


NEXT = {
    "MAP": ["谁领涨", "谁领跌", "各市场表现"],
    "RANK": ["日内回撤", "成交量", "各市场表现"],
    "REL": ["日内回撤", "成交量", "事件针"],
    "QTE": ["日内位置", "相对强弱", "事件针"],
    "DD": ["日内位置", "成交量", "波动"],
    "RNG": ["日内回撤", "波动", "成交量"],
    "VAR": ["日内回撤", "日内位置"],
    "VOL": ["事件针", "日内位置", "日内回撤"],
    "FIN": ["盈利质量", "估值"],
    "VAL": ["经营验证", "盈利质量"],
    "EPS": ["经营验证", "估值"],
    "EVT": ["放大事件", "下一针", "日内回撤"],
    "CAL": ["提醒规则", "自选热力图"],
    "MON": ["日程", "自选热力图"],
    "BRF": ["事件针", "分时图"],
    "RSK": ["组合贡献", "回撤"],
    "PNL": ["压力测试", "相对强弱"],
}
METHOD = {
    "REL": "橙线是标的，蓝线是基准。两条线都相对各自昨收，只画共同分钟。",
    "DD": "从每个观测点往前找最高价，再算跌幅。最低处是这段时间的最大回撤。",
    "VOL": "只比较最近连续采样的增量成交量。橙柱高于窗口均量，不能单独说明买卖方向。",
    "RNG": "用最近价减去观测低点，再除以观测高低差。位置接近百分之百时接近观测高点。",
    "VAR": "柱子表示相邻分钟涨跌。标准差越大，观测到的分钟收益越分散。",
    "EVT": "事件针按公开时间对齐。时间接近不代表消息造成了行情变化。",
    "COR": "接近正一表示同向变化较多，接近负一表示反向变化较多。相关性不证明因果。",
    "RSK": "把假设权重乘以单股涨跌幅，其余标的价格保持不变。",
    "VAL": "退出市盈率越低，为了达到同样的回报，需要的盈利增速通常越高。这里是情景测算。",
    "MAP": "每格是一只自选。带休字的是休市快照，灰色不参加统计。",
    "RANK": "按各自上一收盘价计算涨跌幅，休市快照和盘中报价可能来自不同时间。",
}


def number(n):
    if n.isascii():
        return float(n)
    digits = "零一二三四五六七八九"
    if len(n) == 1 and n in digits:
        return digits.index(n)
    if n.count("十") == 1:
        a, b = n.split("十")
        if (not a or a in digits) and (not b or b in digits):
            return (digits.index(a) if a else 1) * 10 + (digits.index(b) if b else 0)
    return 0


class Desk:
    plain = staticmethod(plain)

    def __init__(self, rt):
        self.rt = rt
        self.images = OrderedDict()
        self.active = None
        self.pi_memory = []
        self.context = None
        self.generation = 0

    def dismiss(self, clear=False):
        self.rt.radar.last_touch = time.time()
        self.generation += 1
        self.pi_memory = []
        self.context = None
        self.active = None
        if clear:
            self.images.clear()
        self.rt.terminal.changed()

    def live(self):
        now = time.time()
        if self.context and now - self.context["ts"] >= 600:
            self.context = None
            self.pi_memory = []
        while self.images and now - next(iter(self.images.values()))[0] >= 600:
            self.images.popitem(last=False)
        if (
            self.active
            and self.active.get("auto")
            and (self.rt.e.cfg["quiet"] or self.rt.e.active(now))
        ):
            self.dismiss()
        if self.active and now - self.active["ts"] < (
            24 if self.active.get("auto") else 120
        ):
            return self.active
        self.active = None

    def image(self, key):
        item = self.images.get(key)
        if item and time.time() - item[0] < 600:
            return item[1]

    def focus(self):
        story = self.live()
        return (
            story["code"]
            if story and story["code"] in self.rt.e.cfg["watch"]
            else self.rt.e.cfg["selected"]
        )

    def request(self, text, local_ai=False):
        with self.rt.lock:
            self.rt.radar.last_touch = time.time()
            if re.fullmatch(BACK, text.strip()):
                self.dismiss()
                return plain("已回到原来的盯盘页。")
            if re.search(BLOCK, text) or BAD.search(text):
                return plain("我可以展示公开行情和风险情景，不执行交易或提供买卖建议。")
            ctx = (
                self.context
                if self.context and time.time() - self.context["ts"] < 600
                else {}
            )
            if (
                re.search(EXPLAIN, text)
                and self.live()
                and not re.search("回撤|估值|走势|对比|量能|成交量|波动", text)
            ):
                v = self.active
                extra = METHOD.get(v["key"], "")
                if extra and extra not in v["answer"]:
                    v["answer"] += "\n" + extra
                return dict(
                    plain(v["answer"]),
                    visual=v,
                    refs=v["refs"],
                    code=v["code"],
                    spoken=extra or v["spoken"],
                )
            if re.search(
                r"^(什么是|什么叫|给我解释一下什么是)|怎么计算|如何计算|的定义|有何区别|是什么意思",
                text,
            ):
                return None
            s = self.rt.e.view(time.time())
            named = symbols(s["rows"], text)
            if (
                ctx.get("preview")
                and not named
                and re.search(
                    "回撤|成交量|分时|估值|财报|对比|消息|新闻|大盘|走势|波动|为什么涨|为什么跌",
                    text,
                )
            ):
                return plain("这是临时快照，请先加入自选再查看该标的的详细分析。")
            if (
                ctx.get("edge_id")
                and not named
                and re.search("回撤|新闻|分时|走势|成交量|最近消息", text)
            ):
                return plain(
                    "这份简报支持同期对照和相关新闻。更多指标需要先把 QQQ 加入自选。"
                )
            if not re.search(SILENT, text):
                report = self.rt.radar.request(text, ctx, named)
                if report:
                    return report
            unknown = [
                k
                for k, (n, _) in market.CATALOG.items()
                if k not in s["watch"] and symbols([dict(code=k, name=n)], text)
            ]
            if unknown:
                return plain("该标的不在自选，请先添加代码。")
            if (
                not named
                and re.search(r"\d{5,6}|\b[A-Za-z]{2,6}\b", text)
                and not re.search(r"\b(PE|EPS|K)\b", text, re.I)
            ):
                return None
            key = next((k for k, p in INTENTS if re.search(p, text, re.I)), None)
            c = named[0] if named else ctx.get("code") or s["selected"]
            if re.search("当前跟踪|正在盯|选中标的|当前自选", text):
                c = s["selected"]
            if not key and ctx.get("key") == "RSK" and re.search("跌|权重|仓位", text):
                key = "RSK"
            if not key and re.search("画|看看|显示|切到|调出", text) and named:
                key = "QTE"
            if len(named) > 1 and key != "COR":
                key = "CMP"
            if (
                len(named) == 1
                and re.search(
                    "和它比|跟它比|跟刚才|对比|比较|比呢|比一下|比一比|相比|[跟和与].{1,12}比",
                    text,
                )
                and ctx.get("code") not in (None, c)
            ):
                if re.match(r"^(?:再|那|拿|请)?[跟和与]", text):
                    named.insert(0, ctx["code"])
                    c = named[0]
                else:
                    named.append(ctx["code"])
                key = "CMP"
            if not key and named and re.search("换成|换到|切到|呢|也看", text):
                key = ctx.get("key", "QTE")
                if key in ("CMP", "RAD", "EDGE"):
                    key = "QTE"
            if re.search("灯|为什么|为何|原因|怎么回事|最近的提醒|提醒历史", text):
                return None
            if local_ai and key == "BRF" and not re.search(r"展示|列表|简报", text):
                return None
            if not key:
                return None
            if re.search(
                r"过去.{0,4}[年月周]|上周|上个月|去年|近.{1,4}[天周月年]|今年以来|昨天",
                text,
            ) and key not in ("CAL", "MON"):
                return plain(
                    "这类图目前只覆盖已有日内采样和已取得的报告期，无法按你指定的时段回答。"
                )
            if (
                not named
                and re.search(r"^[a-zA-Z]{2,6}", text)
                and not re.match(r"^(?:PE|EPS|K线)", text, re.I)
            ):
                return plain("没有识别到对应的自选代码。")
            if (
                local_ai
                and key == "QTE"
                and not re.search("走势|分时|图|看|显示|换|切到|呢", text)
                and not ctx
            ):
                return None
            if (
                not named
                and re.search(
                    r"[\u4e00-\u9fff]{2,}的(?:股价|回撤|走势|财报|估值|成交量)", text
                )
                and not re.search("当前|这只|选中|它的|今天|刚才|看看|我的", text)
            ):
                return plain("请说出自选里的股票名称或代码，避免看错标的。")
            if c not in s["watch"]:
                return None
            return self.compose(key, c, text, named, ctx)

    def compose(self, key, c, text, named, ctx, original=None):
        terminal = self.rt.terminal
        opts = (
            dict(ctx.get("params", {}))
            if ctx.get("key") == key and ctx.get("code") == c
            else {}
        )
        if key == "RSK":
            m = re.search(
                r"跌(?:了|去|幅|到)?\s*(?:百分之)?\s*(\d+(?:\.\d+)?|[一二三四五六七八九十]+)\s*(?:%|个点|个百分点|个百分[点比])?",
                text,
            )
            if m:
                n = number(m[1])
                if not 1 <= n <= 30 or n != int(n) or "跌到" in text:
                    return plain("请给出百分之一到百分之三十之间的整数跌幅。")
                opts["shock"] = -int(n)
            wt = re.search(
                r"(?:权重|占比|仓位|占)(?:为|是)?\s*(?:百分之)?(\d+(?:\.\d+)?|[一二三四五六七八九十]+)\s*%?",
                text,
            )
            if wt:
                n = number(wt[1])
                if not 1 <= n <= 100 or n != int(n):
                    return plain("请给出百分之一到百分之百之间的假设权重。")
                opts["weight"] = int(n)
        if key == "EVT":
            if "下一针" in text or "上一针" in text:
                opts["offset"] = opts.get("offset", 0) + (1 if "下一针" in text else -1)
            if "放大" in text:
                opts["zoom"] = True
            if "全图" in text:
                opts["zoom"] = False
            period = re.search(r"(\d+|[一五十三]+)\s*分钟", text)
            if period:
                if number(period[1]) not in (1, 5, 15, 30):
                    return plain("事件图支持一、五、十五或三十分钟采样。")
                opts["period"] = int(number(period[1]))
        s, o, pages = terminal.snapshot(
            c, opts, named if len(named) > 1 and key == "COR" else None
        )
        rows = {q["code"]: q for q in s["rows"]}
        q = rows[c]
        desc = TITLES[key]
        codes = [c]
        if key == "RANK":
            scene = ranking(s, bool(re.search("跌|最弱|最低|拖后腿", text)))
            c = getattr(scene, "leader", c)
        elif key == "CMP":
            if len(named) != 2:
                return plain("请指定两只自选做比较。")
            codes = named
            scene = pair(s, *[rows[k] for k in codes])
        elif key in ("VAR", "RNG"):
            scene = intraday(s, q, key)
        else:
            scene = pages[key]
        if (
            key in ("REL", "COR")
            and re.search("恒指|恒生", text)
            and "恒生指数" not in scene.note
        ):
            return plain("暂时没有对齐的恒生指数数据，不能用其他自选代替恒指。")
        if (
            key == "COR"
            and len(named) > 1
            and (len(named) != 2 or region(named[0]) != region(named[1]))
        ):
            return plain("分钟相关性只比较相同市场、交易时间对齐的自选。")
        answer = scene.note
        if key == "VOL" and "窗口平均" in answer:
            answer = label(q) + "，" + answer.replace("x。", " 倍。")
        if key == "DD" and q["history"]:
            answer = label(q) + "，" + answer
        if key == "EVT" and not scene.refs and len(q["history"]) < 2:
            answer = "采样点不足，还不能还原事件附近的走势。"
        global_view = key in ("RANK", "MAP", "GLO", "CAL", "MON", "YLD")
        if s["source"] == "demo":
            line = "演示回放 · 非真实行情"
        elif key in ("FIN", "EPS"):
            line = (
                "富途 OpenD · 按报告期"
                if s["source"] in ("opend", "mixed")
                else "当前源未启用财务数据"
            )
        elif key == "YLD":
            line = "美国财政部 · 日度"
        elif key in ("CAL", "MON"):
            line = "本机设置 · 北京时间"
        elif key == "BRF":
            line = "公开标题与提醒 · 近 24 小时"
        elif global_view:
            line = (
                "、".join(dict.fromkeys(r["provider"] for r in rows.values()))
                + " · 各市场当地时间"
            )
        else:
            line = " / ".join(
                f"{label(rows[x])} · {rows[x]['provider']} {clock(rows[x])} {LABEL[rows[x]['state']]}"
                for x in codes
            )
        if original:
            answer = original["answer"]
            spoken = original["spoken"]
            refs = original.get("refs", [])
        else:
            refs = [x for x in scene.refs if x.get("link")]
            spoken = (
                "演示回放。"
                if s["source"] == "demo"
                else "休市快照。"
                if q["state"] == "closed"
                and not global_view
                and key not in ("FIN", "EPS", "BRF", "QTE")
                else ""
            ) + answer
            answer = answer + "\n" + line
        if re.search(SILENT, text):
            return dict(plain(answer), code=c, refs=refs, spoken=spoken)
        if s["source"] == "demo" and "演示" not in str(scene.ops):
            scene.rect(197, 114, 43, 21, "#432f15")
            scene.text(234, 124, "演示", 10, A, True)
        anchor = ctx.get("report") if ctx.get("code") == c else None
        return self.present(
            scene, key, c, desc, answer, spoken, line, refs, opts, text, report=anchor
        )

    def present(
        self, scene, key, c, desc, answer, spoken, line, refs, opts, text, **extra
    ):
        png = paint(tuple(scene.ops))
        frame = image_frame(png)
        now = time.time()
        item = dict(
            id=uid(),
            key=key,
            code=c,
            title=desc,
            answer=answer,
            spoken=spoken,
            source=line,
            ts=now,
            refs=refs,
            checksum=frame[0],
            params=opts,
            next=NEXT.get(key, ["分时图", "日内回撤", "成交量"]),
            question=text,
        )
        item.update(extra)
        self.images[item["id"]] = (now, png, frame)
        while len(self.images) > 12:
            self.images.popitem(last=False)
        self.active = self.context = item
        self.rt.terminal.changed()
        return dict(plain(answer), code=c, refs=refs, spoken=spoken, visual=item)
