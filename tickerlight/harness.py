"""Reproducible read-only research on a frozen ledger. No free-form model claims."""

import re
from statistics import median

from . import ledger, market, intraday
from .engine import check
from .ledger import block, stamp

TASKS = {
    "brief": "今日研究",
    "challenge": "反向核查",
    "flow": "量价验证",
    "relative": "同期强弱",
    "events": "信息时序",
    "verify": "后续验证",
    "finance": "财务背景",
}


def pct(x):
    return f"{x:+.2f}%"


def move(a, b):
    return round(100 * (b / a - 1), 4)


def consecutive(c, left, right):
    return right // 60 == left // 60 + 1 and block(c, left) == block(c, right)


def trailing(x):
    pts = x["points"]
    if not pts:
        return []
    start = len(pts) - 1
    while start and consecutive(x["code"], pts[start - 1][0], pts[start][0]):
        start -= 1
    return pts[start:]


def tape(x):
    """Five-minute rolling returns. Missing minutes and lunch reset the window."""
    pts = x["points"]
    c = x["code"]
    path = []
    run = 0
    for i, (ts, p, v) in enumerate(pts):
        run = run + 1 if i and consecutive(c, pts[i - 1][0], ts) else 0
        path.append(
            [ts, move(pts[i - 5][1], p) if run >= 5 else None, v if run else None, p]
        )
    out = dict(
        path=path,
        axis=intraday.axis(c, [int(p[0] // 60) for p in pts]),
        pulse=path[-1][1] if path else None,
        ratio=None,
        draw=None,
        range=None,
    )
    if len(pts) < 2:
        return out
    prices = [p for _, p, _ in pts]
    out.update(draw=move(max(prices), prices[-1]), range=[min(prices), max(prices)])
    # Exclude the latest, potentially still forming minute. Never infer an
    # increment for the first observation of a segment.
    seq = trailing(x)
    if len(seq) >= 27:
        vols = [p[2] for p in seq[-26:-1]]
        if None not in vols and sum(vols[:20]) > 0:
            out.update(
                ratio=round(4 * sum(vols[-5:]) / sum(vols[:20]), 4),
                vol_start=seq[-26][0],
                vol_end=seq[-2][0],
                recent=sum(vols[-5:]),
                prior=sum(vols[:20]),
            )
    return out


def comparison(x, rows):
    """At least five intervals, same session, same endpoints. One reference family only."""
    own = {int(t // 60): p for t, p, _ in trailing(x)}
    if len(own) < 6:
        return None
    anchor = max(own)
    candidates = []
    for y in rows.values():
        if (
            y is x
            or not y["eligible"]
            or y["group"] != x["group"]
            or y["state"] != x["state"]
        ):
            continue
        if y["reference"] and y["code"] not in {"usSPY", "hk800000"}:
            continue
        prices = {int(t // 60): p for t, p, _ in trailing(y)}
        if len(prices) < 6 or abs(anchor - max(prices)) > 2:
            continue
        left = max(min(own), min(prices))
        right = min(anchor, max(prices))
        if right - left >= 5:
            candidates.append((y, prices))
    refs = [p for p in candidates if p[0]["reference"]]
    peers = refs or candidates
    if not peers:
        return None
    end = min(anchor, *(max(a) for _, a in peers))
    start = max(end - 30, min(own), *(min(a) for _, a in peers))
    if end - start < 5:
        return None
    splits = {p["code"]: 100 * (a[end] / a[start] - 1) for p, a in peers}
    base = median(splits.values())
    subject = 100 * (own[end] / own[start] - 1)
    name = (
        peers[0][0]["name"]
        if refs
        else "同市场自选中位数"
        if len(peers) > 1
        else peers[0][0]["name"]
    )
    return dict(
        label=name,
        short="恒指"
        if "hk800000" in splits and refs
        else next(iter(splits))[2:]
        if len(splits) == 1
        else "自选中位",
        reference=bool(refs),
        start=start * 60,
        end=end * 60,
        minutes=end - start,
        subject=subject,
        base=base,
        excess=subject - base,
        members=splits,
    )


def agenda(rows):
    items = []
    for x in rows.values():
        if x["reference"]:
            continue
        usable = x["eligible"]
        pulse = tape(x)["pulse"] if usable else None
        # Attention order, never labelled a market ranking or portfolio weight.
        score = abs(x["change"]) if usable else 0
        if usable and pulse is not None:
            score += 2 * abs(pulse)
        priority = 0 if x["state"] in ("demo", "fresh") else 1 if usable else 2
        items.append(
            {
                k: x[k]
                for k in (
                    "name",
                    "code",
                    "state",
                    "status",
                    "change",
                    "venue",
                    "at",
                    "provider",
                    "eligible",
                )
            }
            | dict(priority=priority, score=round(score, 4), pulse=pulse)
        )
    return sorted(items, key=lambda i: (i["priority"], -i["score"], i["code"]))


def run(packet, code=None, task="brief"):
    check(task in TASKS, "不支持的研究任务")
    rows = ledger.normalize(packet)
    queue = agenda(rows)
    check(queue, "没有可研究的自选")
    code = market.symbol(code) if code else queue[0]["code"]
    check(code in rows and not rows[code]["reference"], "该标的未在快照中")
    x = rows[code]
    identity = ledger.digest(packet)
    result = dict(
        schema="tickerlight.report/1",
        id=identity,
        asof=packet["asof"],
        source=packet["source"],
        task=task,
        code=code,
        queue=queue,
        subject={k: v for k, v in x.items() if k != "points"},
        trace=["quality"],
        claims=[],
        refused=not x["eligible"],
    )
    who = x["name"]
    if result["refused"]:
        msg = f"{who} · {x['status']}。本次不判断强弱或涨跌原因。"
        result.update(
            headline=msg,
            counter="没有合格的报价证据。",
            next="核对来源、交易时段和授权后再试。",
            answer=msg,
            spoken=msg,
        )
        return result
    bar = tape(x)
    rel = comparison(x, rows)
    pts = x["points"]
    at = x["at"]
    end = pts[-1][0] if pts else None
    price = x["price"]
    d = x["change"]
    refs = x["news"]
    f = x["filing"]
    result.update(series=bar, comparison=rel)
    result["trace"] += [
        "quote",
        "minute_flow",
        "aligned_peers",
        "event_clock",
        "filing",
    ]
    claims = result["claims"]

    def add(key, label, line, method, ts, seen, src=None):
        check(ts <= seen <= packet["asof"], "证据时间超限")
        claims.append(
            dict(
                key=key,
                label=label,
                text=line,
                method=method,
                at=ts,
                received=seen,
                provider=src or x["provider"],
            )
        )

    add(
        "Q",
        "报价",
        f"{price:.2f} {x['currency']}，较昨收 {pct(d)}",
        f"价格 ÷ 昨收 {x['prev']:.2f} − 1",
        at,
        x["received"],
    )
    if bar["range"]:
        lo, hi = bar["range"]
        add(
            "P",
            "日内位置",
            f"距观测高点 {bar['draw']:.2f}%",
            f"常规时段 {len(pts)} 点，范围 {lo:.2f}–{hi:.2f}，末点 {pts[-1][1]:.2f}。不含未观测区间。",
            end,
            x["bar_received"],
        )
    pulse = bar["pulse"]
    if pulse is not None:
        add(
            "M",
            "短线",
            f"末 5 分钟 {pct(pulse)}",
            f"同段连续 6 点，{pts[-6][1]:.2f} → {pts[-1][1]:.2f}",
            end,
            x["bar_received"],
        )
    ratio = bar["ratio"]
    if ratio is not None:
        add(
            "V",
            "量能",
            f"近 5 分钟均量为此前 20 分钟的 {ratio:.2f} 倍",
            f"剔除末分钟，({bar['recent']:,} ÷ 5) ÷ ({bar['prior']:,} ÷ 20)，单位为{x['volume_unit']}。不代表净流入。",
            bar["vol_end"],
            x["bar_received"],
        )
    if rel:
        others = [rows[c] for c in rel["members"]]
        components = "、".join(
            f"{p['name']} {pct(rel['members'][p['code']])} · {p['provider']}"
            for p in others
        )
        add(
            "B",
            "同期对照",
            f"{rel['minutes']} 分钟相对{rel['label']} {rel['excess']:+.2f} 个百分点",
            f"{stamp(code, rel['start'])} 起，本标的 {pct(rel['subject'])} 减对照 {pct(rel['base'])}。{components}。差值按未舍入收益计算，展示值各自四舍五入。",
            rel["end"],
            max(p["bar_received"] for p in [x, *others]),
            " / ".join(sorted({p["provider"] for p in [x, *others]})),
        )
    if refs:
        ref = refs[0]
        add(
            "N",
            "报道时间",
            ("晚于报价" if ref["after"] else "不晚于报价") + " · 仅标题",
            ref["title"],
            ref["ts"],
            ref["received"],
            ref["site"],
        )
    if f:
        add(
            "F",
            "财务背景",
            f"{f['period']} 每股营收同比 {pct(f['sales'])}",
            "OpenD 报告期与披露日不同。以本机取得时间为可知上界，不作历史归因。",
            f["received"],
            f["received"],
            "富途 OpenD",
        )
    holes = []
    if ratio is None:
        holes.append("连续量样本不足")
    if not rel:
        holes.append("缺同期对照")
    if packet["source"] != "demo":
        for info in x["availability"].values():
            if not info.endswith("已核对"):
                holes.append(info)
    lead = f"{who}较昨收{pct(d)}"
    if pulse is not None:
        lead += "，" + (
            "短线反向"
            if pulse * d < 0
            else "短线同向"
            if pulse * d > 0
            else "短线待确认"
        )
    if pulse is not None and pulse * d < 0:
        counter = (
            f"日内与末 5 分钟方向相反（{pct(pulse)}），单看涨跌幅会遗漏转折。[Q/M]"
        )
    elif rel and rel["excess"] * d < 0:
        counter = f"同段相对{rel['label']} {rel['excess']:+.2f} 个百分点，与日涨跌方向相反。[Q/B]"
    elif ratio is not None and ratio < 1:
        counter = f"量能只有此前的 {ratio:.2f} 倍，这段变化缺少放量支持。[V]"
    elif d > 0 and bar["draw"] is not None and bar["draw"] < -0.01:
        counter = f"末点仍低于观测高点 {abs(bar['draw']):.2f}%，涨幅不等于持续走强。[P]"
    else:
        opposite = [p for p in bar["path"] if p[1] is not None and p[1] * d < 0]
        if opposite:
            row = max(opposite, key=lambda p: abs(p[1]))
            clock = market.local(code, row[0]).strftime("%H:%M")
            counter = f"{clock} 的五分钟变化为 {pct(row[1])}，与日内方向相反。[R]"
            add(
                "R",
                "反向区间",
                counter.split("。")[0],
                "取常规盘内与日涨跌反向、绝对值最大的连续五分钟变化。",
                row[0],
                x["bar_received"],
            )
        else:
            counter = (
                "尚缺连续分钟证据，不能判断短线方向。[Q]"
                if pulse is None
                else "暂未观察到反向窗口，缺少反证不代表趋势会延续。[Q]"
            )
    verify = (
        "下个连续 5 分钟，核对价格方向和均量能否同时延续。"
        if ratio is not None
        else "先取得同一时段连续 27 个分钟点，再验证量能。"
    )
    if x["state"] in ("closed", "break"):
        verify = "复市后重新建立样本，避免跨时段比较。"
    if x["missing"]:
        verify = "先补齐缺失分钟，再核对高低点与量能。"
    lines = {r["key"]: r["text"] + " [" + r["key"] + "]" for r in claims}
    focus = {
        "brief": lead + " [Q" + ("/M" if pulse is not None else "") + "]",
        "challenge": counter,
        "flow": lines.get("V", "分钟量不足，不能判断放量。"),
        "relative": lines.get("B", "没有同一市场的同期对照，不判断相对强弱。"),
        "events": lines.get("N", x["availability"]["news"] + "。") + " 无法据此归因。",
        "finance": lines.get("F", x["availability"]["finance"] + "。"),
        "verify": verify,
    }[task]
    origin = x["provider"] + " · " + x["status"] + " · " + stamp(code, at)
    text = [focus, lines["Q"]]
    if task in ("flow", "brief"):
        text.extend(lines[k] for k in ("M", "V", "B") if k in lines)
    if task == "events" and refs:
        text.append(refs[0]["title"])
    text += [counter, verify, origin]
    # Spoken output never includes untrusted headlines or a model's numbers.
    speech = focus.split("[")[0].replace(who, "").strip("，。 ")
    if task == "brief":
        speech = (
            f"较昨收{pct(d)}。"
            + (f"末五分钟{pct(pulse)}。" if pulse is not None else "")
            + counter.split("[")[0]
        )
    spoken = f"{who}，{x['status']}。" + speech.rstrip("。") + "。"
    if x["state"] in ("closed", "break"):
        spoken += "以上是复盘。"
    if task == "brief" and pulse is not None and pulse * d < 0:
        spoken = f"{who}，{x['status']}。较昨收{pct(d)}，末五分钟{pct(pulse)}，两个方向相反。"
    title = "连续样本不足，暂不判断短线"
    if pulse is not None and d * pulse < 0:
        title = f"较昨收{pct(d)}，末 5 分钟反向{pct(pulse)}"
    elif ratio is not None:
        title = (
            ("日内上涨" if d > 0 else "日内下跌" if d < 0 else "日内持平")
            + ("，但" if ratio < 1 else "，")
            + f"近 5 分钟均量为此前的 {ratio:.2f} 倍"
        )
    elif pulse is not None:
        title = f"末 5 分钟 {pct(pulse)}，量能仍待验证"
    if x["state"] in ("closed", "break"):
        title = "复盘 · " + title
    if task == "brief":
        focus = f"{who} · {title} " + (
            "[Q/M]"
            if pulse is not None and (pulse * d < 0 or ratio is None)
            else "[Q/V]"
            if ratio is not None
            else "[Q]"
        )
        text[0] = focus
    result.update(
        title=title,
        headline=focus,
        counter=counter,
        next=verify,
        gaps=holes,
        answer="\n".join(dict.fromkeys(text)),
        spoken=spoken,
        origin=origin,
    )
    # Cheap output gates also run without Pi. No orphan citations, no
    # price attribution to headlines and no action on incomplete evidence.
    keys = {c["key"] for c in claims}
    cited = {
        k
        for ref in re.findall(r"\[([A-Z/]+)\]", focus + counter)
        for k in ref.split("/")
    }
    check(cited <= keys and len(keys) == len(claims), "依据与结论不匹配")
    check(
        (rel is None) == ("B" not in keys) and (ratio is None) == ("V" not in keys),
        "指标缺少来源",
    )
    check(
        all(
            c["provider"] and c["at"] <= c["received"] <= packet["asof"] for c in claims
        ),
        "证据不可用",
    )
    result["trace"].append("verify")
    return result


def verify(packet, report):
    """Recompute all outputs, not just the content ID. Integrity is not provider authentication."""
    check(run(packet, report["code"], report["task"]) == report, "研究结果与证据不一致")
    return True
