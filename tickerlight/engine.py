"""Deterministic rule engine. Callers serialize access; network work lives outside."""

import copy
import json
import math
import os
import secrets
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from . import feeds, market

CN = ZoneInfo("Asia/Shanghai")
LABEL = {
    "demo": "演示回放",
    "fresh": "近期快照",
    "halted": "停牌",
    "unknown": "交易状态未知",
    "closed": "休市",
    "delayed": "延迟行情",
    "stale": "数据过期",
    "offline": "离线",
}
DEFAULT = dict(
    watch=list(market.CATALOG)[:5],
    selected="usNVDA",
    source="demo",
    brightness=52,
    invert=False,
    quiet=False,
    delayed=False,
    voice=False,
    notify=False,
    rules=[],
    log=[],
)
VALID = ("fresh", "delayed", "demo")


def check(condition, message="参数无效"):
    if not condition:
        raise ValueError(message)


def uid():
    return secrets.token_hex(6)


def stamp(ts):
    return datetime.fromtimestamp(ts, CN).strftime("%m-%d %H:%M")


def validate_rule(raw, watch, now):
    kind = raw.get("kind")
    r = dict(id=uid(), kind=kind, enabled=True)
    if kind == "price":
        c, field, side = raw["code"], raw["field"], raw["side"]
        val = float(raw["value"])
        check(
            c in watch
            and field in ("last", "change", "move")
            and side in ("up", "down")
        )
        check(
            math.isfinite(val) and -100 <= val <= 1e7 and (field != "last" or val > 0)
        )
        dwell = int(raw.get("dwell", 0))
        check(dwell in (0, 1, 3, 5, 10))
        r.update(code=c, field=field, side=side, value=val, dwell=dwell)
    elif kind == "event":
        title, ts, lead = str(raw["title"]).strip(), int(raw["at"]), int(raw["lead"])
        check(
            0 < len(title) <= 64
            and now < ts < now + 10 * 366 * 86400
            and 0 <= lead <= 43200,
            "请输入未来十年内的时间、标题和 0–43200 分钟提前量",
        )
        r.update(title=title, at=ts, lead=lead)
    elif kind == "news":
        url, keyword = str(raw["url"]).strip(), str(raw["keyword"]).strip()
        feeds.check_url(url)
        check(0 < len(keyword) <= 40, "请设置标题关键词")
        r.update(url=url, keyword=keyword)
    else:
        raise ValueError("未知提醒类型")
    return r


def rule_name(r):
    if r["kind"] == "event":
        return r["title"] + " · " + stamp(r["at"]) + " 北京时间"
    if r["kind"] == "news":
        return "标题含「" + r["keyword"] + "」 · " + urlsplit(r["url"]).hostname
    field = {"last": "股价", "change": "较昨收涨跌幅", "move": "5 分钟涨跌幅"}[
        r["field"]
    ]
    return (
        field
        + ("上穿 " if r["side"] == "up" else "下穿 ")
        + f"{r['value']:g}"
        + ("" if r["field"] == "last" else "%")
        + (f" 持续 {r['dwell']} 分钟" if r.get("dwell") else "")
    )


