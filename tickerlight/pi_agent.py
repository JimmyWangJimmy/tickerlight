"""Pi research session for the Cardputer. No account operations or shell tools."""

import json
import os
import re
import select
import shutil
import subprocess
import time
from pathlib import Path

from . import market, evidence, subjects
from .edge import BASE, FUND, PLANS, bp, chart, comparison, timestamp
from .engine import check
from .lookup import QQQ, code_for
from .terminal import A, B, G, L, Scene, pct, short

TOOLS = {
    "summary": ("行情简报", "刷新报价、价格涨跌、整体概览、总结"),
    "relative": ("对比大盘", "和标普五百 SPY 比较，强弱、跑赢或落后多少"),
    "rank": ("个股排名", "横向比较微软、英伟达、苹果，谁强谁弱，排序和差距"),
    "band": ("高低区间", "日内高低点、振幅、开盘价、从最高点回落多少、价格位置"),
    "tape": ("区间量价", "多个交易日的区间收益、成交量、量能确认、放量和缩量"),
    "news": ("查询新闻", "查找资讯、消息、最新报道、事件、验证涨跌原因，不能推断因果"),
    "outside": (
        "其他任务",
        "明确询问另一标的、退出、交易、无关任务或本工具不支持的功能",
    ),
}
PROMPT = """你是金融终端的工具调度员，默认延续刚才的讨论。根据当前问题的真实意图选择最合适的一个工具。优先当前问题而非上轮。只输出工具中文名，不要解释。"""

RUNNER = Path(__file__).resolve().parents[1] / "pi" / "research.mjs"
PROMPT += """
例子：
想知道媒体怎么说，或想找涨跌的解释、催化剂 → 查询新闻
与基准指数相比有没有优势 → 对比大盘
多家公司谁更强、谁落后、龙头和末位的差距 → 个股排名
开盘到现在的波动幅度如何，离低点远吗 → 高低区间
成交量是否跟上，过去几个交易日的表现 → 区间量价
整体概况、最新净价 → 行情简报
换成特斯拉、买股票、无关问题 → 其他任务"""
VIEWS = {
    "summary": "行情快照",
    "relative": "强弱对照",
    "rank": "样本排序",
    "band": "区间位置",
    "news": "新闻证据",
    "tape": "区间量价",
}
REGISTRY = dict(
    TOOLS,
    **{
        "draw_" + name: (label + "图", "用已核验的结果绘制" + label + "，结束本轮")
        for name, label in VIEWS.items()
    },
)
NAMES = {
    "MSFT": "微软",
    "AAPL": "苹果",
    "NVDA": "英伟达",
    "SPY": "标普五百基金",
    "QQQ": "三个 Q",
}


def portable(text):
    for code, word in NAMES.items():
        text = text.replace(code, word)
    return text


def band_stats(q):
    if (
        not all(k in q for k in ("open", "low", "high"))
        or not q["low"] <= q["last"] <= q["high"]
        or q["low"] >= q["high"]
    ):
        return {}
    return dict(
        position=round(100 * (q["last"] - q["low"]) / (q["high"] - q["low"]), 1),
        amplitude=round((q["high"] - q["low"]) / q["prev"] * 100, 2),
        below=round((1 - q["last"] / q["high"]) * 100, 2),
        distance=round(q["high"] - q["last"], 2),
    )


def band_chart(f, data, reverse):
    sc = Scene("EDGE", reverse)
    q = f["quote"]
    if data:
        value = f"{q['last']:.2f}"
        sc.text(5, 38, value, min(21, 192 / len(value)))
        sc.text(234, 38, f"距高点 {data['below']:.2f}%", 12, A, True)
        sc.rect(9, 60, 222, 5, G)
        x = 9 + 222 * data["position"] / 100
        if x > 10:
            sc.rect(9, 60, x - 9, 5, B)
        sc.rect(x - 2, 54, 4, 17, A)
        sc.text(6, 81, f"低 {q['low']:.2f}", 11, L)
        sc.text(235, 81, f"高 {q['high']:.2f}", 11, L, True)
        sc.text(6, 101, f"位置 {data['position']:.1f}%", 12, B)
        sc.text(234, 101, f"振幅 {data['amplitude']:.2f}%", 11, right=True)
    else:
        sc.text(8, 62, "无有效高低区间", 14, A)
    return sc.finish(
        q["code"][2:] + " · 区间位置",
        f["status"] if "status" in f else PLANS[f["plan"]],
        f["sourceShort"],
        "",
    )


