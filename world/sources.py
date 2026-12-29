"""Public statistical series. Dates denote observation periods, not publication dates."""

import csv
import gzip
import io
import json
import math
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import atlas
import pycountry

TODAY = datetime.now(UTC).date()
START = f"{TODAY.year - 3}-{TODAY.month:02}"
ISO = {c.alpha_3: c.alpha_2 for c in pycountry.countries}
PRODUCTS = {
    "芯片与电子": {
        "8542": "集成电路及零件",
        "854231": "处理器与控制器",
        "854232": "存储器",
        "854233": "放大器",
        "854239": "其他集成电路",
        "381800": "掺杂电子材料",
        "8486": "半导体与平板显示制造设备及零件",
        "848620": "半导体器件与集成电路制造设备",
        "8541": "半导体器件（含光伏与 LED）",
        "8534": "印刷电路",
        "8471": "计算机及部件",
        "8517": "通信设备",
    },
    "汽车与工业": {
        "8703": "乘用车",
        "870380": "纯电动乘用车",
        "850760": "锂离子电池",
        "8504": "变压器与静态变流器等",
        "8544": "绝缘线缆",
        "8802": "航空器及航天器",
        "8411": "涡轮喷气发动机等",
        "8479": "其他独立功能机械",
    },
    "能源与原料": {
        "2709": "原油",
        "2711": "石油气及其他气态烃",
        "2701": "煤",
        "2601": "铁矿砂",
        "7403": "精炼铜与铜合金（未锻轧）",
        "7208": "热轧钢板卷",
        "7601": "未锻轧铝",
        "3102": "氮肥",
    },
    "消费与医药": {
        "3004": "定量包装药品",
        "9018": "医疗仪器",
        "1201": "大豆",
        "1001": "小麦",
        "0901": "咖啡",
        "6109": "针织 T 恤及背心",
        "6403": "皮面鞋靴",
        "3304": "美容与护肤品",
    },
}
WDI = {
    "exports": ("TX.VAL.MRCH.CD.WT", "货物出口", "USD"),
    "imports": ("TM.VAL.MRCH.CD.WT", "货物进口", "USD"),
    "ports": ("IS.SHP.GOOD.TU", "集装箱港口吞吐量", "TEU"),
    "gdp": ("NY.GDP.MKTP.CD", "国内生产总值", "USD"),
    "growth": ("NY.GDP.MKTP.KD.ZG", "实际 GDP 增速", "%"),
    "manufacturing": ("NV.IND.MANF.CD", "制造业增加值", "USD"),
    "agriculture": ("NV.AGR.TOTL.CD", "农林渔业增加值", "USD"),
    "services": ("NV.SRV.TOTL.CD", "服务业增加值", "USD"),
    "tech": ("TX.VAL.TECH.CD", "高技术产品出口", "USD"),
    "research": ("GB.XPD.RSDV.GD.ZS", "研发支出占 GDP", "%"),
    "internet": ("IT.NET.USER.ZS", "互联网普及率", "%"),
    "population": ("SP.POP.TOTL", "人口", "人"),
}
POWER = {
    "Demand": "电力需求",
    "Total generation": "发电量",
    "Solar": "太阳能发电",
    "Wind": "风力发电",
    "Nuclear": "核电",
    "Coal": "燃煤发电",
    "Gas": "燃气发电",
    "Hydro": "水力发电",
}
PORT = "https://www.twport.com.tw/fapi/opendata?id=13878"
TRADE = "https://web02.mof.gov.tw/njswww/webMain.aspx?codlst0=11001001&compmode=00&cycle=41&fld0=1&funid=i8101&kind=21&outkind=1&outmode=12&sys=220&type=4&utf=1&ym=9000"
EMBER = "https://files.ember-energy.org/public-downloads/generation/outputs/release_generation_monthly_global.csv"
EU = "https://ec.europa.eu/eurostat/api/comext/dissemination/statistics/1.0/data/DS-045409?"
catalog = {}
for group, ps in PRODUCTS.items():
    for code, label in ps.items():
        for flow in ("in", "out"):
            catalog[f"hs{code}_{flow}"] = [group, label, "EUR", "M", code, flow]
for key, (code, label, unit) in WDI.items():
    catalog[key] = ["经济与物流", label, unit, "Y", code, "wdi"]
for code, label in POWER.items():
    catalog[code.lower().replace(" ", "_")] = ["电力", label, "TWh", "M", code, "ember"]


catalog.update(atlas.DEFS)


def fetch(url):
    return binary(url).decode("utf-8-sig")


def binary(url):
    for attempt in range(3):
        try:
            with urlopen(
                Request(
                    url,
                    headers={
                        "User-Agent": "TickerLight/1.0 (+https://github.com/JimmyWangJimmy/tickerlight)",
                        "Accept-Encoding": "gzip",
                    },
                ),
                timeout=60,
            ) as r:
                data = r.read()
                return (
                    gzip.decompress(data)
                    if r.headers.get("Content-Encoding") == "gzip"
                    else data
                )
        except Exception:
            if attempt == 2:
                raise
            time.sleep(3 * (attempt + 1))