class Engine:
    def __init__(self, path=None):
        self.path = Path(path) if path else None
        self.cfg = copy.deepcopy(DEFAULT)
        if self.path and self.path.exists():
            self.cfg.update(json.loads(self.path.read_text()))
        self.quotes = {}
        self.prev = {}
        self.alerts = []
        self.feeds = {}
        self.cursor = 83
        self.paused = False
        self.detail = None
        self.message = ""
        self.errors = {}
        self.device = {"connected": False, "status": "仅预览", "frames": 0, "errors": 0}
        self.on_notice = lambda item: None
        if self.cfg["source"] == "demo":
            self.replay(time.time())

    def save(self):
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            tmp = self.path.with_suffix(".tmp")
            with tmp.open("w") as f:
                os.fchmod(f.fileno(), 0o600)
                json.dump(self.cfg, f, ensure_ascii=False)
            os.replace(tmp, self.path)

    def notice(self, kind, title, body, now, source, code="", link="", published=0):
        item = dict(
            id=uid(),
            kind=kind,
            title=title,
            body=body,
            ts=int(now),
            source=source,
            code=code,
            link=link,
            published=published,
        )
        self.cfg["log"] = [item, *self.cfg["log"][:99]]
        self.alerts.append((now + 12, item))
        self.alerts = self.alerts[-10:]
        self.save()
        if not self.cfg["quiet"]:
            self.on_notice(item)
        return item

    def active(self, now):
        self.alerts = [
            (end, a)
            for end, a in self.alerts
            if now < end
            and (a["kind"] != "price" or self.state(a["code"], now) in VALID)
        ]
        return self.alerts[-1][1] if self.alerts else None

    def source(self, code):
        return market.PROVIDERS[market.provider(self.cfg["source"], code)]

    def state(self, code, now):
        return market.status(self.quotes.get(code), now, self.cfg["delayed"])

    def replay(self, now):
        self.accept({c: market.replay(c, self.cursor) for c in self.cfg["watch"]}, now)

    def step(self, now):
        if self.cursor == 114:
            self.cursor = 47
            self.prev.clear()
            self.alerts = [(t, a) for t, a in self.alerts if a["kind"] != "price"]
        else:
            self.cursor += 1
        self.replay(now)

    def accept(self, batch, now):
        self.quotes = batch
        for q in batch.values():
            q.update(market.metrics(q))
        for r in self.cfg["rules"]:
            if not r["enabled"] or r["kind"] != "price":
                continue
            rid, c = r["id"], r["code"]
            q = batch.get(c)
            state = self.state(c, now)
            if state not in VALID or q[r["field"]] is None:
                self.prev.pop(rid, None)
                continue
            ts, val, threshold = q["ts"], q[r["field"]], r["value"]
            old = self.prev.get(rid)
            self.prev[rid] = (ts, val, now)
            if not old:
                continue
            if ts <= old[0]:
                self.prev[rid] = old if ts == old[0] else (ts, val, now)
                continue
            if ts - old[0] > 120 or now - old[2] > 125 or now < old[2]:
                continue
            if not q["demo"] and market.session(
                c, market.local(c, ts)
            ) != market.session(c, market.local(c, old[0])):
                continue
            crossed = (
                old[1] < threshold <= val
                if r["side"] == "up"
                else old[1] > threshold >= val
            )
            dwell = r.get("dwell", 0)
            if dwell:
                beyond = val >= threshold if r["side"] == "up" else val <= threshold
                pending = (
                    (ts, old[1])
                    if crossed
                    else (old[3] if len(old) > 3 and beyond else None)
                )
                if not pending:
                    continue
                if ts - pending[0] < 60 * dwell:
                    self.prev[rid] = (ts, val, now, pending)
                    continue
                crossed = True
                old = (old[0], pending[1], old[2])
            if crossed and now - r.get("last_fire", -1000) >= 90:
                r["last_fire"] = now
                unit = "%" if r["field"] != "last" else ""
                body = f"{rule_name(r)}，从 {old[1]:.2f}{unit} 到 {val:.2f}{unit}。"
                body += market.local(c, ts).strftime("%m-%d %H:%M:%S %Z")
                if state == "delayed":
                    body += f" · 延迟约 {round((now - ts) / 60)} 分钟"
                self.notice(
                    "price",
                    q["name"] + " · 价格异动",
                    body,
                    now,
                    self.source(c) + (" · 延迟" if state == "delayed" else ""),
                    c,
                    published=ts,
                )

    def tick(self, now):
        for r in self.cfg["rules"]:
            if r["kind"] != "event" or not r["enabled"] or r.get("fired"):
                continue
            if now >= r["at"] - r["lead"] * 60:
                r["fired"] = True
                if now <= r["at"] + 60:
                    self.notice(
                        "event",
                        r["title"],
                        stamp(r["at"]) + f" 北京时间，设置提前 {r['lead']} 分钟。",
                        now,
                        "自定义日程",
                    )
                else:
                    r["missed"] = True
                    self.save()

    def ingest_news(self, rid, articles, now):
        r = next(
            (r for r in self.cfg["rules"] if r["id"] == rid and r["enabled"]), None
        )
        if not r:
            return
        self.feeds[rid] = {"ts": now, "ok": articles is not None}
        if articles is None:
            return
        old = r.get("seen")
        r["seen"] = list(dict.fromkeys([*articles, *(old or [])]))[:400]
        if old is not None:
            for key, (title, link, published) in sorted(
                articles.items(), key=lambda it: it[1][2]
            ):
                if (
                    key not in old
                    and r["keyword"].casefold() in title.casefold()
                    and 0 <= now - published < 3600
                ):
                    self.notice(
                        "news",
                        title,
                        "匹配" + rule_name(r),
                        now,
                        urlsplit(r["url"]).hostname,
                        link=link,
                        published=published,
                    )
        self.save()

    def configure(self, op, data, now):
        cfg = self.cfg
        if op == "settings":
            for key, val in data.items():
                if key == "brightness":
                    check(type(val) is int and 5 <= val <= 100)
                else:
                    check(
                        key in ("invert", "quiet", "voice", "notify", "delayed")
                        and type(val) is bool
                    )
            previous_delayed = cfg["delayed"]
            cfg.update(data)
            if "delayed" in data and data["delayed"] != previous_delayed:
                self.prev.clear()
        elif op in ("select", "add", "remove"):
            c = market.symbol(data["code"])
            if op == "remove":
                check(c in cfg["watch"] and len(cfg["watch"]) > 1, "至少保留一只自选")
                check(
                    not any(r.get("code") == c for r in cfg["rules"]),
                    "请先删除该标的的提醒",
                )
                cfg["watch"].remove(c)
                self.quotes.pop(c, None)
                if cfg["selected"] == c:
                    cfg["selected"] = cfg["watch"][0]
            else:
                if c not in cfg["watch"]:
                    check(op == "add" and len(cfg["watch"]) < 16, "最多 16 只自选")
                    cfg["watch"].append(c)
                cfg["selected"] = c
                if cfg["source"] == "demo":
                    self.replay(now)
        elif op == "source":
            check(data["value"] in market.PROVIDERS)
            cfg["source"] = data["value"]
            self.prev.clear()
            self.quotes.clear()
            self.errors.clear()
            self.message = ""
            self.detail = None
            self.alerts = [(t, a) for t, a in self.alerts if a["kind"] != "price"]
            for r in cfg["rules"]:
                r.pop("last_fire", None)
            if cfg["source"] == "demo":
                self.replay(now)
        elif op in ("pause", "step", "reset"):
            check(cfg["source"] == "demo")
            if op == "pause":
                self.paused = not self.paused
            elif op == "step":
                self.step(now)
            else:
                self.cursor = 47
                self.alerts = [(t, a) for t, a in self.alerts if a["kind"] != "price"]
                self.prev.clear()
                self.replay(now)
        elif op == "rule":
            rule = validate_rule(data, cfg["watch"], now)
            if data.get("id"):
                old = self.find(data["id"])
                rule["enabled"] = old["enabled"]
                self.feeds.pop(old["id"], None)
                cfg["rules"].remove(old)
                self.prev.pop(old["id"], None)
            else:
                check(len(cfg["rules"]) < 32, "最多 32 条提醒")
            cfg["rules"].insert(0, rule)
            # Seed from the current quote, never trigger on the first observation.
            if rule["kind"] == "price":
                self.accept(self.quotes, now)
        elif op in ("toggle", "delete"):
            rule = self.find(data["id"])
            self.prev.pop(rule["id"], None)
            self.feeds.pop(rule["id"], None)
            if op == "toggle":
                rule["enabled"] = not rule["enabled"]
                if rule["enabled"] and rule["kind"] == "price":
                    self.accept(self.quotes, now)
                rule.pop("seen", None)
            else:
                cfg["rules"].remove(rule)
        elif op == "test":
            self.notice(
                "test", "测试提醒", "这是一条手动测试，12 秒后恢复。", now, "模拟测试"
            )
        elif op == "dismiss":
            self.alerts.clear()
        else:
            raise ValueError("未知操作")
        self.save()

    def find(self, rid):
        for r in self.cfg["rules"]:
            if r["id"] == rid:
                return r
        raise ValueError("提醒不存在，请刷新")

    def light(self, now):
        c = self.cfg["selected"]
        q = self.quotes.get(c)
        state = self.state(c, now)
        alert = self.active(now)
        mode, rgb, period, text = 1, [124, 182, 245], 4200, LABEL[state]
        gain = self.cfg["brightness"] * 0.52
        if self.cfg["quiet"]:
            mode, text = 0, "免打扰"
        elif alert:
            rgb, mode, period, text = [255, 180, 54], 2, 1300, alert["title"]
        elif state in VALID:
            up = q["change"] > 0
            rgb = [253, 91, 100] if up != self.cfg["invert"] else [36, 224, 166]
            if abs(q["change"]) < 0.01:
                rgb = [127, 170, 220]
            period = int(max(2200, 5200 - min(2, q["volatility"] or 0) * 1500))
            gain *= min(
                1,
                0.48
                + min(5, abs(q["change"])) * 0.07
                + min(3, q["activity"] or 0) * 0.06,
            )
            text = (
                q["name"]
                + (" · 延迟" if state == "delayed" else "")
                + f" {q['change']:+.2f}%"
            )
        else:
            # The firmware trough is 8% and channels round to integers.
            # Leave enough dynamic range for a visible idle breath.
            gain *= 0.90
        peak = [round(v * gain / 255) if mode else 0 for v in rgb]
        return dict(rgb=rgb, peak=peak, mode=mode, period=period, text=text)

    def view(self, now):
        rows = []
        for code in self.cfg["watch"]:
            q = self.quotes.get(code, {})
            rows.append(
                dict(
                    {
                        "code": code,
                        "name": market.CATALOG.get(code, (code[2:],))[0],
                        "history": [],
                    },
                    **q,
                    state=self.state(code, now),
                    zone=market.ZONES[code[:2]],
                    provider=self.source(code),
                    error=self.errors.get(code, ""),
                )
            )
        rules = [
            {
                **{k: v for k, v in r.items() if k != "seen"},
                "name": rule_name(r),
                "feed": self.feeds.get(r["id"]),
            }
            for r in self.cfg["rules"]
        ]
        return copy.deepcopy(
            dict(
                **{k: v for k, v in self.cfg.items() if k != "rules"},
                rules=rules,
                rows=rows,
                now=now,
                paused=self.paused,
                alert=self.active(now),
                light=self.light(now),
                device=self.device,
                message=self.message,
                detail=self.detail,
            )
        )
