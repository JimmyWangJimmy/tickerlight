"""Reported trade, marketing-year balances, comparable benchmarks and issuer data."""

import csv
import io
import json
import re
import zipfile
from collections import defaultdict
from urllib.parse import urljoin

import openpyxl
import pycountry

OECD = "https://sdmx.oecd.org/public/rest/data/OECD.SDD.TPS,DSD_IMTS@DF_IMTS,1.0/..M+X..M.USD_EXC.N."
PINK = "https://www.worldbank.org/en/research/commodity-markets"
BOOK = "https://thedocs.worldbank.org/en/doc/74e8be41ceb20fa0da750cda2f6b9e4e-0050012026/related/CMO-Historical-Data-Monthly.xlsx"
TWSE = "https://openapi.twse.com.tw/v1/opendata/t187ap05_L"
CROPS = {
    "corn": ("Corn", "玉米"),
    "wheat": ("Wheat", "小麦"),
    "rice": ("Rice, Milled", "大米"),
    "barley": ("Barley", "大麦"),
    "soy": ("Oilseed, Soybean", "大豆"),
    "rapeseed": ("Oilseed, Rapeseed", "油菜籽"),
    "soymeal": ("Meal, Soybean", "豆粕"),
    "palm": ("Oil, Palm", "棕榈油"),
}
FIELDS = {
    "production": ("028", "产量"),
    "use": ("125", "国内消费"),
    "stocks": ("176", "期末库存"),
    "imports": ("057", "进口量"),
    "exports": ("088", "出口量"),
}
BASKETS = {
    "oil": (
        "原油基准",
        "bbl",
        {
            "BRENT": ("Crude oil, Brent", "布伦特"),
            "WTI": ("Crude oil, WTI", "WTI 原油"),
            "DUBAI": ("Crude oil, Dubai", "迪拜原油"),
        },
    ),
    "gas": (
        "各地天然气",
        "mmbtu",
        {
            "USGAS": ("Natural gas, US", "美国天然气"),
            "EUGAS": ("Natural gas, Europe", "欧洲天然气"),
            "JPLNG": ("Liquefied natural gas, Japan", "日本液化气"),
        },
    ),
    "metals": (
        "工业金属",
        "mt",
        {
            "COPPER": ("Copper", "铜"),
            "ALUMINUM": ("Aluminum", "铝"),
            "TIN": ("Tin", "锡"),
            "ZINC": ("Zinc", "锌"),
            "NICKEL": ("Nickel", "镍"),
            "LEAD": ("Lead", "铅"),
        },
    ),
    "grain": (
        "谷物与油籽",
        "mt",
        {
            "CORN": ("Maize", "玉米"),
            "SOY": ("Soybeans", "大豆"),
            "WHEAT": ("Wheat, US HRW", "美国硬红冬麦"),
            "RICE": ("Rice, Thai 5%", "泰国大米 5%"),
            "MEAL": ("Soybean meal", "豆粕"),
        },
    ),
}
DEFS = {
    "reported_exports": ["自主申报贸易", "对全球出口", "USD", "M", "X", "oecd"],
    "reported_imports": ["自主申报贸易", "从全球进口", "USD", "M", "M", "oecd"],
    "reported_balance": ["自主申报贸易", "货物贸易差额", "USD", "M", "X−M", "oecd"],
    "tw_sales": ["企业经营", "上市公司月营收", "千新台币", "M", "t187ap05_L", "twse"],
    "tw_ytd": ["企业经营", "年初至今累计营收", "千新台币", "M", "t187ap05_L", "twse"],
}
for k, (src, label) in CROPS.items():
    for f, (code, desc) in FIELDS.items():
        DEFS[k + "_" + f] = [
            "供需与库存",
            label + " · " + desc,
            "千吨",
            "Y",
            src + " / " + code,
            "psd",
        ]
for k, (label, unit, _) in BASKETS.items():
    DEFS["price_" + k] = ["商品价格", label, "USD/" + unit, "M", k, "pink"]


