"""Cardputer research loop. The board chooses policy; the host runs read-only tools."""

import queue
import re
import threading
import time
import zlib

from . import market, opend
from .engine import check
from .lookup import QQQ
from .terminal import Scene, A, B, L, G, pct, short

FUND = "usQQQ"
BASE = "usSPY"
PEERS = ("usNVDA", "usAAPL", "usMSFT")
PLANS = {"REVIEW": "休市复盘", "COMPARE": "盘中对照", "INVESTIGATE": "异动核查"}


# Match complete questions so that a named company or an unrelated request
# cannot silently inherit the QQQ context.
NEWS_QUESTION = re.compile(
    r"(?:请问|请|帮我|给我|我想|想|再|那|说说|讲讲|看|查|找找|搜|一下|"
    r"关于|跟|和|有关|相关|最近|近期|今天|刚才|最新|新的|的|它|这只基金|"
    r"有没有|还有|有|什么|哪些|啥|一些|值得关注|重要|(?:US\.)?QQQ)*"
    r"(?:新闻|消息|资讯|报道|动态)(?:有哪些|有什么|呢|吗|嘛|啊|呀|吧|没有|怎么样|了)*",
    re.I,
)


def aligned(q, r, now):
    if not r or market.status(q, now) != market.status(r, now):
        return False
    return (
        market.local(FUND, q["ts"]).date() == market.local(BASE, r["ts"]).date()
        and abs(q["ts"] - r["ts"]) <= 120
    )


def timestamp(q):
    return market.local(FUND, q["ts"]).strftime("%m/%d %H:%M:%S")


def bp(q):
    return round(q["change"] * 100)


def comparison(gap):
    if gap is None:
        return "SPY 缺少同期快照"
    if gap == 0:
        return "与 SPY 持平"
    return f"{'落后' if gap < 0 else '领先'} SPY {abs(gap) / 100:.2f} 个百分点"


def chart(facts, kind, reverse):
    q = facts["quote"]
    sc = Scene("EDGE", reverse)
    rows = facts["rows"]
    gap = facts["gap"]
    if gap is None and kind == "summary":
        rows = rows[:1]
    title = "QQQ · " + facts.get("caption", PLANS[facts["plan"]])
    if kind == "news":
        title = "QQQ · 相关标题"
        if facts["refs"]:
            x = facts["refs"][0]
            for i in range(4):
                sc.text(5, 33 + i * 21, short(x["title"], 72)[18 * i : 18 * i + 18], 12)
            return sc.finish(
                title,
                market.local(FUND, x["ts"]).strftime("%m/%d %H:%M"),
                short(x["site"], 9) + " · 时间为美东",
                "",
            )
        status = "近 24 小时未匹配到标题" if facts["ok"] else "新闻源暂不可用"
        sc.text(6, 48, status, 14, A)
        sc.text(6, 81, "缺少证据，暂不推断涨跌原因", 11, L)
        return sc.finish(title, "B 刷新", facts["sourceShort"], status)
    if kind == "peers":
        title = "QQQ · 同期对照"
        scale = max(0.01, max(abs(x["change"]) for x in rows))
        for i, x in enumerate(rows):
            y = 30 + i * 18
            move = x["change"]
            sc.text(6, y, x["code"][2:], 11, A if i == 0 else L)
            sc.line(110, y - 7, 110, y + 7, G)
            width = round(53 * move / scale)
            if width:
                sc.rect(110 + min(0, width), y - 3, abs(width), 6, sc.hue(move))
            sc.text(234, y, pct(move), 12, sc.hue(move), True)
    else:
        sc.text(5, 36, f"{q['last']:.2f}", 21)
        sc.text(235, 36, pct(q["change"]), 17, sc.hue(q["change"]), True)
        scale = max(0.01, max(abs(x["change"]) for x in rows[:2]))
        for i, x in enumerate(rows[:2]):
            y = 60 + i * 17
            sc.text(5, y, x["code"][2:], 10, A if i == 0 else B)
            sc.line(105, y - 7, 105, y + 7, L)
            w = round(x["change"] / scale * 65)
            if w:
                sc.rect(105 + min(0, w), y - 3, abs(w), 7, A if i == 0 else B)
            sc.text(234, y, pct(x["change"]), 11, right=True)
        sc.text(5, 100, comparison(gap), 12)
    sc.finish(
        title,
        "N 对照   M 新闻" if kind == "summary" else "M 新闻   V 朗读",
        facts["sourceShort"],
        "",
    )
    sc.text(234, 124, "V 朗读" if kind == "summary" else "B 刷新", 10, A, True)
    return sc


