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
    "meti": "https://www.meti.go.jp/statistics/tyo/seidou/result/ichiran/08_seidou.html",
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

        info = [
            s.strip()[:500]
            for s in data.decode("utf-8", errors="replace").splitlines()
            if re.search("時系列|機械|[.]xlsx?|[.]zip|[.]csv", s, re.I)
        ]
    Path(f"report/{key}.json").write_text(
        json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    import concurrent.futures

    Path("report").mkdir(exist_ok=True)
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        list(pool.map(audit, URLS))
