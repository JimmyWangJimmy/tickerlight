"""Grounded answers first. Optional local-only model receives just the user's text."""

import http.client
import json
import re

from . import market
from .engine import LABEL, VALID, rule_name, stamp


def quote_line(e, c, now):
    q = e.quotes.get(c)
    if not q:
        return f"{c.upper()} · {e.source(c)} 暂无报价，无法判断涨跌。" + e.errors.get(
            c, ""
        )
    state = e.state(c, now)
    src = "演示回放" if q["demo"] else e.source(c) + " · " + LABEL[state]
    ts = market.local(c, q["ts"]).strftime("%m-%d %H:%M:%S %Z")
    unit = {"us": "USD", "hk": "HKD"}.get(c[:2], "CNY")
    text = (
        f"{q['name']} {q['last']:,.2f} {unit}，较昨收 {q['change']:+.2f}%。{src} · {ts}"
    )
    if state not in VALID:
        text += "，最近快照仅供回看，不触发价格提醒。"
    elif state == "delayed":
        text += f"，延迟约 {int((now - q['ts']) / 60)} 分钟。"
    return text


def why(e, now):
    alert = e.active(now)
    if alert and not e.cfg["quiet"]:
        return f"琥珀灯提醒 · {alert['source']}。{alert['title']}。{alert['body']}"
    if e.cfg["quiet"]:
        return "免打扰已开启。灯光、语音和通知已暂停，提醒仍写入记录。"
    c = e.cfg["selected"]
    if e.state(c, now) not in VALID:
        return "蓝灰灯表示当前没有可用于提醒的报价。" + quote_line(e, c, now)
    return "正在显示当前自选的涨跌，暂无正在闪动的提醒。" + quote_line(e, c, now)


def answer(e, text, now):
    s = text.strip().upper()
    if re.search("事件|日程|财报|议息|接下来|安排", s):
        events = sorted(
            [
                r
                for r in e.cfg["rules"]
                if r["kind"] == "event" and r["enabled"] and r["at"] >= now
            ],
            key=lambda r: r["at"],
        )
        return (
            "你的日程 · " + "；".join(rule_name(r) for r in events[:5])
            if events
            else "目前没有即将到来的自定义日程。可在「新建提醒」里添加财报或议息时间。"
        )
    if re.search("上次|最近|刚才|触发|历史|新闻|消息", s):
        log = [
            i
            for i in e.cfg["log"]
            if not re.search("新闻|消息", s) or i["kind"] == "news"
        ]
        return (
            "\n".join(
                f"{stamp(i['ts'])} · {i['source']} · {i['title']}。{i['body']}"
                for i in log[:3]
            )
            if log
            else "暂无匹配的提醒记录。新闻只覆盖已启用的订阅标题。"
        )
    if re.search("为什么亮|灯|异动|提示|原因", s):
        return why(e, now)
    if re.search("规则|提醒", s):
        rules = [r for r in e.cfg["rules"] if r["enabled"] and not r.get("fired")]
        return (
            "；".join(r.get("code", "").upper() + " " + rule_name(r) for r in rules)
            or "没有启用中的提醒。"
        )
    if re.search("买入|卖出|建仓|预测|推荐|投资建议|能买吗|要买吗", s):
        return "我可以核对行情和提醒，没有依据预测收益或给出买卖建议。"
    matches = []
    for c in e.cfg["watch"]:
        name = e.quotes.get(c, {}).get("name", market.CATALOG.get(c, (c[2:],))[0])
        if name.upper() in s or re.search(
            r"(?<![A-Z0-9])(?:" + c[:2].upper() + r"\.?)?" + c[2:] + r"(?![A-Z0-9])", s
        ):
            matches.append(c)
    if not matches and re.search("跟踪|正在看|选中|当前标的|盯的是", s):
        c = e.cfg["selected"]
        return f"当前跟踪 {c[:2].upper()}.{c[2:]}。" + quote_line(e, c, now)
    if re.search("自选|对比|比较|谁|哪些|排行|全部|哪个|哪只", s) and not matches:
        matches = sorted(
            e.cfg["watch"],
            key=lambda c: e.quotes.get(c, {}).get("change", -1e9),
            reverse=True,
        )
    if (
        not matches
        and re.search(
            r"[A-Z]{2,}|\d{5}|[\u4e00-\u9fff]{2,}(?:的)?(?:股价|行情|涨跌|价格|多少钱)",
            s,
        )
        and not re.search("当前|这只|这个|最新|现在|选中|今天|看看|多少了", s)
    ):
        return "没有识别到这只自选股。请添加标的或使用列表中的名称、代码。"
    if not matches and re.search("股价|价格|涨|跌|行情|走势|多少|表现|波动", s):
        matches = [e.cfg["selected"]]
    if len(matches) > 1 and re.search("最大|最小|最高|最低|哪只|谁", s):
        usable = [c for c in matches if e.state(c, now) in VALID]
        if not usable:
            return "暂无可比较的有效报价。已排除过期、休市和离线数据。"
        bottom = bool(re.search("跌幅最大|跌得最多|最小|最低", s))
        winner = (min if bottom else max)(usable, key=lambda c: e.quotes[c]["change"])
        return (
            f"按较昨收涨跌幅比较 {len(usable)} 只有效自选，"
            + ("最低" if bottom else "最高")
            + "的是 "
            + quote_line(e, winner, now)
        )
    if matches:
        result = "\n".join(
            quote_line(e, c, now) for c in (matches or [e.cfg["selected"]])
        )
        if re.search("波动|走势|分钟", s):
            for c in matches:
                q = e.quotes.get(c)
                if q and q["move"] is not None:
                    result += f"\n{q['name']} 近 5 分钟 {q['move']:+.2f}%。"
                else:
                    result += "\n缺少可比较的 5 分钟数据。"
        if re.search("为何|为什么", s):
            result += "。价格变化不能证明具体成因。"
        return result
    return "本地问答可查自选报价、涨跌、亮灯原因、提醒历史和日程。试试「哪只涨幅最大？」或「下一次事件？」"


def ollama(text, model):
    if (
        not model
        or not re.fullmatch(r"[a-zA-Z0-9_.:/-]+", model)
        or "cloud" in model.lower()
    ):
        raise ValueError("未配置本地模型")
    conn = http.client.HTTPConnection("127.0.0.1", 11434, timeout=35)
    try:
        body = dict(
            model=model,
            stream=False,
            options={"num_predict": 360},
            prompt=text,
            system="用中文解释金融知识。你没有行情和新闻工具，勿编造实时信息或提供买卖建议。",
        )
        conn.request(
            "POST",
            "/api/generate",
            json.dumps(body).encode(),
            {"Content-Type": "application/json"},
        )
        r = conn.getresponse()
        if r.status != 200:
            raise ValueError("本地模型不可用")
        return "本地模型生成 · 未核实\n" + json.loads(r.read(65536))["response"][:1800]
    finally:
        conn.close()