def comext(x, codes):
    if x["id"] != [
        "freq",
        "reporter",
        "partner",
        "product",
        "flow",
        "indicators",
        "time",
    ]:
        raise ValueError("dimension change")
    d = [x["dimension"][key]["category"]["index"] for key in x["id"]]
    if (
        list(d[0]) != ["M"]
        or list(d[1]) != ["EU27_2020"]
        or list(d[5]) != ["VALUE_IN_EUROS"]
    ):
        raise ValueError("scope")
    v = x["value"]
    for code in codes:
        for f, flow in enumerate(("in", "out"), 1):
            rows = {}
            for c, i in d[2].items():
                if c not in ISO.values():
                    continue
                base = ((i * len(d[3]) + d[3][code]) * len(d[4]) + d[4][str(f)]) * len(
                    d[6]
                )
                for t, j in d[6].items():
                    val = v.get(str(base + j)) if isinstance(v, dict) else v[base + j]
                    if val is not None:
                        rows.setdefault(c, {})[t] = val
            yield f"hs{code}_{flow}", rows


def eu(codes):
    url = EU + urlencode(
        {
            "freq": "M",
            "reporter": "EU27_2020",
            "product": codes,
            "flow": [1, 2],
            "indicators": "VALUE_IN_EUROS",
            "sinceTimePeriod": START,
        },
        doseq=True,
    )
    yield from comext(json.loads(fetch(url)), codes)


def power():
    out = {k: {} for k in POWER}
    for row in csv.DictReader(io.StringIO(fetch(EMBER))):
        c = ISO.get(row["ISO 3 code"])
        k = row["Electricity source"]
        t = row["Date"][:7]
        v = row["Generation (TWh)"]
        if c and k in out and v and t >= START:
            out[k].setdefault(c, {})[t] = float(v)
    for k, data in out.items():
        yield k.lower().replace(" ", "_"), data


def taiwan(text, kind):
    totals = {}
    for row in list(csv.reader(io.StringIO(text)))[1:]:
        if not row:
            continue
        if kind == "ports":
            if row[1] != "國際商港" or not re.fullmatch(r"\d{6}", row[0]):
                continue
            year, month, val = row[0][:4], int(row[0][-2:]), float(row[2])
        else:
            match = re.fullmatch(r"(\d+)年 *(\d+)月", row[0])
            if not match:
                continue
            year, month, val = (
                str(int(match[1]) + 1911),
                int(match[2]),
                round(float(row[2 if kind == "exports" else 3]) * 1e6),
            )
        if int(year) >= 2014:
            totals.setdefault(year, {})[month] = val
    return {
        y: sum(m.values()) for y, m in totals.items() if set(m) == set(range(1, 13))
    }


def wdi(key):
    code = WDI[key][0]
    meta, rows = json.loads(
        fetch(
            f"https://api.worldbank.org/v2/country/all/indicator/{code}?format=json&date=2014:{TODAY.year}&per_page=20000"
        )
    )
    if meta["pages"] != 1:
        raise ValueError("pagination")
    data = {}
    for row in rows:
        c = ISO.get(row["countryiso3code"])
        if c and row["value"] is not None and row["indicator"]["id"] == code:
            data.setdefault(c, {})[row["date"]] = row["value"]
    if key in ("exports", "imports", "ports"):
        data["TW"] = taiwan(fetch(PORT if key == "ports" else TRADE), key)
        if not data["TW"]:
            raise ValueError("missing annual supplement")
    yield key, data


