"""Offline examples and deterministic replay. See docs/research.md."""

import argparse
import json
import os
import sys
from pathlib import Path

from . import harness, ledger
from .engine import check

ROOT = Path(__file__).resolve().parents[1] / "benchmarks"


def read(file):
    with Path(file).open("rb") as f:
        raw = f.read(4_000_001)
    check(len(raw) <= 4_000_000, "快照过大")
    return json.loads(raw)


def save(file, value):
    with os.fdopen(
        os.open(file, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600), "w"
    ) as out:
        json.dump(value, out, ensure_ascii=False, allow_nan=False, indent=2)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "mode", choices=["demo", "live", "replay", "verify", "benchmark"]
    )
    parser.add_argument("file", nargs="?")
    parser.add_argument("--code")
    parser.add_argument("--task", choices=harness.TASKS)
    parser.add_argument(
        "--save", help="New private JSON file, includes source observations"
    )
    parser.add_argument("--json", action="store_true")
    parser.add_argument(
        "--model-dir", help="Optional local Qwen router benchmark, no downloads"
    )
    args = parser.parse_args()
    if args.mode == "benchmark":
        from .scorecard import evaluate

        return evaluate(args.model_dir)
    if args.mode == "live":
        from urllib.request import build_opener, ProxyHandler, HTTPRedirectHandler

        class LocalOnly(HTTPRedirectHandler):
            def redirect_request(self, *_):
                raise ValueError("本机接口拒绝跳转")

        client = build_opener(ProxyHandler({}), LocalOnly())
        with client.open("http://127.0.0.1:8781/api/observations/", timeout=5) as f:
            packet = json.load(f)
    elif args.mode == "demo":
        packet = read(ROOT / "demo.json")
    else:
        check(args.file, "需要本地 JSON 文件")
        obj = read(args.file)
        packet = obj.get("packet", obj)
        if args.mode == "verify":
            harness.verify(packet, obj["report"])
            print("Verified", ledger.digest(packet))
            return 0
        if "report" in obj:
            args.code = args.code or obj["report"]["code"]
            args.task = args.task or obj["report"]["task"]
    report = harness.run(packet, args.code, args.task or "brief")
    if args.save:
        save(args.save, dict(packet=packet, report=report))
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(report["answer"])
        for c in report["claims"]:
            print(
                f"[{c['key']}] {c['provider']} · {ledger.stamp(report['code'], c['at'])} · {c['method']}"
            )
        print("ID", report["id"])
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (
        ValueError,
        TypeError,
        KeyError,
        OSError,
        IndexError,
        OverflowError,
        RecursionError,
    ) as exc:
        sys.exit(
            "研究输入或服务不可用 · "
            + (
                str(exc)
                if type(exc) is ValueError and not str(exc).isascii()
                else type(exc).__name__
            )
        )
