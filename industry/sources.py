"""Read official tables over HTTPS and check their structure before publishing."""

import csv
import io
import json
import subprocess
from pathlib import Path

CSD = "https://www.censtatd.gov.hk/api/get.php?id={}&lang=en&full_series=1"
URLS = {
    "trade": CSD.format("410-50001"),
    "power": CSD.format("915-91201"),
    "port": "https://www.hkmpdb.gov.hk/document/HKP_KTCT-stat_csv1(EN).csv",
    "meti": "https://www.e-stat.go.jp/stat-search/files?kikan=00550&layout=dataset&toukei=00550200&tstat=000001022932",
}


def download(url):
    return subprocess.check_output(
        [
            "curl",
            "--fail",
            "--silent",
            "--show-error",
            "--location",
            "--proto",
            "=https",
            "--max-time",
            "90",
            "--max-filesize",
            "40000000",
            "--retry",
            "2",
            url,
        ],
        timeout=300,
    )


def monthly(raw):
    table = json.loads(raw)
    if (
        table["header"]["status"]["code"] != 0
        or len(table["dataSet"]) != table["header"]["count"]["noOfRecords"]
    ):
        raise ValueError("Incomplete C&SD response")
    return [r for r in table["dataSet"] if r["freq"] == "M"]


import calendar
import concurrent.futures
import math
import re
from datetime import UTC, datetime

JP_FILE = "https://www.e-stat.go.jp/stat-search/file-download?fileKind=0&statInfId="
POWER = {
    "Total": "total",
    "Industrial": "industrial",
    "Commercial": "commercial",
    "Domestic": "domestic",
    "Street lighting": "street",
}
TRADE = {"VAL_IM": "imports", "VAL_TX": "exports", "BAL": "balance", "VAL_TT": "total"}
CHIPS = {
    "1011": ("mos", "モス型計"),
    "0124": ("mcu", "モス型マイクロコンピュータ"),
    "0129": ("memory", "メモリ"),
    "0119": ("linear", "標準線形回路"),
}


def put(rows, month, field, val):
    if not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", month):
        raise ValueError("Invalid month")
    if (
        type(val) not in (float, int)
        or not math.isfinite(val)
        or (val < 0 and field != "balance")
    ):
        raise ValueError(f"Invalid value {month} {field}")
    row = rows.setdefault(month, {})
    if field in row:
        raise ValueError("Duplicate field")
    row[field] = val


def hk(raw, key):
    rows = {}
    if key == "port":
        data = csv.reader(io.StringIO(raw.decode("utf-8-sig")))
        header = next(data)
        if (
            [x.strip() for x in header[:2]] != ["Year", "month"]
            or not header[2].startswith("Kwai Tsing")
            or not header[4].startswith("Total ( '000 TEUs)")
        ):
            raise ValueError("Port header changed")
        for row in data:
            if not row or row[1] == "All":
                continue
            y, m = row[:2]
            month = f"{y}-{list(calendar.month_abbr).index(m):02}"
            for keyname, val in zip(
                ["kwai_tsing", "other", "total"], row[2:5], strict=True
            ):
                put(rows, month, keyname, int(val))
            if abs(int(row[2]) + int(row[3]) - int(row[4])) > 2:
                raise ValueError("Invalid port total")
    else:
        for r in monthly(raw):
            m = str(r["period"])
            if m < "202201":
                continue
            date = m[:4] + "-" + m[4:]
            if key == "trade" and r["svDesc"] == "HK$ million" and r["sv"] in TRADE:
                put(rows, date, TRADE[r["sv"]], r["figure"])
            elif (
                key == "power"
                and r["sv"] == "ELEC_LOCAL"
                and r["svDesc"] == "Terajoule"
            ):
                put(rows, date, POWER[r["USER_TYPEDesc"]], round(r["figure"] / 3.6, 5))
    return dict(sorted(rows.items())[-36:])


def chip_book(raw, year):
    from openpyxl import load_workbook

    book = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    rows = {}
    try:
        data = iter(book["実数表"].values)
        codes, labels = next(data), next(data)
        positions = {}
        for month in range(1, 13):
            date = year + f"{month:02}"
            hits = [i for i, c in enumerate(labels) if str(c).strip() == date]
            if not hits:
                hits = [
                    i
                    for i, c in enumerate(codes)
                    if str(c).strip() == year + f"00{month:02}{month:02}"
                ]
            if len(hits) != 1:
                raise ValueError(f"Unexpected time axis {date}")
            positions[date] = hits[0]
        for row in data:
            if str(row[0]) != "2360" or row[1] not in CHIPS or row[2] not in ("E", "G"):
                continue
            field, label = CHIPS[row[1]]
            if (
                label not in row[5]
                or row[7] != "千個"
                or row[6] != {"E": "販売数量", "G": "出荷その他数量"}[row[2]]
            ):
                raise ValueError(f"Changed item {field}")
            for date, pos in positions.items():
                n = row[pos]
                if n is not None:
                    put(
                        rows,
                        date[:4] + "-" + date[4:],
                        field + ("_sales" if row[2] == "E" else "_other"),
                        n,
                    )
    finally:
        book.close()
    for row in rows.values():
        for field, _ in CHIPS.values():
            row[field] = row[field + "_sales"] + row[field + "_other"]
    if not rows:
        raise ValueError("No semiconductor quantities")
    return dict(sorted(rows.items()))


