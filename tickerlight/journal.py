"""Connect the observation ledger to Radar, Pi, G0 and the desktop."""

import re
import time
from collections import OrderedDict

from . import harness, intraday, ledger, market, subjects
from .briefing import BLOCK, BAD, SILENT
from .engine import check
from .pi_agent import Session
from .terminal import A, G, L, Scene, short

PROMPTS = {
    "challenge": r"反证|反面|唱反调|相反|推翻|不支持|质疑|有何风险|看错|反驳|反过来看",
    "verify": r"怎么验证|如何验证|下一步|接下来(看|盯|验证)|验证条件",
    "brief": r"今日研究|今天研究|今日焦点|今天.*关注什么|研究重点|研究一下自选|研究简报|值得我关注|研究结论|现在呢|更新研究",
}
FOLLOW = {
    "flow": "量能支持吗",
    "relative": "对照谁",
    "events": "有哪些报道",
    "finance": "财务背景",
    "challenge": "有什么反证",
    "verify": "下一步看什么",
    "brief": "研究简报",
}


def intent(text, review=False):
    if re.search(BLOCK + "|提醒|交易|下单|密码|买进|卖掉|重仓", text) or BAD.search(
        text
    ):
        return None
    for label, pattern in PROMPTS.items():
        if re.search(pattern, text) and (
            label != "brief" or review or not re.fullmatch("现在呢[？?。]?", text)
        ):
            return label
    if review and re.search("有(什么|哪些)反正|拿什么反正", text):
        return "challenge"
    if review and not re.search(
        "近.?.?[天周月日]|五日|多日|大盘|指数|历史|退出|取消|提醒|查价", text
    ):
        for task, pattern in [
            ("flow", "量能|量价|成交量|放量|缩量|交易量|成交配合"),
            ("relative", "对照|相对强弱|跟谁比|比谁|和谁比"),
            ("events", "报道|新闻|消息|什么原因|为什么|归因"),
            ("finance", "财务背景|财报佐证"),
            ("brief", "依据|证据|那.+呢|再讲|换成"),
        ]:
            if re.search(pattern, text):
                return task


def screen(r, invert=False):
    x = r["subject"]
    c = x["code"]
    sc = Scene("LAB", invert)
    if r["refused"]:
        return sc.empty(
            x["name"] + " · " + x["status"], "暂不判断，请检查来源", x["provider"]
        )
    s = r["series"]
    d = x["change"]
    sc.text(5, 37, harness.pct(d), 21, sc.hue(d))
    pulse = s["pulse"]
    sc.text(
        235,
        37,
        "末5分 " + (harness.pct(pulse) if pulse is not None else "不足"),
        12,
        L if pulse is None else sc.hue(pulse),
        True,
    )
    window = s["path"][-55:]
    peak = max([abs(a[1]) for a in window if a[1] is not None] + [0.01])
    sc.line(6, 65, 234, 65, G)
    if pulse is None and not any(row[1] is not None for row in window):
        sc.text(54, 65, "连续分钟不足", 12, A)
    else:
        # Short bars never bridge lunch, gaps or an invalid window.
        for i, (_, v, _, _) in enumerate(window):
            if v is None:
                continue
            h = v * 13 / peak
            sc.rect(
                230 - (len(window) - 1 - i) * 4,
                min(65, 65 - h),
                3,
                max(1, abs(h)),
                sc.hue(v),
            )
    ratio = s["ratio"]
    rel = r["comparison"]
    sc.text(5, 90, "均量比 " + (f"{ratio:.2f}x" if ratio is not None else "—"), 11, A)
    sc.text(
        235,
        90,
        f"比{rel['short']} {rel['excess']:+.2f}pp" if rel else "缺同期对照",
        11,
        L if not rel else sc.hue(rel["excess"]),
        True,
    )
    task = r["task"]
    tip = {
        "verify": r["next"],
        "events": "仅标题，不确认涨跌因果",
        "finance": "财务详情见桌面依据",
        "relative": "对照 " + rel["label"] if rel else "缺同期对照",
        "flow": "5 分钟均量 ÷ 前 20 分钟均量",
    }.get(task)
    if not tip:
        tip = (
            "日内与短线反向"
            if pulse is not None and d * pulse < 0
            else "量能低于此前均值"
            if ratio is not None and ratio < 1
            else "关注下一个连续 5 分钟"
        )
    sc.text(5, 105, short(tip, 20), 10, A)
    footer = (
        {"富途 OpenD": "OpenD", "腾讯财经": "腾讯", "演示回放": "演示"}[x["provider"]]
        + " "
        + ledger.stamp(c, x["at"])
        + " "
        + (x["status"] if x["state"] != "demo" else "")
    )
    return sc.finish(
        short(x["name"], 7) + " · " + harness.TASKS[task], c[2:], footer, r["answer"]
    )


