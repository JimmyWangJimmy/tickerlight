"""A small, fixed navigation layer. Caller holds Runtime.lock for transitions."""

import re
import threading
import time
from . import history, market, subjects
from .briefing import BAD, BLOCK, plain
from .engine import check, rule_name, stamp, validate_rule, LABEL
from .lookup import code_for
from .terminal import A, B, G, L, W, Scene, short, clock, pct, unit, image_frame, paint

PAGES = ("行情", "全球", "新闻", "对话", "提醒", "情绪")
PERIOD = ("分时", "日K", "周K")


def textblock(sc, text):
    text = " ".join(text.split())
    for i in range(4):
        sc.text(6, 34 + i * 21, short(text, 72)[i * 18 : i * 18 + 18], 12)


def candles(sc, rows):
    lo = min(x[4] for x in rows)
    high = max(x[3] for x in rows)

    def y(v):
        return 106 - 48 * (v - lo) / (high - lo or 1)

    for i, (_, o, c, h, l, _) in enumerate(rows):
        x = 230 - (len(rows) - 1 - i) * 8
        hue = sc.hue(c - o)
        sc.line(x, y(h), x, y(l), hue)
        sc.rect(x - 2.5, min(y(c), y(o)), 5, max(1, abs(y(o) - y(c))), hue)


def breadth(rows):
    valid = [
        r
        for r in rows
        if r["state"] in ("fresh", "demo") and "change" in r and not r.get("error")
    ]
    return (
        len(valid),
        sum(r["change"] > 0 for r in valid),
        sum(r["change"] < 0 for r in valid),
    )


