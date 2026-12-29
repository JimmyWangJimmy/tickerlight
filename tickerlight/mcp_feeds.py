"""Fixed destinations only. No account, user files, credentials or web runtime."""

import json
import re
import subprocess
import sys
import time
from datetime import date
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler

from . import dialogue, history, ledger, market, opend

PUBLIC = "Tencent Finance"
FUTU = "Futu OpenD"
FIN = "Eastmoney"
PRESS = "Futu News"
HOSTS = {
    "qt.gtimg.cn",
    "web.ifzq.gtimg.cn",
    "datacenter-web.eastmoney.com",
    "datacenter.eastmoney.com",
    "ai-news-search.futunn.com",
}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *_):
        raise ValueError("no redirects")


def get(url):
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.netloc not in HOSTS:
        raise ValueError("destination")
    client = build_opener(ProxyHandler({}), NoRedirect())
    req = Request(
        url,
        headers={
            "User-Agent": "TickerLight/1.0 (https://github.com/JimmyWangJimmy/tickerlight)"
        },
    )
    for attempt in range(2):
        try:
            with client.open(req, timeout=4) as response:
                raw = response.read(3000001)
                if len(raw) > 3000000:
                    raise ValueError("size")
                return raw
        except OSError as exc:
            if attempt or getattr(exc, "code", None) not in (None, 502, 503, 504):
                raise


def sdk(job, codes, stamps=None):
    # The gateway SDK can log to stdout and retry forever. Isolate both.
    args = {"quotes": ("opend", codes), "minutes": ("intraday", [codes, None, stamps])}
    module, payload = args[job]
    proc = subprocess.run(
        [sys.executable, "-I", "-m", "tickerlight." + module],
        input=json.dumps(payload),
        text=True,
        capture_output=True,
        check=True,
        timeout=16,
    )
    prefix = "TL_QUOTES " if job == "quotes" else "TL_MIN "
    for line in reversed(proc.stdout.splitlines()):
        if line.startswith(prefix):
            return json.loads(line[len(prefix) :])
    raise RuntimeError("missing result")


def quotes(codes):
    return market.decode(get("https://qt.gtimg.cn/q=" + ",".join(codes)), codes), {}


def bars(c, period, limit):
    data, adj = history.bars(
        c, min(250, max(30, limit * (7 if period == "week" else 1))), reader=get
    )
    return (history.weekly(data) if period == "week" else data)[-limit:], adj


def dataset(report, sort, where="", limit=12):
    url = (
        (
            "https://datacenter.eastmoney.com/securities"
            if "F10" in report
            else "https://datacenter-web.eastmoney.com"
        )
        + "/api/data/v1/get?"
        + urlencode(
            dict(
                reportName=report,
                columns="ALL",
                pageSize=limit,
                filter=where,
                sortTypes=-1,
                sortColumns=sort,
                source="F10",
                client="PC",
            )
        )
    )
    data = json.loads(get(url))
    if not data.get("success") and not data.get("result"):
        raise ValueError("provider error")
    return data["result"]["data"][:limit]


def numeric(value):
    return value if ledger.number(value) else None


def financial(c):
    venue = c[:2]
    cn = venue in ("sh", "sz")
    day = "REPORTDATE" if cn else "REPORT_DATE"
    source = {
        "us": "RPT_USF10_FN_GMAININDICATOR",
        "hk": "RPT_HKF10_FN_MAININDICATOR",
    }.get(venue, "RPT_LICO_FN_CPD")
    rows = dataset(source, day, f'(SECURITY_CODE="{c[2:]}")')
    out = []
    today = market.local(c, time.time()).date()
    for row in rows:
        if row["SECURITY_CODE"] != c[2:]:
            continue
        if (
            cn
            and row.get("SECUCODE")
            and row["SECUCODE"] != opend.futu_code(c)[3:] + "." + venue.upper()
        ):
            continue
        if venue == "us" and row.get("DATE_TYPE") != "单季报":
            continue
        period = date.fromisoformat(row[day][:10])
        disclosure = row.get("NOTICE_DATE")
        if period > today or (
            disclosure and date.fromisoformat(disclosure[:10]) > today
        ):
            continue
        start = (
            str(period.year) + "-01-01" if cn else (row.get("START_DATE") or "")[:10]
        )
        if start:
            date.fromisoformat(start)
        currency = "CNY" if cn else row.get("CURRENCY_ABBR") or row.get("CURRENCY")
        if not re.fullmatch("[A-Z]{3}", str(currency)):
            currency = None
        out.append(
            dict(
                end=str(period),
                start=start or None,
                notice_date=disclosure[:10] if disclosure else None,
                basis="quarter" if venue == "us" else "cumulative",
                currency=currency,
                revenue=numeric(
                    row.get("TOTAL_OPERATE_INCOME" if cn else "OPERATE_INCOME")
                ),
                parent_profit=numeric(
                    row.get(
                        {"us": "PARENT_HOLDER_NETPROFIT", "hk": "HOLDER_PROFIT"}.get(
                            venue, "PARENT_NETPROFIT"
                        )
                    )
                ),
                basic_eps=numeric(row.get("BASIC_EPS")),
            )
        )
    return source, out[:4]