class ReviewSession(Session):
    """Pi can request one read-only lens and a verification pass, never arbitrary text."""

    registry = {
        **{k: (v, "核对" + v) for k, v in harness.TASKS.items()},
        "delegate": ("转交", "回到原有问答"),
        "audit": ("核对证据", "复算整份结果"),
    }

    def __init__(self, rt, model, question, epoch, packet, code, task):
        super().__init__(rt, model, question, epoch)
        self.packet, self.code, self.task = packet, code, task

    def choose(self, observations):
        check([k for k, _ in observations] == self.trace, "研究步骤不一致")
        if self.trace:
            return "audit"
        # Short, disjoint grammar tokens prevent bias from shared Chinese
        # prefixes. The model can only dispatch; titles and prices stay out.
        descriptions = {
            "brief": "整体情况、今日变化和总结",
            "challenge": "不利信号、反例、质疑结论和可信度",
            "verify": "下一步要观察的指标或验证信号",
            "flow": "成交量是否增加、交易活跃程度和量价关系",
            "relative": "谁强谁弱、同期相对收益、比其他股票或基准",
            "events": "消息、报道与价格的先后顺序、新闻原因",
            "finance": "公司经营指标、财报、收入与盈利",
            "delegate": "不在以上范围",
        }
        labels = dict(zip("ABCDEFGH", descriptions))
        instruction = (
            "做意图分类。选最符合用户问题的一个类别。只输出分类标签。\n"
            + "\n".join(f"{k} : {descriptions[v]}" for k, v in labels.items())
        )
        name = self.model.choose(instruction, {"问题": self.question[:200]}, labels)
        self.proposed = labels[name]
        # A specific, explicit lens cannot be overridden by model output.
        return self.task or self.proposed

    def execute(self, name):
        self.validate()
        if name == "delegate":
            return {}, True
        if name == "audit":
            harness.verify(self.packet, self.result)
            return {"verified": True}, True
        check(name in harness.TASKS and not self.trace)
        self.result = harness.run(self.packet, self.code, name)
        return {"facts": [r["key"] for r in self.result["claims"]]}, False

    def present(self):
        self.validate()
        if self.trace == ["delegate"]:
            return None
        check(self.trace[-1] == "audit")
        return self.result