def company(raw):
    names = {}
    sales, ytd = defaultdict(dict), defaultdict(dict)
    for row in json.loads(raw):
        code = row["公司代號"].strip()
        if not re.fullmatch(r"[0-9]{4,6}", code):
            continue
        t = row["資料年月"]
        y, m = int(t[:-2]) + 1911, int(t[-2:])
        if not 1 <= m <= 12:
            raise ValueError("ROC period")
        for table, field, a, b in [
            (sales, "營業收入-", y, m),
            (sales, "營業收入-", y - 1, m),
            (sales, "營業收入-", y - (m == 1), m - 1 or 12),
            (ytd, "累計營業收入-", y, m),
            (ytd, "累計營業收入-", y - 1, m),
        ]:
            if table is sales:
                suffix = (
                    "當月營收"
                    if (a, b) == (y, m)
                    else "去年當月營收"
                    if b == m
                    else "上月營收"
                )
            else:
                suffix = "當月累計營收" if a == y else "去年累計營收"
            value = row[field + suffix].replace(",", "").strip()
            if re.fullmatch(r"-?\d+(?:\.\d+)?", value):
                table[code][f"{a}-{b:02}"] = float(value)
                names[code] = row["公司名稱"].strip()[:36]
    return sales, ytd, names


def firms(fetch):
    a, b, names = company(fetch(TWSE))
    yield "tw_sales", a, names
    yield "tw_ytd", b, names


def trade(fetch, start, iso, twurl):
    rows = {k: defaultdict(dict) for k in ["X", "M", "B"]}
    for r in csv.DictReader(
        io.StringIO(fetch(f"{OECD}?startPeriod={start}&format=csvfile"))
    ):
        c = iso.get(r["REF_AREA"])
        if not c or not r["OBS_VALUE"] or c == "TW":
            continue
        if (
            r["COUNTERPART_AREA"],
            r["PRODUCT_TYPE"],
            r["FREQ"],
            r["UNIT_MEASURE"],
            r["ADJUSTMENT"],
            r["TRANSFORMATION"],
        ) != ("W", "C", "M", "USD_EXC", "N", "N"):
            continue
        if r["OBS_STATUS"] in ("M", "L", "E", "F"):
            continue
        rows[r["TRADE_FLOW"]][c][r["TIME_PERIOD"]] = round(
            float(r["OBS_VALUE"]) * 10 ** int(r["UNIT_MULT"])
        )
    for row in csv.reader(io.StringIO(fetch(twurl))):
        if not row or not (m := re.fullmatch(r"(\d+)年 *(\d+)月", row[0])):
            continue
        t = f"{int(m[1]) + 1911}-{int(m[2]):02}"
        if t >= start:
            rows["X"]["TW"][t] = round(float(row[2]) * 1e6)
            rows["M"]["TW"][t] = round(float(row[3]) * 1e6)
    table = json.loads(
        fetch(
            "https://www.censtatd.gov.hk/api/get.php?id=410-50001&lang=en&full_series=1"
        )
    )
    fx = json.loads(
        fetch(
            "https://api.hkma.gov.hk/public/market-data-and-statistics/monthly-statistical-bulletin/er-ir/er-eeri-periodaverage?pagesize=100"
        )
    )
    rates = {
        r["end_of_month"]: float(r["usd"]) for r in fx["result"]["records"] if r["usd"]
    }
    for r in table["dataSet"]:
        if (
            r["freq"] != "M"
            or r["svDesc"] != "HK$ million"
            or r["sv"] not in ("VAL_IM", "VAL_TX")
        ):
            continue
        period = str(r["period"])
        t = period[:4] + "-" + period[4:]
        if t >= start and t in rates:
            if not 7 < rates[t] < 9:
                raise ValueError("FX dimensions")
            rows["X" if r["sv"] == "VAL_TX" else "M"]["HK"][t] = round(
                float(r["figure"]) * 1e6 / rates[t]
            )
    if len(rows["X"]["HK"]) < 18:
        raise ValueError("Hong Kong trade coverage")
    for c, values in rows["X"].items():
        for t, x in values.items():
            if t in rows["M"].get(c, {}):
                rows["B"][c][t] = x - rows["M"][c][t]
    for flow, key in zip(
        ("X", "M", "B"), ("exports", "imports", "balance"), strict=True
    ):
        yield "reported_" + key, rows[flow]


