"""Reduce an official Hong Kong Transport Department Table 4.1(e) CSV to monthly counts."""

import csv
import hashlib
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

HEADER = [
    "YR_MTH",
    "VEHICLE_CLASS_CODE",
    "MAKE",
    "FIRST_REG_STATUS",
    "FIRST_REG_STATUS_REV",
    "FUEL_TYPE_CODE",
    "BODY_TYPE_CODE",
    "FIRST_REG",
]
SOURCE = "https://www.td.gov.hk/datagovhk_tis/mttd-csv/en/table41e_eng.csv"
PAGE = "https://data.gov.hk/en-data/dataset/hk-td-tis_17-monthly-traffic-and-transport-digest-csv/resource/472658ca-1640-4fc2-be5c-eae62f9bf547"
RIGHTS = "Hong Kong SAR Government, Transport Department via DATA.GOV.HK, Table 4.1(e). Data and copies are the intellectual property of the Government and relevant organisations. TickerLight aggregation."


def extract(path):
    by_month = defaultdict(dict)
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f, strict=True)
        if next(reader) != HEADER:
            raise ValueError("Unrecognized Transport Department table")
        for row in reader:
            m, cls, make, _status, _revision, fuel, body, count = row
            if not (
                re.fullmatch(r"20\d\d(0[1-9]|1[0-2])", m)
                and cls == "1"
                and make
                and make.upper() not in {"TOTAL", "ALL", "GRAND TOTAL"}
                and fuel
                and body
                and count.isdecimal()
            ):
                raise ValueError(
                    f"Unexpected dimension or count on line {reader.line_num}"
                )
            # The published table can repeat a label, including zero cells. Sum FIRST_REG, not row counts.
            pair = by_month[m].setdefault(make, [0, 0])
            pair[0] += int(count)
            if fuel == "ELECTRIC":
                pair[1] += int(count)
    months = sorted(by_month)[-25:]
    sequence = [int(m[:4]) * 12 + int(m[4:]) for m in months]
    if len(months) != 25 or sequence[-1] - sequence[0] != 24:
        raise ValueError("Need 25 consecutive months")
    series = {}
    for m in months:
        makes = by_month[m]
        total = [sum(x[i] for x in makes.values()) for i in (0, 1)]
        if not 0 < total[1] <= total[0]:
            raise ValueError(f"Check fuel categories for {m}")
        series[m[:4] + "-" + m[4:]] = {"ALL": total, **dict(sorted(makes.items()))}
    return {
        "source": RIGHTS,
        "source_urls": [PAGE, SOURCE, "https://data.gov.hk/en/terms-and-conditions"],
        "source_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "series": series,
    }


if __name__ == "__main__":
    data = extract(Path(sys.argv[1]))
    Path(__file__).with_name("hk-cars.json").write_text(
        json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
