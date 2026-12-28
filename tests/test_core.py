import ipaddress
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from defusedxml.common import DefusedXmlException

from tickerlight import assistant, feeds
from tickerlight import market as m
from tickerlight.__main__ import Runtime
from tickerlight.device import Board
from tickerlight.engine import Engine


def at(raw):
    return datetime.fromisoformat(raw).timestamp()


T = at("2025-06-03T10:00:00+08:00")


class Rules(unittest.TestCase):
    def setUp(self):
        self.e = Engine()
        self.e.configure("source", {"value": "tencent"}, T)
        self.code = "sh600519"
        self.e.configure("select", {"code": self.code}, T)

    def price(self, value=100, field="last", side="up"):
        self.e.configure(
            "rule",
            dict(code=self.code, kind="price", field=field, side=side, value=value),
            T,
        )

    def send(self, price, sec=0, age=0):
        ts = T + sec
        self.e.accept(
            {self.code: m.snapshot(self.code, "示例", price, 100, ts - age, 2)}, ts
        )

    def test_closed_breath_and_selection(self):
        self.send(100)
        now = T + 7 * 3600
        light = self.e.light(now)
        self.assertEqual(light["mode"], 1)
        self.assertEqual(light["peak"], [12, 17, 23])
        self.assertEqual(light["period"], 4200)
        reply = assistant.answer(self.e, "当前跟踪的是哪只股票，行情状态如何", now)
        self.assertIn("SH.600519", reply)
        self.assertIn("休市", reply)
        self.e.configure("settings", dict(quiet=True), now)
        self.assertEqual(self.e.light(now)["peak"], [0, 0, 0])

    def test_cross_recovery_cooldown(self):
        self.price()
        self.send(101)
        self.assertIsNone(self.e.active(T))
        self.send(98, 20)
        self.send(100, 40)
        self.assertEqual(self.e.light(T + 41)["mode"], 2)
        self.assertIn("上穿", assistant.why(self.e, T + 41))
        self.assertEqual(self.e.light(T + 52)["mode"], 1)
        self.send(99, 60)
        self.send(102, 80)
        self.assertEqual(len(self.e.cfg["log"]), 1)
        self.send(98, 120)
        self.send(102, 140)
        self.assertEqual(len(self.e.cfg["log"]), 2)

    def test_stale_offline_duplicate_gap(self):
        self.price()
        self.send(99)
        self.send(101)
        self.send(101, 30, 230)
        self.assertEqual(self.e.state(self.code, T + 30), "stale")
        self.send(103, 40)
        self.send(90, 60)
        self.e.accept({}, T + 70)
        self.send(105, 80)
        self.send(95, 100)
        self.send(102, 300)
        self.assertFalse(self.e.cfg["log"])

    def test_negative_and_mute(self):
        self.price(-2, "change", "down")
        self.e.configure("settings", {"quiet": True}, T)
        self.send(99)
        self.send(97, 30)
        self.assertEqual(self.e.light(T + 30)["mode"], 0)
        self.assertEqual(len(self.e.cfg["log"]), 1)

    def test_edit_delete(self):
        self.price()
        r = self.e.cfg["rules"][0]
        self.e.configure("toggle", {"id": r["id"]}, T)
        self.e.configure("rule", dict(r, value=101), T)
        new = self.e.cfg["rules"][0]
        self.assertFalse(new["enabled"])
        self.assertEqual(new["value"], 101)
        self.e.configure("delete", {"id": new["id"]}, T)
        self.assertFalse(self.e.cfg["rules"])

    def test_schedule_once_and_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "state.json"
            one = Engine(path)
            one.configure(
                "rule", dict(kind="event", title="电话会", at=T + 600, lead=5), T
            )
            two = Engine(path)
            two.tick(T + 299)
            self.assertFalse(two.cfg["log"])
            self.assertIn("电话会", assistant.answer(two, "接下来有什么事件", T))
            two.tick(T + 300)
            self.assertEqual(two.active(T + 300)["kind"], "event")
            three = Engine(path)
            three.tick(T + 301)
            self.assertIsNone(three.active(T + 301))
            self.assertEqual(len(three.cfg["log"]), 1)

    def test_demo_and_price_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "config.json"
            self.e.path = path
            self.price()
            self.send(91)
            self.e = Engine(path)
            self.send(101, 20)
            self.assertFalse(self.e.cfg["log"])
            self.e.configure("source", {"value": "demo"}, T + 21)
            self.assertIn("演示", assistant.why(self.e, T + 22))

    def test_news_baseline_repeat_and_source(self):
        self.e.configure(
            "rule", dict(kind="news", url="https://example.org/feed", keyword="rate"), T
        )
        rid = self.e.cfg["rules"][0]["id"]
        feed = {"old": ("rate", "https://example.org/a", T)}
        self.e.ingest_news(rid, feed, T)
        self.assertFalse(self.e.cfg["log"])
        feed.update(
            new=("RATE update", "https://example.org/b", T + 60),
            stale=("rate", "https://example.org/c", T - 5000),
        )
        self.e.ingest_news(rid, feed, T + 61)
        self.e.ingest_news(rid, feed, T + 62)
        self.assertEqual(len(self.e.cfg["log"]), 1)
        self.assertEqual(self.e.active(T + 62)["link"], "https://example.org/b")

    def test_simulated_explain_and_quiet(self):
        r = Runtime(None)
        r.key("why")
        self.assertIn("演示", r.e.detail["text"])
        r.key("quiet")
        self.assertEqual(r.e.light(T)["mode"], 0)
        self.assertIn("自选", assistant.answer(r.e, "XYZ股价多少", T))

    def test_unavailable(self):
        self.assertIn("暂无报价", assistant.answer(self.e, "贵州茅台股价多少", T))
        self.assertRaises(
            ValueError, self.e.configure, "add", dict(code="bad&input"), T
        )
        self.assertRaises(
            ValueError, self.e.configure, "settings", dict(brightness=101), T
        )