def in_scope(rt, text):
    # Resolve the instrument, not the requested analysis. Keep explicit terminal
    # commands, ordinary ticker lookups, other securities and safety outside Pi.
    from .briefing import BACK, BAD, BLOCK

    if re.search(BLOCK, text) or BAD.search(text) or re.fullmatch(BACK, text.strip()):
        return False
    ctx = rt.desk.context or {}
    explicit = QQQ.search(text)
    if not explicit and (ctx.get("code") != FUND or time.time() - ctx["ts"] >= 600):
        return False
    if re.fullmatch(r"(?:US\.)?[A-Z]{1,5}|\d{5,6}", text.strip(), re.I):
        return False
    if not explicit:
        if code_for(text) not in (None, FUND):
            return False
        # Explicitly naming another ticker must not inherit QQQ by accident.
        if any(
            t.upper() not in NAMES
            for t in re.findall(
                r"(?<![A-Za-z])(?:US\.)?([A-Za-z]{2,5})(?![A-Za-z])", text, re.I
            )
        ):
            return False
        if any(
            c != FUND and name in text and c[2:] not in NAMES
            for c, (name, _) in market.CATALOG.items()
        ):
            return False
    return True


class Session:
    """One question. Pi owns tool scheduling; Python owns inference and capabilities."""

    registry = REGISTRY

    def __init__(self, rt, model, question, epoch, job=0):
        self.job = job
        self.rt, self.model, self.question, self.epoch = rt, model, question, epoch
        self.started = time.monotonic()
        self.trace = []
        self.data = {}
        self.notes = {}
        self.refs = []
        self.view = None
        self.facts = None
        self.edge = rt.edge
        with rt.lock:
            self.ctx = rt.desk.context
            self.generation = rt.desk.generation
            self.mode = rt.e.cfg["source"]
            self.last = self.edge.last
            rt.radar.last_touch = time.time()
            self.history = []
            if (
                self.ctx
                and self.ctx.get("code") == FUND
                and time.time() - self.ctx["ts"] < 600
            ):
                self.history = (
                    getattr(rt.desk, "pi_memory", []) if self.ctx.get("pi") else []
                ) or [self.ctx["title"]]

    def validate(self):
        rt = self.rt
        check(time.monotonic() - self.started < 34, "Pi 本轮查询超时，请重试")
        check(
            rt.desk.generation == self.generation
            and rt.desk.context is self.ctx
            and rt.e.cfg["source"] == self.mode
            and (self.epoch is None or rt.voice.epoch == self.epoch)
            and (self.epoch is not None or rt.voice.stage in ("idle", "quiet", "off", "error")),
            "话题已切换，停止本次研究",
        )
        if self.registry is REGISTRY:
            check(self.edge.view()["ready"], "掌机已断开，停止本次研究")

    def choose(self, observations):
        check([x[0] for x in observations] == self.trace, "Pi 工具记录不一致")
        if len(observations) == 1:
            first = observations[0][0]
            if first == "news":
                choices = {"只看新闻": "draw_news", "新闻加市场对比": "relative"}
                guide = "判断用户的需求。默认只看新闻。只有明确要求比较价格和大盘表现，才同时分析市场对比。"
            else:
                guide = "判断问句是否涉及新闻、解释原因。不要猜测，按字面意思回答。例：为什么跌了？是。股票涨了多少？否。查消息？是。强弱对比？否。仅回答是或否。"
                selected = self.model.choose(guide, self.question[:240], ["是", "否"])
                if selected == "是":
                    # Recheck before spending the news budget on a numerical question.
                    selected = self.model.choose(
                        "这个用户是否明确要求查询新闻、消息或原因？仅回答是或否。",
                        self.question[:240],
                        ["是", "否"],
                    )
                return "news" if selected == "是" else "draw_" + first
            selected = self.model.choose(
                guide + "只输出一个选项。",
                {"选项": list(choices), "问题": self.question[:240]},
                choices,
            )
            return choices[selected]
        if not observations:
            options = list(TOOLS)
            guide = PROMPT
        else:
            options = [
                "draw_" + name for name in self.trace if name != "news" or self.refs
            ]
            guide = "按问题选一个最有信息量的图表。如果没有匹配的新闻，就展示验证过的行情分析图。只输出图表名。"
        labels = {REGISTRY[k][0]: k for k in options}
        data = {
            "可用工具": {label: REGISTRY[k][1] for label, k in labels.items()},
            "话题": "QQQ",
            "前文": self.history[-2:],
            "工具结果": {TOOLS[k][0]: v for k, v in observations},
            "当前问题": self.question[:240],
        }
        label = self.model.choose(guide, data, labels)
        check(label in labels, "Pi 工具选择无效")
        return labels[label]

    def prices(self, refresh):
        if self.facts:
            return
        now = time.time()
        f = self.last
        age = now - f["ts"] if f else 9999
        if (
            self.job
            or not f
            or age > 90
            or (refresh and age > 12)
            or market.status(f["quote"], now)
            != ("closed" if f["plan"] == "REVIEW" else "fresh")
        ):
            self.facts = self.edge.run(job=self.job, epoch=self.epoch, for_pi=True)
            self.origin = "OpenD 新快照"
        else:
            self.facts = f
            self.origin = "OpenD 同批快照"
        self.validate()

    def execute(self, name):
        self.validate()
        if name == "outside":
            return {}, True
        if name.startswith("draw_"):
            self.view = name[5:]
            check(self.view in self.data, "缺少图表数据")
            return {}, True
        check(name in TOOLS and name not in self.notes, "重复或无效工具")
        self.prices(name == "summary")
        f = self.facts
        q = f["quote"]
        rows = f["rows"]
        datum = {"涨跌": pct(q["change"]), "状态": PLANS[f["plan"]]}
        if name == "summary":
            note = f"QQQ 快照价 {q['last']:.2f} 美元，昨收 {q['prev']:.2f}，涨跌 {pct(q['change'])}。{comparison(f['gap'])}。"
            datum["价格"] = q["last"]
        if name == "relative":
            spy = next((r for r in rows if r["code"] == BASE), None)
            note = (
                f"QQQ {pct(q['change'])}，SPY {pct(spy['change'])}，{comparison(f['gap'])}。"
                if spy
                else "缺少同期 SPY 报价，无法判断相对强弱。"
            )
            datum["相对基点"] = f["gap"]
        if name == "rank":
            peers = sorted(
                [r for r in rows if r["code"] not in (FUND, BASE)], key=bp, reverse=True
            )
            datum["样本"] = {r["code"][2:]: pct(r["change"]) for r in peers}
            note = "参考股数据不足，不能排名。"
            if len(peers) > 1:
                top, bottom = peers[0], peers[-1]
                note = (
                    f"参考股中 {top['code'][2:]} 最强，{pct(top['change'])}。"
                    f"{bottom['code'][2:]} 最弱，{pct(bottom['change'])}。"
                    f"相差 {(bp(top) - bp(bottom)) / 100:.2f} 个百分点。仅比较涨跌，不代表指数贡献。"
                )
        if name == "band":
            datum = band_stats(q)
            note = (
                f"QQQ 报 {q['last']:.2f} 美元，比高点 {q['high']:.2f} 低 {datum['distance']:.2f} 美元，"
                f"相差 {datum['below']:.2f}%。位于高低区间的 {datum['position']:.1f}%，振幅 {datum['amplitude']:.2f}%。"
                if datum
                else "快照没有有效高低区间，无法测算。"
            )
        if name == "tape":
            self.tape, note, datum = evidence.study(
                FUND, self.question, self.rt.e.cfg["invert"]
            )
        if name == "news":
            self.refs, ok = self.rt.terminal.news.lookup(
                FUND, market.CATALOG[FUND][0], budget=5, limit=3
            )
            self.news_ok = ok
            datum = {"匹配标题数": len(self.refs), "来源可用": ok}
            if self.refs:
                x = self.refs[0]
                date = market.local(FUND, x["ts"]).strftime("%m/%d %H:%M")
                note = f"{date} 美东，{x['site']}《{x['title']}》。仅凭标题不能认定涨跌原因。"
            else:
                note = (
                    "过去 24 小时，已返回的来源里没有匹配 QQQ 的标题，无法核实涨跌原因。"
                    if ok
                    else "新闻源暂不可用，无法确认有没有新报道。"
                )
        self.data[name] = datum
        self.notes[name] = note
        return datum, False

    def present(self):
        with self.rt.lock:
            self.validate()
            if self.trace == ["outside"]:
                return self.rt.desk.plain(
                    "请说明想研究的标的或比较对象。我可以查公开数据，不能交易。"
                )
            v = self.view
            f = self.facts
            check(v in self.notes and self.edge.last is f, "简报已更新，请重新提问")
            q = f["quote"]
            title = VIEWS[v]
            state = PLANS[f["plan"]]
            check(
                market.status(q, time.time())
                == ("closed" if f["plan"] == "REVIEW" else "fresh"),
                "报价已过期，请刷新",
            )
            reverse = self.rt.e.cfg["invert"]
            if v == "tape":
                sc = self.tape
            elif v == "band":
                sc = band_chart(f, self.data[v], reverse)
            elif v == "rank":
                sorted_rows = sorted(f["rows"], key=bp, reverse=True)
                sc = chart(dict(f, rows=sorted_rows), "peers", reverse)
            elif v == "news":
                sc = chart(dict(f, refs=self.refs, ok=self.news_ok), "news", reverse)
            else:
                sc = chart(f, "summary", reverse)
            if "news" in self.notes:
                f.update(refs=self.refs, ok=self.news_ok)
            source = f"富途 OpenD · {timestamp(q)} 美东 · {state}"
            steps = [self.origin] + [REGISTRY[x][0] for x in self.trace]
            self.edge.steps = ["Pi · 本地 Qwen", *steps]
            self.edge.error = ""
            ordered = [self.notes[v]] + [
                note for k, note in self.notes.items() if k != v
            ]
            narration = [state + "。"]
            for key in [v] + [k for k in self.notes if k != v]:
                if key == "news" and self.refs:
                    headline = self.refs[0]
                    narration.append(
                        "相关标题，" + short(headline["title"], 30) + "。不能据此归因。"
                    )
                elif key == "news" and len(ordered) > 1:
                    narration.append(
                        "未找到可解释涨跌的报道。" if self.news_ok else "新闻暂不可用。"
                    )
                elif key == "band" and self.data[key]:
                    d = self.data[key]
                    narration.append(
                        f"QQQ 报 {q['last']:.2f} 美元，比高点低 {d['distance']:.2f} 美元，处在区间的 {d['position']:.1f}%。"
                    )
                else:
                    narration.append(self.notes[key])
            spoken = portable("".join(narration))
            answer = "\n".join([*ordered, source])
            self.rt.desk.pi_memory = (
                self.history
                + [
                    self.question[:68]
                    + " → "
                    + title
                    + (" " + ordered[0][:72] if v != "news" else "")
                ]
            )[-3:]
            return self.rt.desk.present(
                sc,
                "EDGE",
                FUND,
                title,
                answer,
                spoken,
                source,
                self.refs,
                {},
                self.question,
                pi=list(self.trace),
                pi_steps=steps,
                edge_id=f["job"],
                edge_page=v,
                next=[
                    x
                    for k, x in [
                        ("band", "离高点还有多远"),
                        ("rank", "几只参考股怎么排"),
                        ("relative", "和大盘相比呢"),
                        ("news", "有没有报道佐证"),
                    ]
                    if k != v
                ][:3],
            )

    def run(self):
        node = shutil.which("node")
        check(node and RUNNER.is_file(), "未安装 Pi 本地运行环境")
        with subprocess.Popen(
            [node, str(RUNNER)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env={"PATH": os.path.dirname(node)},
            bufsize=0,
        ) as p:

            def send(**data):
                p.stdin.write((json.dumps(data, ensure_ascii=False) + "\n").encode())

            try:
                send(question=self.question[:240], registry=self.registry)
                expected = None
                for _ in range(9):
                    self.validate()
                    check(select.select([p.stdout], [], [], 4)[0], "Pi 工具进程超时")
                    line = p.stdout.readline(16000)
                    check(line.endswith(b"\n"), "Pi 未启动，请检查本机依赖")
                    msg = json.loads(line)
                    if msg["kind"] == "infer" and not expected:
                        expected = self.choose(msg["observations"])
                        send(name=expected)
                    elif (
                        msg["kind"] == "execute"
                        and expected
                        and msg["name"] == expected
                    ):
                        result, done = self.execute(expected)
                        self.trace.append(expected)
                        expected = None
                        send(data=result, terminate=done)
                    elif (
                        msg["kind"] == "end"
                        and msg["ok"]
                        and msg["trace"] == self.trace
                    ):
                        return self.present()
                    else:
                        raise ValueError("Pi 工具协议异常")
                raise ValueError("本轮工具调用已达上限")
            finally:
                if p.poll() is None:
                    p.kill()


WATCH_VIEWS = {
    "tape": ("区间量价", "多个交易日、量能是否跟上、几天的涨跌表现"),
    "QTE": ("价格走势", "当前报价、涨跌、分时表现"),
    "REL": ("对比大盘", "查看基准指数和股票的相对走势"),
    "RNG": ("高低区间", "当前价格在高低点之间的位置和振幅"),
    "DD": ("回撤", "从盘中高点回落多少"),
    "VOL": ("成交量", "放量缩量、成交节奏"),
    "BRF": ("查询新闻", "核查标的相关新闻和消息来源"),
    "EVT": ("事件针", "消息出现的时间与当时走势、事件图"),
    "FIN": ("财报", "查营收利润等财务指标"),
    "VAL": ("估值", "市盈率、估值与增长假设"),
}


def research_session(rt, model, text, epoch):
    """Resolve a security and policy boundary before giving Pi any tools."""
    from .briefing import BACK, BAD, BLOCK, SILENT

    text = subjects.clean(text)

    if not getattr(type(model), "choose", None):
        return None
    if (
        re.search(BLOCK, text)
        or BAD.search(text)
        or re.fullmatch(BACK, text.strip())
        or re.search(SILENT, text)
        or re.fullmatch(r"(?:US\.)?[A-Z]{1,5}|\d{5,6}", text.strip(), re.I)
    ):
        return None
    with rt.lock:
        if rt.e.cfg["source"] == "demo":
            return None
        codes = subjects.named(rt, text)
        ctx = rt.desk.context or {}
        if time.time() - ctx.get("ts", 0) >= 600:
            ctx = {}
        if not codes and re.search(
            "自选|提醒|日程|组合|所有股票|全球|回到|返回|这张图|这屏", text
        ):
            return None
        if (
            len(codes) == 1
            and ctx.get("code")
            and ctx["code"] != codes[0]
            and re.search(r"^(那|再|如果|拿|它|这只)?(跟|和|比|对比|与)", text)
        ):
            codes = [ctx["code"], *codes]
        if not codes and ctx.get("pair"):
            if re.search("前者|第一只|后者|第二只", text):
                codes = [ctx["pair"][int(bool(re.search("后者|第二只", text)))]]
            elif re.search("它|这只|那个|这家|这个", text):
                return Clarify(
                    rt,
                    "刚才比较了 "
                    + "、".join(x.upper() for x in ctx["pair"])
                    + "。想问哪一只？可以说代码或「前者」「后者」。",
                )
            else:
                codes = ctx["pair"]
        if not codes and re.search("换成|换一只|另一只|换个标的|另一个公司", text):
            return Clarify(rt, "请告诉我公司名称或股票代码，避免沿用上一只标的。")

        if len(codes) > 4:
            return Clarify(rt, "每次最多对照四只，请缩小范围。")
        if code_for(text) and not QQQ.search(text):
            return None
        if not codes and ctx.get("report"):
            return None
        if not codes and ctx.get("code"):
            codes = [ctx["code"]]
        if not codes and re.search(
            "涨跌|高点|量价|涨了|跌了|股价|成交量|大盘|区间|新闻|涨幅", text
        ):
            codes = [rt.e.cfg["selected"]]
        if not codes:
            return None
        if (
            codes == [FUND]
            and rt.edge.view()["ready"]
            and rt.e.cfg["source"] in ("mixed", "opend")
        ):
            return Session(rt, model, text, epoch)
        return WatchSession(rt, model, text, epoch, codes)


class Clarify:
    def __init__(self, rt, text):
        self.rt, self.text = rt, text

    def run(self):
        return self.rt.desk.plain(self.text)


class WatchSession(Session):
    """Choose and compose evidence for named, transient and watchlist instruments."""

    registry = {
        **WATCH_VIEWS,
        "CMP": ("同期对照", "核查指定标的能否比较，再比较涨跌"),
        "draw": ("绘制图表", "仅展示已获取的指标"),
        "outside": ("其他功能", "不支持的操作"),
    }

    def __init__(self, rt, model, question, epoch, codes):
        super().__init__(rt, model, question, epoch)
        self.codes = codes
        self.code = codes[0]
        self.rows = []
        self.origin = rt.e.source(self.code)
        self.scene = None
        self.description = ""
        self.prior = (self.ctx or {}).get("edge_page") or (
            (self.ctx or {}).get("pi") or [""]
        )[0]

    def choose(self, observations):
        check([x[0] for x in observations] == self.trace, "Pi 工具记录不一致")
        if observations:
            if (
                len(self.trace) == 1
                and "BRF" not in self.trace
                and re.search(
                    "新闻|报道|消息|资讯|原因|解释|为何|为什么|催化", self.question
                )
            ):
                return "BRF"
            if (
                self.trace == ["BRF"]
                and self.refs
                and self.code in self.rt.e.cfg["watch"]
                and len(self.rt.e.quotes.get(self.code, {}).get("history", [])) >= 2
            ):
                options = {"绘制图表": "draw", "事件针": "EVT"}
                return options[
                    self.model.choose(
                        "要看报道时间附近的走势选事件针，其他选绘制图表。",
                        {"问题": self.question, "证据": observations},
                        options,
                    )
                ]
            return "draw"
        if len(self.codes) > 1:
            return "CMP"
        options = {v[0]: k for k, v in WATCH_VIEWS.items()}
        previous = {
            "band": "RNG",
            "summary": "QTE",
            "relative": "REL",
            "news": "BRF",
        }.get(self.prior, self.prior)
        if (
            previous in WATCH_VIEWS
            and re.fullmatch(
                r"(?:那|换成|再看|看看|那么|改看|换到|再来)?[^，,。？\s]{1,10}呢[。？?]?",
                self.question,
            )
            and subjects.named(self.rt, self.question)
        ):
            if not re.search(
                "新闻|成交|量|涨|跌|高点|低点|大盘|价格|股价", self.question
            ):
                return previous
        prompt = "选择本次最适合的证券研究工具。只返回一个工具名。离高点多远、低点、开盘价、振幅选高低区间；多日表现或量能确认选区间量价；与大盘谁跑赢选对比大盘；昨天收盘和最新报价选价格走势；消息和原因选查询新闻。"
        name = self.model.choose(
            prompt,
            {
                "选项": {k: WATCH_VIEWS[v][1] for k, v in options.items()},
                "标的": self.code,
                "上轮": previous,
                "问题": self.question[:240],
            },
            options,
        )
        return options[name]

    def execute(self, name):
        self.validate()
        if name == "draw":
            return {}, True
        check(name in self.registry and name not in self.data, "无效的研究工具")
        rt = self.rt
        c = self.code
        reverse = rt.e.cfg["invert"]
        if name == "BRF":
            self.refs, self.news_ok = rt.terminal.news.lookup(
                c,
                market.CATALOG.get(c, (subjects.EXTRA.get(c, c[2:]),))[0],
                budget=4,
                limit=3,
            )
            if self.refs:
                x = self.refs[0]
                line = (
                    x["site"]
                    + " · "
                    + market.local(c, x["ts"]).strftime("%m/%d %H:%M %Z")
                )
                self.notes[name] = (
                    line + " · " + x["title"] + "。仅凭标题不能认定涨跌原因。"
                )
            else:
                self.notes[name] = (
                    "近 24 小时未匹配相关标题，无法归因。"
                    if self.news_ok
                    else "新闻源暂不可用，无法核实报道。"
                )
            if not self.view:
                from .handheld import textblock

                self.scene = Scene(name, reverse)
                textblock(
                    self.scene, self.refs[0]["title"] if self.refs else self.notes[name]
                )
                self.origin = line if self.refs else "公开报道 · 近 24 小时"
                self.scene.finish(c.upper(), "相关报道", self.origin, self.notes[name])
                self.view = name
            self.data[name] = {"匹配标题数": len(self.refs)}
        elif name == "tape":
            self.scene, self.notes[name], self.data[name] = evidence.study(
                c, self.question, reverse
            )
            self.origin = "腾讯财经 · " + self.data[name]["end"] + " · 日线"
            self.view = name
        elif name in ("CMP", "REL", "QTE", "RNG", "DD", "VOL"):
            if name == "REL":
                proxy = {
                    "us": "usSPY",
                    "hk": "hk800000",
                    "sh": "sh000001",
                    "sz": "sz399001",
                }[c[:2]]
                check(proxy != c, "请另选比较基准。")
                check(
                    proxy != "hk800000" or market.provider(self.mode, c) == "opend",
                    "当前数据源缺少恒指对照",
                )
                self.codes = [c, proxy]
            if name == "VOL" and not re.search("分时|盘中|分钟", self.question):
                self.scene, self.notes[name], self.data[name] = evidence.study(
                    c, self.question, reverse
                )
                self.origin = "腾讯财经 · " + self.data[name]["end"] + " · 日线"
                self.view = name
                return self.data[name], False
            self.rows = evidence.read(rt, self.codes, self.mode)
            self.origin = "\n".join(evidence.source(r) for r in self.rows)
            q = self.rows[0]
            self.data[name] = {"涨跌": pct(q["change"]), "状态": q["state"]}
            self.view = name
            if len(self.rows) > 1:
                self.scene, self.notes[name], aligned = evidence.contrast(
                    self.rows, reverse
                )
                self.data[name]["同期"] = aligned
            elif name in ("RNG", "DD") and band_stats(q):
                stats = band_stats(q)
                self.scene = band_chart(
                    {
                        "quote": q,
                        "status": evidence.LABEL[q["state"]],
                        "sourceShort": q["provider"]
                        + " "
                        + market.local(c, q["ts"]).strftime("%m/%d %H:%M"),
                    },
                    stats,
                    reverse,
                )
                self.notes[name] = (
                    f"{q['name']}报 {q['last']:.2f} {evidence.unit(c)}。距高点 {q['high']:.2f} 低 {stats['distance']:.2f}，低 {stats['below']:.2f}%。低点 {q['low']:.2f}，区间位置 {stats['position']:.1f}%，振幅 {stats['amplitude']:.2f}%。"
                )
            elif c not in rt.e.cfg["watch"] or name == "QTE":
                self.scene = Scene("QTE", reverse)
                self.scene.text(6, 45, f"{q['last']:.2f}", 21)
                self.scene.text(
                    235, 45, pct(q["change"]), 16, self.scene.hue(q["change"]), True
                )
                self.scene.text(
                    6, 76, "昨收 " + f"{q['prev']:.2f} " + evidence.unit(c), 13, L
                )
                self.scene.text(6, 99, short(q["name"], 18), 11, A)
                self.scene.finish(
                    c.upper(),
                    evidence.LABEL[q["state"]],
                    q["provider"]
                    + " "
                    + market.local(c, q["ts"]).strftime("%m/%d %H:%M %Z"),
                    "",
                )
                self.notes[name] = (
                    f"{q['name']}报 {q['last']:.2f} {evidence.unit(c)}，昨收 {q['prev']:.2f}，变动 {pct(q['change'])}。"
                    + ("缺少所需分时或高低数据。" if name != "QTE" else "")
                )
        else:
            check(c in rt.e.cfg["watch"], "该分析需要分时或财报缓存，请先加入自选。")
            self.data[name] = {"标的": c}
            self.view = name
            self.scene = None
        return self.data[name], False

    def present(self):
        rt = self.rt
        with rt.lock:
            self.validate()
            c = self.code
            if self.refs and c in rt.e.cfg["watch"]:
                rt.terminal.headlines[c] = self.refs
            if self.scene:
                answer = "\n".join([*self.notes.values(), self.origin])
                spoken = (
                    evidence.LABEL[self.rows[0]["state"]] + "。" if self.rows else ""
                ) + "".join(self.notes.values())
                result = rt.desk.present(
                    self.scene,
                    self.view,
                    c,
                    self.registry[self.view][0],
                    answer,
                    spoken,
                    self.origin,
                    self.refs,
                    {},
                    self.question,
                    preview=c not in rt.e.cfg["watch"],
                    pair=self.codes if self.view == "CMP" else [],
                    next=["区间位置", "近五日量价", "相关新闻"],
                )
            else:
                result = rt.desk.compose(
                    self.view, c, self.question, [c], self.ctx or {}
                )
            if result.get("visual"):
                result["visual"].update(
                    pi=self.trace,
                    pi_steps=[self.origin] + [self.registry[k][0] for k in self.trace],
                )
            return result