def normalize(key, data):
    monthly = catalog[key][3] == "M"
    times = sorted({t for series in data.values() for t in series})
    kind = catalog[key][-1]
    required_size = {
        "census": (4, 18),
        "twse": (700, 2),
        "pink": (3, 20),
        "psd": (3, 5),
    }.get(kind, (10, 18 if monthly else 5))
    if len(data) < required_size[0] or len(times) < required_size[1]:
        raise ValueError("insufficient coverage")
    if key in ("hs8542_in", "hs8542_out", "ports", "imports", "exports", "demand"):
        required = {"CN", "US", "JP", "KR", "TW", "HK"}
        if key == "demand":
            required.remove("HK")
        if not required <= data.keys():
            raise ValueError(f"missing core markets {required - data.keys()}")
    if monthly:
        times = [
            f"{y}-{m:02}"
            for y in range(int(times[0][:4]), int(times[-1][:4]) + 1)
            for m in range(1, 13)
            if times[0] <= f"{y}-{m:02}" <= times[-1]
        ]
    else:
        times = [str(y) for y in range(int(times[0]), int(times[-1]) + 1)]
    if kind == "twse" and len(times) < 13:
        raise ValueError("incomplete year comparison")
    for t in times:
        if datetime.strptime(t, "%Y-%m" if monthly else "%Y").date() > TODAY:
            raise ValueError("future observation")
    for series in data.values():
        if not all(math.isfinite(v) for v in series.values()):
            raise ValueError("bad value")
    kind = catalog[key][-1]
    attribution = {
        "census": "U.S. Census Bureau, M3, seasonally adjusted, retrieved from FRED, Federal Reserve Bank of St. Louis, series A34S/A33S/A35S/A36S"
        + catalog[key][4],
        "twse": "TWSE data.gov.tw 18420 Open Government Data License v1",
        "psd": "USDA FAS Production Supply and Distribution including estimates",
        "pink": "World Bank Commodity Price Data (Pink Sheet)",
        "oecd": "OECD International Merchandise Trade DSD_IMTS, HK C&SD and HKMA (Government of HKSAR, DATA.GOV.HK), TW Ministry of Finance 8378 (Open Government Data License v1)",
        "wdi": "World Bank WDI " + catalog[key][4] + " CC BY 4.0",
        "ember": "Ember Monthly Electricity Data CC BY 4.0",
    }.get(
        kind,
        "Eurostat Comext DS-045409 EU27_2020. Eurostat is not responsible for this adaptation.",
    )
    if key in ("exports", "imports", "ports"):
        attribution += (
            ". TW: "
            + (
                "Taiwan International Ports Corporation 8368"
                if key == "ports"
                else "Ministry of Finance 8378"
            )
            + " (data.gov.tw, Open Government Data License v1)"
        )
    return {
        "metric": key,
        "source": attribution
        + ". Processed by TickerLight. https://github.com/JimmyWangJimmy/tickerlight/blob/main/docs/global.md",
        "checked": str(TODAY),
        "periods": times,
        "rows": {c: [s.get(t) for t in times] for c, s in sorted(data.items())},
    }


def collect(job):
    fn, arg = job
    out = {}
    try:
        for key, data, *labels in fn(*arg):
            try:
                out[key] = normalize(key, data)
                if labels:
                    out[key]["labels"] = labels[0]
            except (OSError, ValueError, KeyError, IndexError, TypeError) as e:
                print(key, e, flush=True)
    except (OSError, ValueError, KeyError, IndexError, TypeError) as e:
        print(fn.__name__, arg, str(e)[:150], flush=True)
    return out


def main():
    codes = [k for ps in PRODUCTS.values() for k in ps]
    jobs = (
        [
            (power, ()),
            (atlas.trade, (fetch, START, ISO, TRADE)),
            (atlas.prices, (fetch, binary, START)),
            (atlas.manufacturing, (fetch, START)),
            (atlas.firms, (fetch,)),
            (atlas.balances, (binary, "grains_pulses", TODAY.year - 12)),
            (atlas.balances, (binary, "oilseeds", TODAY.year - 12)),
        ]
        + [(eu, (codes[i : i + 4],)) for i in range(0, len(codes), 4)]
        + [(wdi, (k,)) for k in WDI]
    )
    with ThreadPoolExecutor(4) as pool:
        all_data = {k: d for batch in pool.map(collect, jobs) for k, d in batch.items()}
    report = Path("report")
    report.mkdir(exist_ok=True)
    (report / "index.json").write_text(
        json.dumps(
            {"catalog": catalog, "markets": sorted(ISO.values())},
            ensure_ascii=False,
            indent=2,
        )
        + "\n"
    )
    errors = []
    for key in catalog:
        path = Path("previous", key + ".json")
        old = json.loads(path.read_text()) if path.exists() else None
        item = all_data.get(key)
        if item and old and catalog[key][-1] == "twse":
            # Preserve prior actual monthly releases. Source revisions win.
            dates = sorted(set(old["periods"]) | set(item["periods"]))[-36:]
            for c, vals in item["rows"].items():
                series = dict(zip(old["periods"], old["rows"].get(c, []), strict=False))
                series.update(
                    {
                        t: v
                        for t, v in zip(item["periods"], vals, strict=True)
                        if v is not None
                    }
                )
                item["rows"][c] = [series.get(t) for t in dates]
            item["periods"] = dates
        if not item or (
            old
            and (
                item["periods"][-1] < old["periods"][-1]
                or len(item["rows"]) < 0.85 * len(old["rows"])
            )
        ):
            errors.append(key)
            if not old:
                continue
            item = old
        print(key, len(item["rows"]), item["periods"][-1])
        (report / path.name).write_text(
            json.dumps(item, separators=(",", ":"), allow_nan=False) + "\n"
        )
    (report / "status.json").write_text(json.dumps(errors))
    print("Retained or missing:", errors)


if __name__ == "__main__":
    main()
