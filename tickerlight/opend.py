"""Read-only OpenD snapshot worker. No subscriptions, trades or history quota."""

import json
import socket
import subprocess
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

from . import market

HOST = "127.0.0.1"
PORT = 11111
CONNECT = "请启动并登录本机 OpenD，检查 127.0.0.1:11111"
SDK = "请安装 OpenD 可选依赖 requirements-opend.txt"
TIMEOUT = "OpenD 查询超时，请检查行情连接"
DENIED = "缺少该市场或标的的行情权限"
INVALID = "无法获取快照，请检查代码或行情权限"


def futu_code(code):
    c = market.symbol(code)
    return c[:2].upper() + "." + c[2:]


def explain(error):
    text = str(error).lower()
    for tokens, message in (
        (("权限", "權限", "permission", "authority", "privilege"), DENIED),
        (("超时", "timeout", "time out"), TIMEOUT),
        (("频繁", "限频", "frequency"), "OpenD 请求过于频繁，等待下一轮"),
        (("登录", "login", "connect", "连接"), CONNECT),
    ):
        if any(t in text for t in tokens):
            return message
    return INVALID


def decode(row, state):
    code = market.symbol(row["code"])
    dt = datetime.fromisoformat(row["update_time"])
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=ZoneInfo(market.ZONES[code[:2]]))
    name = market.CATALOG.get(code, (str(row.get("name") or code[2:]),))[0]
    q = market.snapshot(
        code,
        name,
        float(row["last_price"]),
        float(row["prev_close_price"]),
        dt.timestamp(),
        int(row["volume"]),
    )
    try:
        start, low, high = (
            float(row[k]) for k in ("open_price", "low_price", "high_price")
        )
        if 0 < low <= min(start, q["last"]) <= max(start, q["last"]) <= high < 1e12:
            q.update(open=start, low=low, high=high)
    except (TypeError, ValueError, KeyError, OverflowError):
        pass
    pe = row.get("pe_ttm_ratio")
    if type(pe) in (float, int) and 0 < pe < 100000:
        q["pe"] = pe
    if row.get("suspension") or row.get("sec_status") == "SUSPENDED":
        q["blocked"] = "halted"
    elif (
        not state
        or state == "NONE"
        or row.get("sec_status") != "NORMAL"
        or row.get("suspension") is not False
    ):
        q["blocked"] = "unknown"
    elif state not in ("MORNING", "AFTERNOON"):
        q["blocked"] = "closed"
    return q


def query(ctx, codes):
    groups = {}
    for code in codes:
        groups.setdefault(code[:2], []).append(futu_code(code))
    quotes, errors, states = {}, {}, {}
    for group in groups.values():
        try:
            ret, info = ctx.get_market_state(group)
            if not ret:
                states.update(
                    {s["code"]: s["market_state"] for s in info.to_dict("records")}
                )
        except Exception:
            pass
        pending = [group]
        while pending:
            items = pending.pop()
            try:
                ret, data = ctx.get_market_snapshot(items)
            except Exception:
                ret, data = -1, CONNECT
            if ret:
                reason = explain(data)
                if len(items) > 1 and reason in (DENIED, INVALID):
                    pending.extend([[item] for item in items])
                else:
                    errors.update({market.symbol(item): reason for item in items})
                continue
            for row in data.to_dict("records"):
                if row.get("code") not in items:
                    continue
                try:
                    q = decode(row, states.get(row["code"]))
                    quotes[q["code"]] = q
                except (KeyError, ValueError, TypeError, OverflowError, OSError):
                    continue
    for c in codes:
        if c not in quotes:
            errors.setdefault(c, INVALID)
    return quotes, errors


def failed(codes, reason):
    return {}, dict.fromkeys(codes, reason)


def worker(codes):
    try:
        import futu
    except ImportError:
        return failed(codes, SDK)
    try:
        with socket.create_connection((HOST, PORT), timeout=1):
            pass
        ctx = futu.OpenQuoteContext(host=HOST, port=PORT)
        try:
            return query(ctx, codes)
        finally:
            ctx.close()
    except Exception:
        return failed(codes, CONNECT)


def read(codes, python=sys.executable, timeout=55):
    # The SDK may retry connections indefinitely. Bound it outside the HTTP process.
    try:
        result = subprocess.run(
            [python, "-m", "tickerlight.opend"],
            input=json.dumps(codes),
            capture_output=True,
            text=True,
            timeout=timeout,
            check=True,
        )
        for line in reversed(result.stdout.splitlines()):
            if line.startswith("TL_QUOTES "):
                return json.loads(line[10:])
    except subprocess.TimeoutExpired:
        return failed(codes, TIMEOUT)
    except (ValueError, OSError, subprocess.CalledProcessError):
        pass
    return failed(codes, SDK)


if __name__ == "__main__":
    symbols = [market.symbol(c) for c in json.load(sys.stdin)[:16]]
    print("TL_QUOTES " + json.dumps(worker(symbols), allow_nan=False), flush=True)