class Edge:
    def __init__(self, rt):
        self.rt = rt
        self.pending = queue.Queue(maxsize=6)
        self.busy = threading.Lock()
        self.stage = "待命"
        self.last = None
        self.gated = None
        self.next = 0
        self.steps = []
        self.error = ""

    def view(self):
        d = self.rt.e.device
        return dict(
            ready=bool(d.get("connected") and d.get("edge") == 1),
            stage=self.stage,
            error=self.error,
            steps=list(self.steps),
            gate=self.gated,
            **{
                k: d.get(k)
                for k in ("decisions", "job", "recalls", "recalling", "plan")
            },
        )

    def command(self, line):
        done = threading.Event()
        result = []
        try:
            self.pending.put_nowait((time.monotonic() + 3, line, result, done))
        except queue.Full:
            raise ValueError("掌机请求过多") from None
        check(done.wait(4.8) and result, "掌机未响应，请检查连接")
        return result

    def pump(self, board):
        # The sole transport owner executes short commands, never SDK or LLM calls.
        try:
            until, line, result, done = self.pending.get_nowait()
        except queue.Empty:
            return
        try:
            if time.monotonic() <= until and board.info.get("edge") == 1:
                result.extend(board.request("TL2 A " + line, ["TL2", "DEC"]))
        finally:
            done.set()

    def gate(self, r):
        def worker():
            try:
                key = zlib.crc32(r["id"].encode()) or 1
                age = max(0, int(time.time() - r["quote"]))
                if r["kind"] == "收盘复盘":
                    age = int(time.time() - r["ts"])
                reply = self.command(f"GATE {key} {age} 90 1")
                with self.rt.lock:
                    self.gated = reply[0]
                    rt = self.rt
                    now = time.time()
                    if (
                        reply != ["PREVIEW", str(key)]
                        or rt.e.cfg["quiet"]
                        or not rt.radar.auto
                        or rt.e.active(now)
                        or rt.desk.live()
                        or rt.voice.stage not in ("idle", "off")
                        or now - rt.radar.last_touch < 45
                    ):
                        return
                    if r not in rt.radar.available(now):
                        return
                    if (
                        r["kind"] != "收盘复盘"
                        and rt.e.state(r["code"], now) != "fresh"
                    ):
                        return
                    rt.radar.show(r, auto=True)
                    rt.radar.last_push = now
                    rt.radar.save()
            except (ValueError, OSError):
                self.gated = "OFFLINE"

        threading.Thread(target=worker, daemon=True).start()

    def follow(self, action, *, boost=False):
        rt = self.rt
        check(
            self.last and time.time() - self.last["ts"] < 600, "请先按 B 获取 QQQ 简报"
        )
        check(rt.e.cfg["source"] in ("mixed", "opend"), "请启用 OpenD")
        if action == "READ":
            check(not rt.e.cfg["quiet"], "免打扰已开启")
            current = rt.desk.live() or {}
            kind = (
                current.get("edge_page", "summary")
                if current.get("edge_id") == self.last["job"]
                else "summary"
            )
            if current.get("pi") and current.get("edge_id") == self.last["job"]:
                result = dict(
                    self.rt.desk.plain(current["answer"]),
                    visual=current,
                    spoken=current["spoken"],
                    code=FUND,
                    refs=current["refs"],
                )
            else:
                result = self.show(self.last, kind)
            rt.voice.announce(None, result["spoken"], boost=boost, prepared=result)
        else:
            self.show(self.last, "news" if action == "NEWS" else "peers")

    def on_button(self, job):
        def worker():
            try:
                ai = self.rt.voice.ai
                if ai and getattr(type(ai.model), "choose", None):
                    from .pi_agent import Session

                    with ai.lock:
                        Session(self.rt, ai.model, "QQQ 研究简报", None, job=job).run()
                else:
                    self.run(job=job)
            except (OSError, ValueError, RuntimeError):
                self.error = self.error or "研究未完成，请重试"
                try:
                    self.command(f"FAIL {job}")
                except ValueError:
                    pass

        threading.Thread(target=worker, daemon=True).start()

    def ask(self, text, epoch=None):
        text = re.sub(
            r"(研究|分析)以下(?=\s*(?:三个\s*Q|Q))", r"\1一下", text, flags=re.I
        )
        ctx = self.rt.desk.context or {}
        if (
            ctx.get("edge_id")
            and time.time() - ctx["ts"] < 600
            and self.last
            and ctx["edge_id"] == self.last["job"]
        ):
            topic = re.sub(r"[\s。，,！？?!]", "", QQQ.sub("QQQ", text))
            if len(topic) <= 72 and NEWS_QUESTION.fullmatch(topic):
                # Let slow feeds finish after the original briefing. The news
                # client reuses pending requests and limits source refreshes.
                last = self.last
                refs, ok = self.rt.terminal.news.lookup(
                    FUND, market.CATALOG[FUND][0], budget=3, limit=3
                )
                with self.rt.lock:
                    if (
                        self.last is not last
                        or self.rt.desk.context is not ctx
                        or (epoch is not None and self.rt.voice.epoch != epoch)
                    ):
                        return self.rt.desk.plain("话题已切换，已取消本次查询。")
                    if refs or not last["refs"]:
                        last.update(refs=refs, ok=ok)
                        self.steps = [
                            "匹配标题 " + str(len(refs))
                            if s.startswith("匹配标题 ")
                            else s
                            for s in self.steps
                        ]
                    return self.show(last, "news")
            for kind, pat in [
                (
                    "peers",
                    "同[期场]对照|看对照|跟大盘比|和大盘比|科技股|对比一下|谁领涨|跟标普比|和标普比",
                ),
                (
                    "news",
                    "为什么[涨跌]|什么原因",
                ),
                ("summary", "回到简报|刚才的简报|总结一下|相对强弱"),
            ]:
                if re.fullmatch(
                    r"(?:再|那|我想|给我|看|它|的|请|一下)*("
                    + pat
                    + r")(?:呢|怎么样|一下|吧|[。！？?!])*",
                    text,
                ):
                    with self.rt.lock:
                        return self.show(self.last, kind)
        if not re.fullmatch(
            r"(?:帮我|请|给我|生成|研究|查一下|看|分析|来一份|一份|一下|做个|打开|今天的|美股|\s)*(?:US\.)?QQQ(?:的|研究|分析|简报|复盘|报告|对照|怎么样|和标普比|比大盘|跟大盘比|呢|如何|[。！？?! ]|一下)*",
            QQQ.sub("QQQ", text),
            re.I,
        ):
            return
        if not re.search("研究|分析|简报|复盘|报告|对照|大盘|标普", text):
            return
        try:
            return self.run(epoch=epoch)
        except ValueError as exc:
            return self.rt.desk.plain(str(exc))

    def run(self, job=0, epoch=None, *, for_pi=False):
        rt = self.rt
        check(self.busy.acquire(False), "掌机已经在研究 QQQ")
        ticket = job
        try:
            with rt.lock:
                check(self.view()["ready"], "请先连接新版掌机")
                mode = rt.e.cfg["source"]
                check(mode in ("opend", "mixed"), "QQQ 研究需要选择 OpenD 或组合行情")
                check(epoch is None or epoch == rt.voice.epoch, "对话已取消")
                check(time.monotonic() >= self.next, "研究请求较频繁，请稍后再试")
                self.next = time.monotonic() + 12
                self.error = ""
                self.steps = []
                gen = rt.desk.generation
                rt.radar.last_touch = time.time()
            self.stage = "请求掌机"
            if not ticket:
                reply = self.command("RUN")
                check(
                    len(reply) == 2
                    and reply[0] == "QUOTE"
                    and reply[1].isdigit()
                    and int(reply[1]),
                    "掌机当前正忙",
                )
                ticket = int(reply[1])
            self.steps.append("掌机请求行情")
            self.stage = "OpenD 对照取数"
            # Start the cached public feeds while OpenD fetches the batch.
            # Only the fixed ticker is queried, never user speech or account data.
            if not for_pi:
                rt.terminal.news.lookup(
                    FUND, market.CATALOG[FUND][0], budget=0, limit=5
                )
            batch, errors = opend.read(
                [FUND, BASE, *PEERS], rt.opend_python, timeout=13
            )
            if errors.get(FUND) == opend.TIMEOUT:
                batch, errors = opend.read(
                    [FUND, BASE, *PEERS], rt.opend_python, timeout=9
                )
            q = batch.get(FUND)
            check(q, errors.get(FUND, "没有 QQQ 快照"))
            now = time.time()
            status = market.status(q, now)
            age = int(now - q["ts"])
            state = {"fresh": 1, "closed": 2}.get(status, 0) if age >= -15 else 0
            spy = batch.get(BASE)
            valid = aligned(q, spy, now)
            dt = market.local(FUND, q["ts"])
            self.steps.append("OpenD 只读快照")
            self.stage = "掌机比较基准"
            reply = self.command(
                f"OBS {ticket} {state} {max(0, age)} {round(q['last'] * 100)} {bp(q)} {int(valid)} {bp(spy) if valid else 0} {dt.strftime('%m/%d-%H:%M')} OpenD"
            )
            check(
                len(reply) == 3 and reply[1] == str(ticket) and reply[0] in PLANS,
                "掌机拒绝过期、状态不明或已取消的快照",
            )
            plan = reply[0]
            gap = int(reply[2]) if valid else None
            check(not valid or gap == bp(q) - bp(spy), "掌机对照结果校验失败")
            self.steps.append("掌机 · " + PLANS[plan])
            rows = [q] + ([spy] if valid else [])
            peers = [batch[c] for c in PEERS if aligned(q, batch.get(c), now)]
            rows += peers
            if for_pi:
                refs, ok, focus, guided = [], False, "基准", False
            else:
                self.stage = "核查公开新闻"
                refs, ok = rt.terminal.news.lookup(
                    FUND, market.CATALOG[FUND][0], budget=5, limit=5
                )
                if plan == "INVESTIGATE" and peers:
                    mover = max(peers, key=lambda x: abs(x["change"]))
                    more, _ = rt.terminal.news.lookup(
                        mover["code"], mover["name"], budget=2
                    )
                    if more:
                        refs.extend(more[:1])
                self.steps.append("匹配标题 " + str(len(refs)))
                focus = "基准" if valid else "快照"
                guided = False
                if rt.voice.ai:
                    self.stage = "本地 Qwen 选择重点"
                    choices = (
                        ["基准", "样本", "新闻"] if valid else ["快照", "样本", "新闻"]
                    )
                    if not refs:
                        choices.remove("新闻")
                    if not peers:
                        choices.remove("样本")
                    try:
                        pick = rt.voice.ai.model.generate(
                            "只从候选中选择一个值得先展示的角度，只输出候选中文词语。差距明显优先基准，分化明显优先样本。",
                            dict(
                                候选=choices,
                                相对基点=gap,
                                状态=PLANS[plan],
                                样本涨跌=[bp(x) for x in rows],
                                标题数量=len(refs),
                            ),
                            limit=8,
                        ).strip('。 \n"')
                        if pick in choices:
                            focus = pick
                            guided = True
                    except Exception:
                        pass
                self.steps.append(
                    ("本地 Qwen 选题" if guided else "规则选题") + " · " + focus
                )
            with rt.lock:
                check(
                    gen == rt.desk.generation
                    and mode == rt.e.cfg["source"]
                    and (epoch is None or epoch == rt.voice.epoch),
                    "研究已取消",
                )
                check(
                    epoch is not None or rt.voice.stage in ("idle", "off", "error"),
                    "用户正在对话，已停止切屏",
                )
                check(
                    market.status(q, time.time()) == status,
                    "行情状态已变化，请重新研究",
                )
                self.last = dict(
                    job=ticket,
                    quote=q,
                    plan=plan,
                    rows=rows,
                    refs=refs[:3],
                    ok=ok,
                    gap=gap,
                    focus=focus,
                    guided=guided,
                    ts=time.time(),
                    sourceShort="OpenD " + dt.strftime("%m/%d %H:%M ET"),
                )
                if for_pi:
                    return self.last
                return self.show(self.last, "summary")
        except Exception as exc:
            if ticket:
                try:
                    self.command(f"FAIL {ticket}")
                except ValueError:
                    pass
            self.error = (
                str(exc)
                if isinstance(exc, ValueError) and not str(exc).isascii()
                else "研究暂时不可用，请稍后重试"
            )
            raise ValueError(self.error) from None
        finally:
            self.stage = "待命"
            self.busy.release()

    def show(self, f, kind):
        q = f["quote"]
        delta = comparison(f["gap"])
        refs = f["refs"]
        title = PLANS[f["plan"]]
        if (
            market.status(q, time.time())
            != ("closed" if f["plan"] == "REVIEW" else "fresh")
            or time.time() - q["ts"] > 120
            and f["plan"] != "REVIEW"
        ):
            title = "历史快照"
            f = dict(f, caption=title)
        source = f"富途 OpenD · {timestamp(q)} 美东 · {title}"
        sections = [f"QQQ {q['last']:.2f} 美元，较昨收 {pct(q['change'])}，{delta}。"]
        if f["gap"] is not None:
            spy = f["rows"][1]
            sections.append(f"SPY {pct(spy['change'])}。差距按各自相对昨收涨跌计算。")
        peers = f["rows"][2 if f["gap"] is not None else 1 :]
        if peers:
            winner = max(peers, key=lambda x: x["change"])
            label = "参考股中" if len(peers) > 1 else "只取到参考股"
            rank = " 最强" if len(peers) > 1 else ""
            line = f"{label} {winner['code'][2:]}{rank}，{pct(winner['change'])}。不代表指数贡献。"
            sections.insert(
                0 if f["focus"] == "样本" and kind == "summary" else len(sections), line
            )
        if kind == "peers":
            sections.insert(
                0,
                "各自快照（美东）\n"
                + "\n".join(
                    f"{x['code'][2:]}　{timestamp(x)}　{pct(x['change'])}"
                    for x in f["rows"]
                ),
            )
        news = (
            "QQQ 暂无近期匹配标题。已查询的来源中，过去 24 小时没有找到直接相关的报道。"
            if f["ok"]
            else "QQQ 新闻源暂不可用，暂时无法确认有没有新报道。"
        )
        if refs:
            x = refs[0]
            news = (
                f"{market.local(FUND, x['ts']).strftime('%m/%d %H:%M')} 美东 · {x['site']}《{x['title']}》。"
                + ("晚于报价。" if x["ts"] > q["ts"] else "")
                + "标题不能证明因果。"
            )
        sections.insert(
            0
            if kind == "news" or (kind == "summary" and f["focus"] == "新闻")
            else len(sections),
            news,
        )
        if kind == "summary":
            sections.append(
                ("本地 Qwen" if f["guided"] else "本机规则")
                + "选题 · "
                + f["focus"]
                + "　/　数值由快照计算"
            )
        answer = "\n".join(sections) + "\n" + source
        spoken = (
            f"三个Q，{title}。快照价{q['last']:.2f}美元，较昨收{pct(q['change'])}。"
            + delta.replace("SPY", "标普五百基金")
            + "。"
        )
        if kind == "summary" and f["focus"] == "样本" and peers:
            spoken += line
        if kind == "peers" and peers:
            spoken += line
        spoken = (
            spoken.replace("MSFT", "微软")
            .replace("AAPL", "苹果")
            .replace("NVDA", "英伟达")
        )
        if kind == "news":
            spoken = (
                "三个 Q 的相关报道。"
                + market.local(FUND, x["ts"]).strftime("美东%m月%d日%H点%M分，")
                + short(x["site"], 12)
                + "报道，"
                + short(x["title"], 31)
                + "。仅凭标题不能解释涨跌。"
                if refs
                else news.replace("QQQ", "三个 Q")
            )
        nexts = [
            x
            for x in ["同期对照", "相关新闻", "回到简报"]
            if x
            != {"summary": "回到简报", "peers": "同期对照", "news": "相关新闻"}[kind]
        ]
        sc = chart(f, kind, self.rt.e.cfg["invert"])
        return self.rt.desk.present(
            sc,
            "EDGE",
            FUND,
            title,
            answer,
            spoken,
            source,
            refs,
            {},
            "QQQ · "
            + {"summary": "研究简报", "peers": "同期对照", "news": "相关新闻"}[kind],
            edge_id=f["job"],
            edge_page=kind,
            next=nexts,
        )