def balances(binary, kind, start):
    url = f"https://apps.fas.usda.gov/psdonline/downloads/psd_{kind}_csv.zip"
    names = {c.name: c.alpha_2 for c in pycountry.countries}
    names.update(
        {
            "China": "CN",
            "China, Mainland": "CN",
            "Taiwan": "TW",
            "Korea, South": "KR",
            "Korea, North": "KP",
            "Vietnam": "VN",
            "Russia": "RU",
            "Iran": "IR",
            "Turkey": "TR",
            "Venezuela": "VE",
            "Bolivia": "BO",
            "Egypt": "EG",
            "Tanzania": "TZ",
            "Syria": "SY",
            "Cote d'Ivoire": "CI",
        }
    )
    labels = {v[0]: k for k, v in CROPS.items()}
    fields = {v[0]: k for k, v in FIELDS.items()}
    series = defaultdict(lambda: defaultdict(dict))
    with (
        zipfile.ZipFile(io.BytesIO(binary(url))) as z,
        z.open("psd_" + kind + ".csv") as fh,
    ):
        for row in csv.DictReader(io.TextIOWrapper(fh, encoding="latin-1")):
            y = row["Market_Year"]
            if not start <= int(y) <= start + 12:
                continue
            c = names.get(row["Country_Name"])
            k = labels.get(row["Commodity_Description"])
            f = fields.get(row["Attribute_ID"])
            if not (c and k and f):
                continue
            if row["Unit_Description"] != "(1000 MT)":
                raise ValueError("PSD unit")
            series[k + "_" + f][c][y] = float(row["Value"])
    yield from series.items()


def prices(fetch, binary, start):
    url = BOOK
    try:
        links = re.findall(
            r'href=["\']([^"\']*CMO-Historical-Data-Monthly.xlsx)["\']',
            fetch(PINK),
            re.IGNORECASE,
        )
        for link in links:
            full = urljoin(PINK, link)
            if full.startswith("https://thedocs.worldbank.org/en/doc/"):
                url = full
                break
    except OSError:
        pass
    book = openpyxl.load_workbook(
        io.BytesIO(binary(url)), read_only=True, data_only=True
    )
    rows = list(book["Monthly Prices"].values)
    book.close()
    h = next(i for i, r in enumerate(rows) if "Crude oil, Brent" in r)
    cols = [str(x).strip() for x in rows[h]]
    for key, (_, unit, items) in BASKETS.items():
        out = defaultdict(dict)
        for code, (title, _) in items.items():
            col = cols.index(title)
            if rows[h + 1][col].lower().strip() != f"($/{unit})":
                raise ValueError(title + " unit")
            for r in rows[h + 2 :]:
                t = str(r[0]).replace("M", "-")
                if (
                    t >= start
                    and re.fullmatch(r"\d{4}-\d{2}", t)
                    and isinstance(r[col], (float, int))
                ):
                    out[code][t] = r[col]
        yield "price_" + key, out, {k: v[1] for k, v in items.items()}


M3_INDUSTRIES = {
    "ELECTRONICS": ("A34S", "计算机与电子产品"),
    "MACHINERY": ("A33S", "机械设备"),
    "ELECTRICAL": ("A35S", "电气设备与家电"),
    "TRANSPORT": ("A36S", "运输设备"),
}
M3_METRICS = {
    "shipments": ("VS", "制造业出货额"),
    "new_orders": ("NO", "新增订单"),
    "backlog": ("UO", "未交付订单"),
    "inventory": ("TI", "库存总额"),
}
for key, (tag, title) in M3_METRICS.items():
    DEFS["us_" + key] = ["美国制造业", title, "USD", "M", tag, "census"]


def manufacturing(fetch, start):
    for key, (tag, _) in M3_METRICS.items():
        columns = {v[0] + tag: k for k, v in M3_INDUSTRIES.items()}
        rows = csv.DictReader(
            io.StringIO(
                fetch(
                    "https://fred.stlouisfed.org/graph/fredgraph.csv?id="
                    + ",".join(columns)
                )
            )
        )
        if set(rows.fieldnames or []) != {"observation_date", *columns}:
            raise ValueError("M3 columns")
        data = defaultdict(dict)
        for row in rows:
            t = row["observation_date"]
            if not re.fullmatch(r"\d{4}-\d{2}-01", t):
                raise ValueError("M3 date")
            if t[:7] < start:
                continue
            for col, industry in columns.items():
                if row[col] not in ("", "."):
                    data[industry][t[:7]] = round(float(row[col]) * 1e6)
        yield "us_" + key, data, {k: v[1] for k, v in M3_INDUSTRIES.items()}
