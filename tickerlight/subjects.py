"""Extract instruments separately from model-led analysis. No implicit watch changes."""

import re
import unicodedata
from . import market
from .dialogue import ALIASES
from .briefing import symbols
from .lookup import code_for, QQQ

EXTRA = {
    "usSPY": "标普500ETF",
    "usAMZN": "亚马逊",
    "usMETA": "Meta",
    "usGOOGL": "谷歌",
    "usCOIN": "Coinbase",
    "usNFLX": "奈飞",
    "usPLTR": "Palantir",
}
SKIP = set(
    "ETF AI USD HKD EPS PE PB GDP CPI FOMC MACD RSI EMA MA IPO ADR USB US HK SH SZ RSS APP CEO CFO OK TOP K W S A D Q X G B VS NEWS AND ETF NASDAQ YOY SPX HSI ATR ROE EBITDA ROA FCF".split()
)


def clean(text):
    text = unicodedata.normalize("NFKC", text).strip()
    text = re.sub(
        r"(?<![A-Za-z])(?:三[个只]?[扣寇球丘]|[扣寇球丘][,、 ]*[扣寇球丘][,、 ]*[扣寇球丘]|Q[,、 ]*Q[,、 ]*[扣球])(?![a-zA-Z])",
        "QQQ",
        text,
        flags=re.I,
    )
    text = QQQ.sub("QQQ", text)
    for k, v in (
        ("换乘", "换成"),
        ("英为达", "英伟达"),
        ("英伟大", "英伟达"),
        ("平果", "苹果"),
        ("藤讯", "腾讯"),
        ("腾迅", "腾讯"),
        ("毛台", "茅台"),
        ("宁得时代", "宁德时代"),
        ("标普五百", "标普500"),
        ("标谱", "标普"),
        ("回扯", "回撤"),
        ("成教量", "成交量"),
        ("领长", "领涨"),
        ("领掌", "领涨"),
    ):
        text = text.replace(k, v)
    return text


def named(rt, text):
    pool = {
        **{c: x[0] for c, x in market.CATALOG.items()},
        **EXTRA,
        **{c: q["name"] for c, q in rt.e.quotes.items() if not q["demo"]},
    }
    hits = symbols([dict(code=k, name=v) for k, v in pool.items()], text)
    for m in re.finditer(
        r"(?<![a-z0-9.])(?:US\.?[a-z]{1,5}|HK\.?\d{5}|S[HZ]\.?\d{6}|[a-z]{2,5}|\d{5,6})(?![a-z0-9]|\.\d)",
        text,
        re.I,
    ):
        token = m.group()
        if any(
            alias.lower() == token.lower() for c in hits for alias in ALIASES.get(c, [])
        ):
            continue
        if token.upper() in SKIP or any(
            token.lower() == s.lower() for s in pool.values()
        ):
            continue
        if token.isdigit() and re.search(
            "涨到|跌到|突破|上穿|下穿|跌破|高于|低于|超过|达到", text[: m.start()]
        ):
            continue
        c = code_for(token)
        if c and c not in hits:
            hits.append(c)
    return list(dict.fromkeys(hits))


def number(raw):
    raw = raw.replace("两", "二").replace("点", ".")
    digits = "零一二三四五六七八九"
    for i, k in enumerate(digits):
        raw = raw.replace(k, str(i))
    main, _, fraction = raw.partition(".")
    if any(k in main for k in "千百十"):
        acc = 0
        for k, n in zip("千百十", (1000, 100, 10)):
            if k in main:
                digit, main = main.split(k)
                acc += int(digit or "1") * n
        main = str(acc + int(main or "0"))
    return float(main + "." + fraction)


def proposed(text):
    if "提醒" not in text or re.search(
        "取消|删除|关闭|不要|不用|提醒规则|我的提醒|提醒条件|有哪些", text
    ):
        return
    matches = list(
        re.finditer(
            r"(涨到|达到|上穿|突破|高于|超过|涨幅(?:达到|超过|达)?|涨了?|跌到|下穿|跌破|低于|跌幅(?:达到|超过|达)?|跌了?)\s*(百分之)?\s*([零一二三四五六七八九两十百千\d]+(?:[点.][零一二三四五六七八九\d]+)?)\s*(%?)",
            text,
        )
    )
    if len(matches) != 1:
        return False
    m = matches[0]
    side = "down" if m[1].startswith(("低", "跌", "下")) else "up"
    change = bool(m[2] or m[4] or "幅" in m[1])
    if not change and m[1] in ("涨", "跌", "涨了", "跌了"):
        return False
    try:
        value = number(m[3])
    except (ValueError, OverflowError):
        return False
    if change and side == "down":
        value = -value
    return dict(
        kind="price", side=side, field="change" if change else "last", value=value
    )