def japan():
    books = {}
    seen = set()
    for page in (1, 2):
        url = URLS["meti"] + ("&page=2" if page == 2 else "")
        html = download(url).decode()
        links = list(re.finditer(r"statInfId=(\d{12})", html))
        for i, link in enumerate(links):
            stop = links[i + 1].start() if i + 1 < len(links) else link.end() + 5500
            after = re.sub(r"\s+", "", re.sub("<[^>]*>", "", html[link.end() : stop]))
            title = after.split("経済産業省生産動態統計月報")
            if (
                link[1] in seen
                or len(title) < 2
                or not title[1].startswith("1統計表確報")
            ):
                continue
            seen.add(link[1])
            before = re.sub(
                r"\s+",
                "",
                re.sub("<[^>]*>", "", html[link.start() - 2600 : link.start()]),
            )
            months = re.findall(r"(20\d\d)年(\d{1,2})月", before)
            if not months:
                continue
            year, month = months[-1]
            if year not in books:
                books[year] = (link[1], int(month))
        print("Reports", page, books, flush=True)
        if len(books) >= 3:
            break
    if len(books) < 2:
        raise ValueError("Missing annual coverage")
    rows = {}
    files = []
    for y in sorted(books, reverse=True)[:3]:
        file_id, month = books[y]
        data = chip_book(download(JP_FILE + file_id), y)
        if max(data) != f"{y}-{month:02}":
            raise ValueError("Unexpected workbook period")
        rows.update(data)
        files.append(file_id)
    return dict(sorted(rows.items())[-36:]), files


def validate(key, rows):
    required = {
        "trade": set(TRADE.values()),
        "power": set(POWER.values()),
        "port": {"total", "kwai_tsing", "other"},
        "chips": {f + s for f, _ in CHIPS.values() for s in ("", "_sales", "_other")},
    }[key]
    if len(rows) < 13 or len(rows) > 36:
        raise ValueError("Coverage")
    prev = None
    for m, r in sorted(rows.items()):
        year, month = map(int, m.split("-"))
        ordinal = year * 12 + month
        if prev and ordinal != prev + 1:
            raise ValueError("Gap")
        prev = ordinal
        if set(r) != required:
            raise ValueError(f"Incomplete fields {key} {m}")
        if (
            key == "trade"
            and max(
                abs(r["exports"] - r["imports"] - r["balance"]),
                abs(r["imports"] + r["exports"] - r["total"]),
            )
            > 2
        ):
            raise ValueError("Inconsistent trade balance")
        if key == "power" and abs(sum(r.values()) - 2 * r["total"]) > 1:
            raise ValueError("Inconsistent power total")


def attribution(key):
    return (
        "METI Japan, Current Survey of Production 2360 via e-Stat. https://www.e-stat.go.jp/en/terms-of-use"
        if key == "chips"
        else "Hong Kong SAR Government, Census and Statistics Department (410-50001 and 915-91201) and Transport and Logistics Bureau via DATA.GOV.HK. IP in data and copies belongs to the Government and relevant organisations. https://data.gov.hk/en/terms-and-conditions"
    ) + " Edited by TickerLight."


def collect(key):
    rows, files = japan() if key == "chips" else (hk(download(URLS[key]), key), [])
    validate(key, rows)
    print(key, len(rows), max(rows), rows[max(rows)], flush=True)
    return {
        "rows": rows,
        "credit": attribution(key),
        "files": files,
        "checked": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def merge(previous, jobs):
    result = {}
    errors = []
    for key, job in jobs.items():
        old = previous[key]
        validate(key, old["rows"])
        try:
            item = job.result()
            validate(key, item["rows"])
            if max(item["rows"]) < max(old["rows"]) or item["checked"] < old["checked"]:
                raise ValueError("Refusing time regression")
            result[key] = item
        except Exception as exc:  # noqa: BLE001 - isolate each source and fail the quality job
            print(f"Failed {key}: {exc}", flush=True)
            errors.append(key)
            result[key] = old
    return result, errors


if __name__ == "__main__":
    Path("report").mkdir(exist_ok=True)
    previous = json.loads(Path("previous.json").read_text())
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        jobs = {k: pool.submit(collect, k) for k in ("trade", "power", "port", "chips")}
        snapshot, failed = merge(previous, jobs)
    for name, entry in snapshot.items():
        entry["retained"] = name in failed
    Path("report/monthly.json").write_text(
        json.dumps(snapshot, separators=(",", ":")) + "\n"
    )
    Path("report/status.json").write_text(json.dumps(failed))