def gateway_financial(c):
    p = subprocess.run(
        [sys.executable, "-I", "-m", "tickerlight.research", c],
        text=True,
        capture_output=True,
        timeout=15,
        check=True,
    )
    for line in p.stdout.splitlines():
        if line == "TL_DENIED":
            raise PermissionError
        if line.startswith("TL_REPORT "):
            out = []
            today = market.local(c, time.time()).date()
            for row in json.loads(line[10:]):
                if date.fromisoformat(row["date"][:10]) <= today:
                    out.append(
                        dict(
                            end=row["date"][:10],
                            basis="quarter",
                            currency=row["currency"],
                            sales_per_share_yoy_pct=row["sales"],
                            eps=row["eps"],
                            margin_raw=row["margin"],
                            cash_raw=row["cash"],
                        )
                    )
            return "OpenD/4/9", out[::-1][:4]
    raise ValueError("unavailable")


def events(c, kind):
    name = market.CATALOG.get(c, (c[2:],))[0]
    keyword = "QQQ" if c == "usQQQ" else name
    url = "https://ai-news-search.futunn.com/news_search?" + urlencode(
        dict(
            keyword=keyword,
            size=30,
            news_type=1 if kind == "news" else 2,
            lang="zh-CN",
            sort_type=2,
        )
    )
    items = dialogue.futu_titles(json.loads(get(url)))
    now = int(time.time())
    if kind == "news":
        terms = [s for s in dialogue.terms(c, name) if len(s) > 1]
        return dialogue.relevant(items, terms, now, limit=5)
    # Notices need a precise issuer prefix. Reject ADRs, warrants and related ETFs.
    out = []
    for title, link, ts, site in sorted(items, key=lambda x: -x[2]):
        if (
            not 0 <= now - ts < 180 * 86400
            or len(title) > 160
            or dialogue.BAD.search(title)
            or not title.startswith(name)
            or re.search("ADR|窝轮|认购证|认沽证", title, re.I)
            or not re.match(r"[ |：:，(（0-9年关于第]", title[len(name) :])
            or any(e["link"] == link or e["title"] == title for e in out)
        ):
            continue
        out.append(dict(title=title, link=link, ts=ts, site=site))
    return out[:5]


def macro(indicator):
    if indicator == "cn_cpi":
        data = dataset("RPT_ECONOMY_CPI", "REPORT_DATE")
        today = market.local("sh", time.time()).date()
        return (
            FIN,
            ["month", "yoy_pct", "mom_pct"],
            [
                [
                    x["REPORT_DATE"][:7],
                    numeric(x["NATIONAL_SAME"]),
                    numeric(x["NATIONAL_SEQUENTIAL"]),
                ]
                for x in reversed(data)
                if date.fromisoformat(x["REPORT_DATE"][:10]) <= today
            ],
        )
    # Fields published on https://data.eastmoney.com/cjsj/zmgzsyl.html
    today = market.local("us", time.time()).date()
    data = dataset("RPTA_WEB_TREASURYYIELD", "SOLAR_DATE", limit=30)
    fields = ["EMG00001306", "EMG00001308", "EMG00001310", "EMG00001312"]
    rows = []
    for x in reversed(data):
        day = date.fromisoformat(x["SOLAR_DATE"][:10])
        vals = [numeric(x[k]) for k in fields]
        if day <= today and any(v is not None for v in vals):
            rows.append([str(day), *vals])
    return FIN, ["date", "2Y", "5Y", "10Y", "30Y"], rows[-22:]