class Ingestion(unittest.TestCase):
    def test_market_clocks(self):
        hk = m.snapshot("hk00700", "示例", 200, 203, T - 900, 20)
        self.assertEqual(m.status(hk, T), "stale")
        self.assertEqual(m.status(hk, T, True), "delayed")
        self.assertEqual(m.status(hk, T + 301, True), "stale")
        self.assertEqual(m.status(hk, T + 7200, True), "closed")
        self.assertEqual(m.local("usAAPL", T).strftime("%z"), "-0400")
        self.assertEqual(
            m.local("usAAPL", at("2025-12-01T10:00-05:00")).strftime("%z"), "-0500"
        )

    def test_wire(self):
        for c, tm in [
            ("usNVDA", "2025-06-03 10:00:00"),
            ("hk00700", "2025/06/03 10:00:00"),
            ("sh600519", "20250603100000"),
            ("sz300750", "20250603100000"),
        ]:
            parts = (
                ["1", "示例", c[2:], "110", "100", "100", "500"] + [""] * 23 + [tm, ""]
            )
            q = m.decode(
                ("v_" + c + '="' + "~".join(parts) + '";').encode("gb18030"), [c]
            )[c]
            self.assertEqual(q["change"], 10)
            self.assertEqual(m.local(c, q["ts"]).hour, 10)
        self.assertFalse(m.decode(b'v_usA="bad";', ["usA"]))

    def test_feed_limits(self):
        for url in [
            "file:///tmp/x",
            "http://host/feed",
            "https://127.0.0.1/",
            "https://[::1]",
            "https://localhost/",
            "https://a:b@example.org/",
        ]:
            self.assertRaises(ValueError, feeds.check_url, url)
        for ip in ["169.254.169.254", "::1", "127.1.1.1", "192.168.1.2", "100.64.0.1"]:
            self.assertFalse(feeds.public(ipaddress.ip_address(ip)))
        with patch(
            "socket.getaddrinfo",
            return_value=[(None, None, None, None, ("10.0.0.1", 443))],
        ):
            self.assertRaises(ValueError, feeds.read, "https://example.org")
        self.assertRaises(DefusedXmlException, feeds.parse, b"<!DOCTYPE foo><rss/>", T)
        self.assertRaises(ValueError, feeds.parse, b"x" * (feeds.LIMIT + 1), T)

    def test_rss_atom(self):
        rss = b"<rss><channel><item><title>News</title><link>https://example.org/a</link><pubDate>Tue, 03 Jun 2025 02:00:00 GMT</pubDate></item></channel></rss>"
        atom = b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>News</title><link href="https://example.org/a"/><updated>2025-06-03T02:00:00Z</updated></entry></feed>'
        self.assertEqual(feeds.parse(rss, T), feeds.parse(atom, T))
        self.assertEqual(len(feeds.parse(atom, T)), 1)

    def test_serial_dedupe_and_ack(self):
        class Port:
            def write(self, data):
                self.data = data

            incoming = iter(
                [b"TL1 KEY 1 why\n", b"TL1 KEY 1 why\n", b"TL1 OK 0\n", b"TL1 OK 1\n"]
            )

            def read_until(self, size):
                return next(self.incoming)

        b = Board(Port())
        self.assertEqual(b.send(dict(peak=[3, 4, 5], period=3000, mode=1)), ["why"])
        self.assertEqual(b.port.data, b"TL1 S 1 3 4 5 3000 1\n")