class Handheld:
    def __init__(self, rt):
        self.rt = rt
        self.page = 1
        self.period = 0
        self.index = self.level = 0
        self.enabled = True
        self.edit = None
        self.draft = self.frame = self.ops = self.png = self.last = None
        self.overlay = False
        self.note = ""
        self.tip = ""
        self.until = 0
        self.target = None
        self.charts = history.Charts()

    def reset(self):
        self.index = self.level = 0
        self.edit = self.draft = self.target = None
        self.tip = ""
        self.rt.desk.dismiss()

    def hint(self, msg):
        self.tip = msg
        self.until = time.time() + 3
        self.rt.terminal.changed()

    def offer(self, text):
        cfg = self.rt.e.cfg
        if re.search(BLOCK.replace("设置提醒|创建提醒|", ""), text) or BAD.search(text):
            return
        spec = subjects.proposed(text)
        if spec is None:
            return
        named = subjects.named(self.rt, text)
        ctx = self.rt.desk.context or {}
        if not spec or len(named) > 1 or (not named and ctx.get("pair")):
            return plain(
                "请说清一个代码、方向和阈值，例如「QQQ 跌破 600 美元提醒我」。尚未创建。"
            )
        c = (
            named[0]
            if named
            else ctx.get("code")
            if time.time() - ctx.get("ts", 0) < 600
            else cfg["selected"]
        )
        if not c:
            return plain("请指定提醒标的。")
        try:
            return self.propose(dict(spec, code=c), text)
        except ValueError as err:
            return plain(str(err))

    def propose(self, spec, text):
        cfg = self.rt.e.cfg
        c = spec["code"]
        extra = c not in cfg["watch"]
        check(
            not extra or (len(cfg["watch"]) < 16 and cfg["source"] != "demo"),
            "请先在控制台加入自选。",
        )
        rule = validate_rule(spec, [*cfg["watch"], c], time.time())
        rule.pop("id")
        if spec.get("id"):
            rule["id"] = spec["id"]
        title = rule_name(rule) + (unit(c) if rule["field"] == "last" else "")
        body = c.upper() + " · " + title
        line = self.rt.e.source(c)
        action = "加入自选并创建" if extra else "创建提醒"
        if rule.get("id"):
            action = "保存修改"
        note = body + "。" + line + "。按回车" + action + "，X 取消。两分钟内有效。"
        sc = Scene("MON")
        sc.text(6, 39, c.upper(), 16)
        sc.text(6, 67, title, 15, A)
        sc.text(6, 96, "回车 " + action, 12)
        sc.finish("提醒预览", line, "X 取消  ·  120 秒内确认", note)
        result = self.rt.desk.present(
            sc,
            "MON",
            c,
            "提醒预览",
            note,
            note,
            line,
            [],
            {},
            text,
            draft=action,
            next=[],
        )
        self.draft = (result["visual"]["id"], cfg["source"], rule, extra)
        self.edit = None
        self.tip = ""
        return result

    def confirm(self, token):
        v = self.rt.desk.live()
        e = self.rt.e
        check(
            v
            and self.draft
            and token == v["id"] == self.draft[0]
            and self.draft[1] == e.cfg["source"],
            "草案已失效，请重新提问",
        )
        _, _, spec, extra = self.draft
        check(extra == (spec["code"] not in e.cfg["watch"]), "自选已变化，请重新预览")
        if spec.get("id"):
            e.find(spec["id"])
        check(spec.get("id") or len(e.cfg["rules"]) < 32, "最多 32 条提醒")
        fields = ("code", "side", "value", "field", "dwell")
        check(
            not any(
                r["id"] != spec.get("id") and all(r.get(k) == spec[k] for k in fields)
                for r in e.cfg["rules"]
            ),
            "已有相同条件，请在提醒中管理",
        )
        if extra:
            self.rt.action("add", {"code": spec["code"]})
        self.rt.action("rule", spec)
        self.key("5")
        self.hint("已修改 · 基线重置" if spec.get("id") else "已创建 · 等待下一次越线")

    def find(self, token):
        check(
            isinstance(token, str) and re.fullmatch("[A-Za-z0-9.]{1,12}", token),
            "无效代码",
        )
        c = code_for(token)
        check(c, "请检查代码")
        self.key("1")
        if c in self.rt.e.cfg["watch"]:
            self.rt.action("select", dict(code=c))
            return
        self.hint("查询 " + c.upper())
        epoch = self.rt.voice.epoch
        gen = self.rt.desk.generation

        def query():
            try:
                result = self.rt.lookup.request(token, epoch)
            except (ValueError, OSError):
                result = None
            with self.rt.lock:
                if gen == self.rt.desk.generation and (
                    not result or not result.get("visual")
                ):
                    self.hint((result or {}).get("answer", "查询失败，请重试"))

        threading.Thread(target=query, daemon=True).start()

    def key(self, k, *, physical=False, shown=None):
        rt = self.rt
        cfg = rt.e.cfg
        rt.radar.last_touch = time.time()
        rt.terminal.changed()
        v = rt.desk.live()
        a = rt.e.active(time.time())
        if k == "!" and a:
            check(
                self.match(shown, physical) and self.target == a["id"],
                "请等待提醒详情显示",
            )
            rt.action("ack", {"id": a["id"]})
            return
        if k in tuple("123456"):
            self.enabled = True
            if v and k == "4":
                self.page = 4
                return
            self.reset()
            self.page = int(k)
            if k == "1":
                self.period = 0
            return
        if k == "x":
            if v or self.edit is not None:
                self.reset()
            elif self.level:
                self.level -= 1
            else:
                self.reset()
                self.enabled = True
                self.page = 1
            return
        if k in ("a", "d"):
            if not self.enabled and rt.terminal.options()["page"] == "EVT":
                rt.terminal.key("l" if k == "d" else "k")
                return
            self.reset()
            codes = cfg["watch"]
            i = codes.index(cfg["selected"]) + (1 if k == "d" else -1)
            rt.action("select", {"code": codes[i % len(codes)]})
            return
        if k == "!" and v:
            if v.get("draft"):
                check(
                    physical and rt.e.device.get("shown") == v["checksum"],
                    "请核对草案并点击确认",
                )
                self.confirm(v["id"])
            else:
                self.last = v
                rt.desk.active = None
                self.page = 4
                self.enabled = True
                self.level = 1
            return
        if not self.enabled or k not in ("!", "w", "s"):
            rt.terminal.key(k)
            return
        if v:
            rt.desk.active = None
        delta = 1 if k == "s" else -1
        if k != "!":
            if self.page == 1:
                if self.level == 2:
                    self.threshold = max(
                        0.01, round(self.threshold + (-delta) * self.step, 2)
                    )
                else:
                    self.period = (self.period + delta) % 3
                    self.level = 0
            elif self.page == 5 and self.level:
                rule = rt.e.find(self.editing)
                if self.level == 2:
                    self.threshold = round(self.threshold - delta * self.step, 2)
                    if rule["field"] == "last":
                        self.threshold = max(0.01, self.threshold)
                else:
                    self.option = (self.option + delta) % (
                        3 if rule["kind"] == "price" else 2
                    )
            else:
                self.index += delta
            return
        if self.page == 1:
            q = rt.e.quotes.get(cfg["selected"])
            if self.level == 1:
                check(q, "缺少报价，无法预填")
                self.step = max(0.01, round(q["last"] * 0.005, 2))
                self.threshold = round(q["last"] + self.step, 2)
                self.anchor = q["last"]
            if self.level == 2:
                self.propose(
                    dict(
                        code=cfg["selected"],
                        kind="price",
                        field="last",
                        side="up" if self.threshold >= self.anchor else "down",
                        value=self.threshold,
                    ),
                    "掌机设置",
                )
                self.level = 0
            else:
                self.level += 1
        elif self.page == 5 and cfg["rules"]:
            check(self.match(shown, physical) and self.target, "请等待列表更新")
            rule = rt.e.find(self.target)
            if self.level:
                check(self.target == self.editing, "规则已变化")
                if self.level == 2:
                    self.propose(dict(rule, value=self.threshold), "掌机编辑")
                elif self.option == 2:
                    self.level = 2
                    self.threshold = rule["value"]
                    self.step = (
                        max(0.01, round(self.threshold * 0.005, 2))
                        if rule["field"] == "last"
                        else 0.1
                    )
                    return
                elif self.option == 1:
                    self.rt.action("toggle", {"id": rule["id"]})
                self.level = 0
            else:
                self.option = 0
                self.editing = self.target
                self.level = 1
        else:
            self.level = (self.level + 1) % (3 if self.page == 3 else 2)

    def match(self, shown, physical):
        return (
            self.frame
            and (self.rt.e.device.get("shown") if physical else shown) == self.frame[0]
        )

    def build(self, s):
        rt = self.rt
        c = s["selected"]
        q = next(r for r in s["rows"] if r["code"] == c)
        demo = s["source"] == "demo"
        sc = Scene(PAGES[self.page - 1], s["invert"])
        a = s["alert"]
        if a and not s["quiet"]:
            textblock(sc, a["title"] + " · " + a["body"])
            return (
                sc.finish(
                    "提醒 · " + a["code"].upper(),
                    short(a["source"], 8),
                    "回车 已处理  Q 静音",
                    a["body"],
                ),
                a["id"],
                True,
            )
        if self.edit is not None:
            sc.text(7, 55, self.edit + "_", 23, A)
            sc.text(7, 93, "QQQ   00700   600519", 12, L)
            return (
                sc.finish("输入代码", "查价", "回车 查询    / 退出", "输入代码"),
                None,
                True,
            )
        if self.tip and time.time() < self.until and not rt.desk.active:
            return sc.empty(short(self.tip, 16), short(self.tip[16:], 18)), None, True
        if not self.enabled or rt.desk.active:
            # Don't refresh hidden index or history views during a desk chart.
            return sc.empty("研究视图", "按 1 返回行情"), None, False
        if self.page == 1:
            title = "1 " + c[2:] + " " + short(q["name"], 5)
            src = {"opend": "OpenD", "tencent": "腾讯", "demo": "演示"}[
                market.provider(s["source"], c)
            ]
            if self.level == 2:
                sc.text(
                    5, 45, "上穿" if self.threshold >= self.anchor else "下穿", 13, L
                )
                sc.text(5, 81, f"{self.threshold:.2f} " + unit(c), 23, A)
                return (
                    sc.finish(title, "提醒阈值", "W/S 调整   回车 预览", "预览后确认"),
                    None,
                    False,
                )
            if self.period and not self.level:
                pair = None if demo else self.charts.get(c)
                if not pair or not pair[0]:
                    hint = (
                        "演示仅提供分时"
                        if demo
                        else "腾讯日线读取中"
                        if pair is None
                        else "腾讯日线暂不可用"
                    )
                    return sc.empty(hint, "W / S 切换周期"), None, False
                rows = history.weekly(pair[0]) if self.period == 2 else pair[0]
                latest = rows[-1]
                sc.text(5, 39, f"{latest[2]:.2f}", 20)
                sc.text(235, 39, latest[0], 12, L, True)
                candles(sc, rows[-28:])
                caption = "腾讯财经 · " + pair[1] + " · 末根或未收"
                return (
                    sc.finish(
                        title, PERIOD[self.period], caption, caption + " · " + latest[0]
                    ),
                    None,
                    False,
                )
            if "last" not in q:
                return (
                    sc.empty(
                        short(q.get("error") or "等待" + c.upper() + "报价", 16),
                        src + " · 无可用报价",
                        "A/D 切换    / 查代码",
                    ),
                    None,
                    False,
                )
            caption = src + " " + clock(q) + " " + unit(c)
            state = "断联快照" if q.get("error") else LABEL[q["state"]]
            if self.level:
                sc.rows(
                    [
                        ("现价", f"{q['last']:.2f}", W),
                        ("昨收", f"{q['prev']:.2f}", W),
                        ("成交量", f"{q['volume']:,.0f}", L),
                        ("交易地时间", clock(q), B),
                        ("回车设提醒", src, A),
                    ]
                )
                caption = "X 返回   回车 设提醒"
            else:
                hue = sc.hue(q["change"])
                value = f"{q['last']:.2f}"
                sc.text(5, 42, value, min(24, 205 / len(value)), W)
                sc.text(235, 42, pct(q["change"]), 16, hue, True)
                points = q["history"][-390:]
                if len(points) > 1:
                    vs = [p[1] for p in points]
                    hi = max(*vs, q["prev"])
                    lo = min(*vs, q["prev"])
                    y = 105 - 42 * (q["prev"] - lo) / (hi - lo or 1)
                    for x in range(6, 230, 7):
                        sc.line(x, y, x + 3, y, G)
                    sc.plot(
                        vs,
                        7,
                        63,
                        224,
                        42,
                        hue,
                        lo,
                        hi,
                        [int(p[0] / 60) for p in points],
                    )
                else:
                    sc.text(6, 84, "单笔快照 · 暂无分时", 12, L)
            return (
                sc.finish(
                    title,
                    state,
                    caption,
                    caption + " · A/D 换股，W/S 切周期，回车看详情",
                ),
                None,
                False,
            )
        if self.page == 2:
            if demo:
                return (
                    sc.empty("全球指数需真实行情", "演示回放不混入外部报价"),
                    None,
                    False,
                )
            world = self.charts.get("world")
            if not world:
                return (
                    sc.empty(
                        "全球指数",
                        "正在读取腾讯财经" if world is None else "腾讯财经暂不可用",
                    ),
                    None,
                    False,
                )
            idx = self.index % len(history.INDICES)
            key = history.INDICES[idx]
            item = world.get(key)
            if self.level and item:
                sc.rows(
                    [
                        ("指数", item["name"], W),
                        ("点位", f"{item['last']:.2f}", W),
                        ("较昨收", pct(item["change"]), sc.hue(item["change"])),
                        ("当地时间", clock(item), B),
                        ("市场", market.local(key, item["ts"]).strftime("%Z"), L),
                    ]
                )
                return (
                    sc.finish(
                        "2 交易地快照",
                        LABEL[market.status(item, s["now"])],
                        "腾讯财经  X 返回",
                        item["name"],
                    ),
                    None,
                    False,
                )
            start = 3 * (idx // 3)
            for i, k in enumerate(history.INDICES[start : start + 3]):
                r = world.get(k)
                y = 36 + 29 * i
                if k == key:
                    sc.rect(1, y - 10, 2, 21, A)
                sc.text(7, y, r["name"] if r else k, 12, A if k == key else W)
                sc.text(153, y, clock(r)[0:5] if r else "缺失", 11, L, True)
                sc.text(
                    235,
                    y,
                    pct(r["change"]) if r else "—",
                    13,
                    sc.hue(r["change"]) if r else L,
                    True,
                )
            return (
                sc.finish(
                    "2 全球 · " + ("美国" if start else "亚太"),
                    "腾讯财经",
                    "当地快照  W/S 选  回车 时间",
                    "各地交易时钟独立，不跨市排名",
                ),
                None,
                False,
            )
        if self.page == 3:
            news = [
                x
                for x in rt.terminal.headlines.get(c, [])
                if not demo and 0 <= s["now"] - x["ts"] < 86400
            ]
            if not news:
                return (
                    sc.empty(
                        "暂无相关报道",
                        c.upper() + " · 近 24 小时",
                        "A/D 换股   仅公开标题",
                    ),
                    None,
                    False,
                )
            pos = self.index % len(news)
            x = news[pos]
            detail = short(x["site"], 10) + " " + stamp(x["ts"]) + " 港时"
            textblock(
                sc,
                [
                    x["title"],
                    x["title"][72:] or "仅取得标题，不推断涨跌原因。",
                    detail + " · 原文链接见网页掌机区",
                ][self.level],
            )
            sc.refs = [x]
            return (
                sc.finish(
                    "3 " + c.upper(), f"{pos + 1}/{len(news)}", detail, x["title"]
                ),
                None,
                False,
            )
        if self.page == 4:
            item = self.last
            if not item or s["now"] - item["ts"] >= 600:
                return sc.empty("按住 G0 提问", "松开发送 · X 取消"), None, False
            parts = [
                item["answer"],
                item["source"],
                *[x.get("title", "") for x in item.get("refs", [])],
            ]
            if self.level:
                parts = parts[1:]
                sc.refs = item["refs"]
            chunks = [p[i : i + 72] for p in parts for i in range(0, len(p), 72)] or [
                "暂无出处"
            ]
            i = self.index % len(chunks)
            textblock(sc, chunks[i])
            return (
                sc.finish(
                    "4 " + short(item["title"], 8),
                    f"{i + 1}/{len(chunks)}",
                    "W/S 翻页  回车 出处  G0 追问",
                    item["source"],
                ),
                None,
                False,
            )
        if self.page == 5:
            rules = s["rules"]
            if not rules:
                return (
                    sc.empty(
                        "尚无提醒", "行情页按两次回车设置", "或按住 G0 说出提醒条件"
                    ),
                    None,
                    False,
                )
            i = self.index % len(rules)
            r = rules[i]
            if self.level and self.editing != r["id"]:
                self.level = 0
            if self.level == 2:
                textblock(
                    sc,
                    r["code"].upper() + " " + rule_name(dict(r, value=self.threshold)),
                )
                foot = "W/S 调整   回车 预览"
            elif self.level:
                textblock(sc, r.get("code", "").upper() + " " + r["name"])
                foot = "W/S 选择  回车 " + ("返回", "切换启停", "编辑阈值")[self.option]
            else:
                for j, rule in enumerate(rules[i // 3 * 3 : i // 3 * 3 + 3]):
                    y = 35 + 29 * j
                    sc.text(
                        5,
                        y,
                        short(rule.get("code", "")[2:] + " " + rule["name"], 14),
                        11,
                        A if rule == r else W,
                    )
                    sc.text(
                        234,
                        y,
                        "启用" if rule["enabled"] else "暂停",
                        11,
                        B if rule["enabled"] else L,
                        True,
                    )
                foot = "W/S 选中   回车 管理"
            return (
                sc.finish("5 提醒", f"{i + 1}/{len(rules)}", foot, r["name"]),
                r["id"],
                False,
            )
        valid, up, down = breadth(s["rows"])
        if self.level:
            dropped = [
                r
                for r in s["rows"]
                if r.get("error") or r["state"] not in ("fresh", "demo")
            ]
            sc.rows(
                [
                    (
                        r["code"].upper(),
                        "断联" if r.get("error") else LABEL[r["state"]],
                        L,
                    )
                    for r in dropped[(self.index % max(1, len(dropped))) :]
                ]
                or [("全部计入", "", A)]
            )
            return (
                sc.finish(
                    "6 排除项",
                    str(len(dropped)),
                    "W/S 滚动   X 返回",
                    "休市、过期、延迟和无权限不计入",
                ),
                None,
                False,
            )
        sc.text(5, 45, f"{up / valid:.0%}" if valid else "—", 25)
        sc.text(235, 45, f"上涨 {up} / {valid}", 13, A, True)
        sc.rect(6, 70, 228, 8, G)
        if up:
            sc.rect(6, 70, 228 * up / valid, 8, sc.up)
        if down:
            sc.rect(234 - 228 * down / valid, 70, 228 * down / valid, 8, sc.down)
        sc.text(6, 96, f"上涨 {up}    持平 {valid - up - down}    下跌 {down}", 12)
        return (
            sc.finish(
                "6 自选情绪",
                "演示" if demo else "有效盘中",
                "回车 排除项  ·  非市场预测",
                "自选上涨占比，平盘计入分母",
            ),
            None,
            False,
        )

    def render(self, s, ver):
        with self.rt.lock:
            v = self.rt.desk.live()
            if v and not v.get("draft"):
                self.last = v
            sc, target, overlay = self.build(s)
            ops = tuple(sc.ops)
            if self.ops == ops and target == self.target and overlay == self.overlay:
                return
        png = paint(ops)
        frame = image_frame(png)
        with self.rt.lock:
            if ver != self.rt.terminal.version:
                return
            self.ops, self.frame, self.png, self.overlay, self.note, self.target = (
                ops,
                frame,
                png,
                overlay,
                sc.note,
                target,
            )
            self.refs = sc.refs

    def view(self):
        with self.rt.lock:
            return dict(
                page=self.page,
                enabled=self.enabled,
                period=PERIOD[self.period],
                note=self.note,
                overlay=self.overlay,
                checksum=self.frame[0] if self.frame else 0,
                refs=getattr(self, "refs", []),
                names=PAGES,
                quiet=self.rt.e.cfg["quiet"],
            )
