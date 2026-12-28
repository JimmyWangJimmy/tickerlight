"""Numeric tools for Pi. All prices, comparisons and chart geometry come from observations."""

import re
import time
from datetime import timedelta, date
from . import history, market, opend, subjects
from .engine import LABEL, check
from .terminal import A, G, L, Scene, pct, region, unit, short


def window(text):
    requested = re.search(
        r"(?:最近|近|过去|前|这)?\s*([0-9一二两三四五六七八九十百]+)\s*(?:个)?(?:交易日|天|日|周|个月)",
        text,
    )
    if requested:
        n = int(subjects.number(requested[1]))
        if requested[0].endswith("周"):
            n *= 5
        if requested[0].endswith("月"):
            n *= 20
        check(1 <= n <= 60, "支持 1 至 60 个交易日，请缩短区间。")
        return n
    if re.search("本周|这周|上周|上月|本月|今年|年初|上季度|去年", text):
        raise ValueError(
            "暂不支持自然周、月或年度边界。请改用近 5、20 或 60 个交易日。"
        )
    return 5


def study(code, text, reverse):
    n = window(text)
    try:
        rows, kind = history.bars(code)
    except (ValueError, KeyError, IndexError, OSError, TypeError, OverflowError):
        raise ValueError("腾讯财经日线暂不可用，无法核验区间量价。") from None
    local = market.local(code, time.time())
    # Never compare a partial day to a full-day average. Keep today out until
    # after the regular close plus a publication buffer.
    after = local.hour * 60 + local.minute >= (
        15 * 60 + 35 if region(code) == "cn" else 16 * 60 + 35
    )
    cutoff = (local.date() - timedelta(days=0 if after else 1)).isoformat()
    rows = [r for r in rows if r[0] <= cutoff]
    check(len(rows) >= max(n + 1, 6), "可用日线不足，无法核查量价。")
    check(
        (local.date() - date.fromisoformat(rows[-1][0])).days <= 10,
        "日线已过期，暂不计算区间表现。",
    )
    period = rows[-n:]
    last = period[-1]
    base = rows[-n - 1]
    mean = sum(x[5] for x in rows[-6:-1]) / 5
    ratio = last[5] / mean if mean > 0 else None
    change = (last[2] / base[2] - 1) * 100
    high = max(x[3] for x in period)
    low = min(x[4] for x in period)
    prefix = f"{code[2:]} 截至 {last[0]}，近 {n} 个交易日{pct(change)}"
    ratio_text = (
        f"末日量是此前 5 日均量的 {ratio:.2f} 倍"
        if ratio is not None
        else "前五日均量为零，无法比较"
    )
    title = f"腾讯财经 · {kind} · {last[0]}"
    note = f"{prefix}，{ratio_text}。区间低点 {low:.2f}，高点 {high:.2f} {unit(code)}。以 {base[0]} 收盘为基期。{title}。成交量不能证明资金流向。"
    sc = Scene("VOL", reverse)
    sc.text(6, 36, pct(change), 18, sc.hue(change))
    sc.text(
        235,
        36,
        f"量 / 前5日  {ratio:.2f}x" if ratio is not None else "均量缺失",
        11,
        A,
        True,
    )
    points = rows[-max(n, 6) :]
    sc.plot([p[2] for p in points], 7, 53, 224, 24, A)
    peak = max(p[5] for p in points) or 1
    width = 228 / len(points)
    for i, x in enumerate(points):
        h = max(1, x[5] / peak * 23)
        sc.rect(6 + i * width, 108 - h, width * 0.74, h, sc.hue(x[2] - x[1]))
    sc.finish(code[2:] + " · 量价", f"近{n}日 · 图{len(points)}日", title, note)
    return (
        sc,
        note,
        dict(
            days=n,
            change=round(change, 3),
            ratio=round(ratio, 3) if ratio is not None else None,
            end=last[0],
        ),
    )


def read(rt, codes, mode):
    batch = {}
    errors = {}
    with rt.lock:
        for c in codes:
            if c in rt.e.quotes and c not in rt.e.errors:
                batch[c] = dict(rt.e.quotes[c])
    for src in ("opend", "tencent"):
        missing = [
            c for c in codes if market.provider(mode, c) == src and c not in batch
        ]
        if not missing:
            continue
        if src == "opend":
            rows, err = opend.read(missing, rt.opend_python, timeout=10)
            errors.update(err)
        else:
            try:
                rows = market.quotes(missing)
            except (OSError, ValueError):
                rows = {}
        batch.update(rows)
    now = time.time()
    for c in codes:
        q = batch.get(c)
        check(
            q and q.get("code") == c,
            c.upper() + " · " + errors.get(c, "缺少快照，无法核实"),
        )
        state = market.status(q, now, rt.e.cfg["delayed"])
        check(
            state in ("fresh", "closed", "delayed") and -15 <= now - q["ts"] <= 604800,
            c.upper() + " · " + LABEL[state] + "，时间或状态不足以进行比较",
        )
        q["state"] = state
        q["provider"] = market.PROVIDERS[market.provider(mode, c)]
    return [batch[c] for c in codes]


def source(q):
    c = q["code"]
    return (
        f"{c.upper()} · {q['provider']} · "
        + market.local(c, q["ts"]).strftime("%m/%d %H:%M:%S %Z")
        + " · "
        + LABEL[q["state"]]
    )


def contrast(rows, reverse):
    q = rows[0]
    c = q["code"]
    ok = all(
        region(c) == region(r["code"])
        and r["state"] == q["state"]
        and market.local(c, q["ts"]).date() == market.local(r["code"], r["ts"]).date()
        and abs(q["ts"] - r["ts"]) <= 120
        for r in rows
    )
    sc = Scene("CMP", reverse)
    changes = [r["change"] for r in rows]
    scale = max(0.01, *map(abs, changes))
    values = []
    for i, r in enumerate(rows):
        y = 36 + i * max(17, 62 // (len(rows) - 1))
        name = short(r["name"], 7)
        sc.text(6, y, name, 11, A if i == 0 else L)
        sc.line(121, y - 7, 121, y + 7, G)
        w = round(37 * r["change"] / scale)
        if w:
            sc.rect(min(121, 121 + w), y - 4, abs(w), 8, sc.hue(w))
        sc.text(235, y, pct(r["change"]), 12, sc.hue(w), True)
        values.append(name + " " + pct(r["change"]))
    note = "，".join(values) + "。"
    if ok:
        ranking = sorted(rows, key=lambda x: x["change"], reverse=True)
        hi, lo = ranking[0], ranking[-1]
        diff = hi["change"] - lo["change"]
        note += (
            f"{hi['name']}领先{lo['name']} {diff:.2f} 个百分点。"
            if diff >= 0.005
            else "最大差异不足 0.005 个百分点。"
        ) + "各自相对昨收，快照相差不超过两分钟。"
    else:
        note += "市场、状态或时间不一致，只列快照，不排名或相减。"
    sc.finish(
        "涨跌对照",
        "同期 · 较昨收" if ok else "非同期 · 不排名",
        q["provider"] + " " + market.local(c, q["ts"]).strftime("%m/%d %H:%M %Z")
        if len({r["provider"] for r in rows}) == 1
        else "多源 · 4 对话查时间",
        note,
    )
    return sc, note, ok
