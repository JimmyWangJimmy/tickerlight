"""Generate public synthetic inputs without connecting to the host or any feed."""

from pathlib import Path
import json

from tickerlight import ledger, market


def sample():
    rows = [
        dict(market.replay(c, 85), state="demo")
        for c in ["usNVDA", "usAAPL", "hk00700", "sh600519", "sz300750"]
    ]
    return ledger.collect(
        dict(now=max(q["ts"] for q in rows) + 2, source="demo", rows=rows)
    )


if __name__ == "__main__":
    Path(__file__).with_name("demo.json").write_text(
        json.dumps(sample(), ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
