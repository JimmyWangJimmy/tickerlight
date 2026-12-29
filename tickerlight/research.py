"""Public, read-only research inputs. No trading or subscription calls."""

import json
import math
import subprocess
import sys
from datetime import datetime, timezone
from urllib.request import urlopen
from . import market


TENORS = ["1MONTH", "3MONTH", "1YEAR", "2YEAR", "5YEAR", "10YEAR", "30YEAR"]


def rates_xml(raw):
    from defusedxml import ElementTree

    rows = {}
    for row in ElementTree.fromstring(raw).findall(".//{*}properties"):
        values = {x.tag.split("}")[-1]: x.text for x in row}
        try:
            date = values["NEW_DATE"][:10]
            a = [float(values["BC_" + key]) for key in TENORS]
            if all(math.isfinite(v) and -100 < v < 100 for v in a):
                rows[date] = a
        except (TypeError, ValueError, KeyError):
            continue
    return sorted(rows.items())


def treasury():
    year = datetime.now(timezone.utc).year
    for y in (year, year - 1):
        url = (
            "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xml?data=daily_treasury_yield_curve&field_tdr_date_value="
            + str(y)
        )
        try:
            with urlopen(url, timeout=12) as f:
                raw = f.read(3000000)
        except OSError:
            raw = subprocess.run(
                ["/usr/bin/curl", "-q", "--max-time", "18", "-fsS", url],
                timeout=20,
                capture_output=True,
                check=True,
            ).stdout[:3000000]
        data = rates_xml(raw)
        if data:
            return data[-22:]
    return []


def reports(data):
    out = []
    for row in data.get("report_list", []):
        vals = {int(i["field_id"]): i for i in row.get("item_list", [])}

        def value(k, field="data"):
            v = vals.get(k, {}).get(field)
            if type(v) in (int, float) and math.isfinite(v) and abs(v) < 1e10:
                return v

        out.append(
            dict(
                period=row["period_text"],
                date=row["date_time_str"],
                currency=row.get("currency_code", ""),
                sales=value(5007, "yoy"),
                margin=value(5011),
                eps=value(5003),
                cash=value(5005),
            )
        )
    return sorted(out, key=lambda x: x["date"])[-6:]


def financials(code, python=sys.executable):
    proc = subprocess.run(
        [python, "-m", "tickerlight.research", market.symbol(code)],
        capture_output=True,
        text=True,
        timeout=22,
    )
    for line in proc.stdout.splitlines():
        if line == "TL_DENIED":
            raise PermissionError("财务数据未授权")
        if line.startswith("TL_REPORT "):
            return json.loads(line[10:])
    raise RuntimeError("财务接口未返回")


if __name__ == "__main__":
    code = market.symbol(sys.argv[1])
    from futu import OpenQuoteContext

    context = OpenQuoteContext(host="127.0.0.1", port=11111)
    try:
        ret, data = context.get_financials_statements(
            code[:2].upper() + "." + code[2:], statement_type=4, financial_type=9, num=6
        )
        if ret:
            from .opend import explain, DENIED

            if explain(data) == DENIED:
                print("TL_DENIED", flush=True)
        else:
            print("TL_REPORT " + json.dumps(reports(data), allow_nan=False), flush=True)
    finally:
        context.close()
