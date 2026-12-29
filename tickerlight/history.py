"""On-demand Tencent chart research. Never fed to price rules or snapshot caches."""

import re
import json
import math
import threading
import time
from datetime import date
from itertools import groupby

from . import market

INDICES = ("sh000001", "sz399001", "hkHSI", "us.IXIC", "us.INX", "us.DJI")


def world():
    raw = market.fetch("https://qt.gtimg.cn/q=" + ",".join(INDICES))
    return market.decode(raw, INDICES)


def bars(code, count=150, *, reader=None):
    read = reader or market.fetch
    code = market.symbol(code)
    if code.startswith("us"):
        quote = read("https://qt.gtimg.cn/q=" + code).decode(
            "gb18030", "replace"
        )
        venue = quote.split("~")[2]
        if not re.fullmatch(re.escape(code[2:]) + r"\.[A-Z]{1,4}", venue):
            raise ValueError("未知挂牌市场")
        code = "us" + venue
    raw = read(
        "https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param="
        + code
        + f",day,,,{count},qfq"
    )
    item = json.loads(raw)["data"][code]
    adjusted = bool(item.get("qfqday"))
    rows = []
    today = market.local(code, time.time()).date()
    for x in (item.get("qfqday") or item["day"])[-count:]:
        day = date.fromisoformat(x[0])
        o, c, h, lo, v = map(float, x[1:6])
        if (
            day > today
            or (rows and rows[-1][0] >= x[0])
            or not 0 < lo <= min(o, c) <= max(o, c) <= h < 1e12
            or not 0 <= v < 1e20
            or not all(map(math.isfinite, (c, o)))
        ):
            raise ValueError("日线无效")
        rows.append([x[0], o, c, h, lo, v])
    return rows, "前复权" if adjusted else "源日线"


def weekly(rows):
    result = []
    for _, items in groupby(
        rows, key=lambda x: date.fromisoformat(x[0]).isocalendar()[:2]
    ):
        xs = list(items)
        result.append(
            [
                xs[-1][0],
                xs[0][1],
                xs[-1][2],
                max(x[3] for x in xs),
                min(x[4] for x in xs),
                sum(x[5] for x in xs),
            ]
        )
    return result


class Charts:
    def __init__(self):
        self.cache = {}
        self.busy = set()

    def get(self, key):
        expiry, value = self.cache.get(key, (0, None))
        if time.monotonic() > expiry and key not in self.busy and len(self.busy) < 2:
            self.busy.add(key)
            threading.Thread(target=self.load, args=(key,), daemon=True).start()
        return value

    def load(self, key):
        try:
            value = world() if key == "world" else bars(key)
            if key != "world" and not value[0]:
                value = False
        except (KeyError, OSError, IndexError, TypeError, ValueError, OverflowError):
            value = False
        self.cache[key] = (
            time.monotonic() + (180 if value and key != "world" else 60),
            value,
        )
        self.busy.discard(key)
