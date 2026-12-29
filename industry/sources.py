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


def audit(key):
    data = download(URLS[key])
    if key in ("power", "trade"):
        rows = monthly(data)
        info = {}
        for r in sorted(rows, key=lambda r: r["period"]):
            info[str((r["sv"], r["svDesc"], r.get("USER_TYPEDesc")))] = r
    elif key == "port":
        rows = list(csv.reader(io.StringIO(data.decode("utf-8-sig"))))
        info = [rows[0], *rows[-3:]]
    else:
        import re

        text = data.decode()
        links = list(re.finditer(r"statInfId=(\d+)", text))
        info = [text[link.start() - 90 : link.end() + 540] for link in links[:3]]
        Path("report/links.json").write_text(
            json.dumps(info, ensure_ascii=False), encoding="utf-8"
        )
        from openpyxl import load_workbook

        raw = download(
            "https://www.e-stat.go.jp/stat-search/file-download?fileKind=0&statInfId=000040550056"
        )
        book = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
        info = [book.sheetnames]
        for sheet in book:
            rows = []
            for n, row in enumerate(sheet.values):
                if n < 11:
                    rows.append(
                        [str(v)[:60] if v is not None else "" for v in row[:28]]
                    )
                if any("集積回路" in str(v) or "半導体素子" in str(v) for v in row):
                    info.append(
                        [
                            sheet.title,
                            n,
                            rows
                            if not any(q[0] == sheet.title for q in info[1:])
                            else [],
                            list(row)[:34],
                        ]
                    )
        info = json.loads(json.dumps(info, default=str))
    Path(f"report/{key}.json").write_text(
        json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    import concurrent.futures

    Path("report").mkdir(exist_ok=True)
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        list(pool.map(audit, URLS))