class Journal:
    """Short-lived local snapshots. No transcript or notification settings are exported."""

    def __init__(self, rt):
        self.rt = rt
        self.packets = OrderedDict()
        self.latest = None

    def clear(self):
        self.latest = None
        self.packets.clear()

    def capture(self, state=None):
        # Caller holds Runtime.lock. Snapshot copy is the only live-data capability.
        t = self.rt.terminal
        s = state or t.chart_view(with_volume=True)
        proxies = []
        if s["source"] in ("opend", "mixed"):
            for c, q in t.proxies.items():
                if (
                    c not in s.get("watch", [])
                    or market.provider(s["source"], c) != "opend"
                ):
                    continue
                ref = dict(q, state=market.status(q, s["now"]))
                kind, values = t.intraday.get(("opend", ref["code"]), ("快照", []))
                intraday.enrich(ref, values, kind)
                proxies.append(ref)
        return ledger.collect(
            s, news=t.headlines, financials=t.fin, received=t.receipts, proxies=proxies
        )

    def keep(self, packet):
        key = ledger.digest(packet)
        self.packets[key] = packet
        while len(self.packets) > 64:
            self.packets.popitem(last=False)
        return key

    def resolve(self, key=None):
        with self.rt.lock:
            now = time.time()
            if key:
                p = self.packets.get(key)
                check(
                    p
                    and p["source"] == self.rt.e.cfg["source"]
                    and 0 <= now - p["captured_at"] < 600,
                    "证据快照已失效，请刷新研究",
                )
                return p
            previous = self.packets.get(self.latest)
            if previous and 0 <= now - previous["captured_at"] < 10:
                return previous
            p = self.capture()
            self.latest = self.keep(p)
            return p

    def report(self, data):
        code = data.get("code") or None
        check(isinstance(data.get("task", "brief"), str))
        if data.get("refresh") is True:
            with self.rt.lock:
                self.latest = None
        p = self.resolve(data.get("id"))
        if "text" in data:
            text = subjects.clean(str(data["text"]))
            check(code in self.rt.e.cfg["watch"] and 0 < len(text) <= 500)
            bot = self.rt.voice.ai if data.get("model") else None
            result = self.ask(
                text, getattr(bot, "model", None), bound=(ledger.digest(p), code)
            )
            if result:
                v = result.get("visual")
                return dict(
                    answer=result["answer"],
                    refs=result["refs"],
                    review=v.get("review") if v else None,
                    lens=v.get("lens") if v else None,
                    code=result.get("code"),
                    steps=v.get("pi", []) if v else [],
                )
            with self.rt.lock:
                return dict(
                    delegate=text
                    if subjects.named(self.rt, text)
                    else code[2:] + " " + text
                )
        r = harness.run(p, code, data.get("task", "brief"))
        if data.get("display") is True:
            with self.rt.lock:
                check(
                    self.rt.voice.stage in ("idle", "off", "quiet", "error")
                    and not self.rt.e.active(time.time()),
                    "请等掌机空闲",
                )
                self.publish(r, harness.TASKS[r["task"]])
        return r

    def publish(self, r, text, steps=None):
        self.resolve(r["id"])
        x = r["subject"]
        self.rt.radar.last_touch = time.time()
        return self.rt.desk.present(
            screen(r, self.rt.e.cfg["invert"]),
            "LAB",
            x["code"],
            harness.TASKS[r["task"]],
            r["answer"],
            r["spoken"],
            r.get("origin", x["provider"]),
            x["news"],
            {},
            text,
            review=r["id"],
            lens=r["task"],
            pi=steps or [],
            pi_steps=[ReviewSession.registry[k][0] for k in steps or []],
            next=[
                FOLLOW[k]
                for k in ("challenge", "flow", "verify", "events")
                if k != r["task"]
            ][:3],
        )

    def ask(self, text, model=None, epoch=None, bound=None):
        rt = self.rt
        with rt.lock:
            ctx = rt.desk.context or {}
            if time.time() - ctx.get("ts", 0) >= 600:
                ctx = {}
            if bound:
                ctx = {"review": bound[0], "code": bound[1]}
            old = ctx.get("review")
            lens = intent(text, bool(old))
            auto = (
                not lens
                and old
                and model
                and not re.search(
                    "笑话|天气|算术|政治|隐私|账户|密钥|口令|播放|朗读|设置|开灯|讲故事|配网",
                    text,
                )
                and not re.search(
                    "回撤|股价|多少钱|走势|回到|返回|切换|新闻|上周|近.{0,3}[周天日]|大盘|估值|财报|日程|清空|取消|提醒|对比|比较|成交量|收益率|盘口|价格|三[个只]?Q|QQQ",
                    text,
                    re.I,
                )
                and not (re.search(BLOCK + "|交易|提醒", text) or BAD.search(text))
            )
            if (
                not lens
                and old
                and re.search("站得住|靠谱吗|凭什么|能持续|延续吗|能信|证伪", text)
                and not (re.search(BLOCK + "|交易|提醒", text) or BAD.search(text))
            ):
                lens = "challenge"
            if not lens and not auto:
                return None
            ids = subjects.named(rt, text)
            if len(ids) > 1 or (
                ctx.get("pair") and not ids and not re.search("今日研究|研究重点", text)
            ):
                return rt.desk.plain("请指定一只自选再做研究，避免混淆比较对象。")
            if ids and ids[0] not in rt.e.cfg["watch"]:
                return None
            fresh = bool(re.search("今日研究|现在呢|更新|今天.*关注|研究重点", text))
            key = old if old and not fresh else None
            code = (
                ids[0]
                if ids
                else None
                if fresh and "现在呢" not in text
                else ctx.get("code") or rt.e.cfg["selected"]
            )
            if code and code not in rt.e.cfg["watch"]:
                return None
            if key and (
                key not in self.packets
                or time.time() - self.packets[key]["captured_at"] >= 600
            ):
                return rt.desk.plain("原始研究证据已过期，请说更新研究。")
            if fresh:
                self.latest = None
            p = self.resolve(key)
            gen = rt.desk.generation
            context = rt.desk.context
        steps = []
        r = None
        if getattr(type(model), "choose", None):
            try:
                session = ReviewSession(rt, model, text, epoch, p, code, lens)
                r = session.run()
                if r is None:
                    return None
                steps = session.trace
            except (ValueError, RuntimeError, OSError, TypeError, KeyError):
                if not lens:
                    return rt.desk.plain(
                        "无法确认研究角度，请指定反证、量价或后续验证。"
                    )
        if r is None:
            r = harness.run(p, code, lens)
        with rt.lock:
            check(
                rt.desk.generation == gen
                and rt.desk.context is context
                and (
                    epoch is not None
                    or rt.voice.stage in ("idle", "quiet", "off", "error")
                )
                and (epoch is None or epoch == rt.voice.epoch),
                "已切换话题或取消",
            )
            if re.search(SILENT, text):
                return dict(
                    rt.desk.plain(r["answer"]),
                    spoken=r["spoken"],
                    refs=r["subject"]["news"],
                    code=r["code"],
                )
            return self.publish(r, text, steps)
