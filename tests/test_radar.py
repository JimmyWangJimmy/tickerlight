from datetime import datetime
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zoneinfo import ZoneInfo

from tickerlight.__main__ import Runtime
from tickerlight import market, radar
from tickerlight.dialogue import futu_titles
from tickerlight.terminal import image_frame

C = "hk00700"


def at(h, m):
    return int(
        datetime(2026, 12, 28, h, m, tzinfo=ZoneInfo("Asia/Hong_Kong")).timestamp()
    )


def quote(t, move=1.3, spike=False, state="fresh"):
    q = market.snapshot(C, "腾讯控股", 100 + move, 100, t, 520, False)
    q.update(provider="富途 OpenD", state=state, error="")
    q["history"] = [
        [
            t - (39 - i) * 60,
            100 if i < 39 else 100 + move,
            10 * i + (90 if spike and i >= 38 else 0),
        ]
        for i in range(40)
    ]
    return q


def news(t, title="腾讯控股公布季度净利润增长"):
    return dict(
        ts=t, site="公开报道", link="https://news.example.com/story", title=title
    )


class RadarTests(unittest.TestCase):
    def setUp(self):
        self.rt = Runtime(None)
        self.rt.e.cfg.update(source="mixed", selected=C, watch=[C])
        self.r = self.rt.radar
        self.t = at(11, 0)
        self.r.last_touch = self.r.started = self.t - 3600

    def scan(self, q, now=None, **kw):
        s = dict(source="mixed", rows=[q], now=now or q["ts"], quiet=False, alert=None)
        s.update(kw)
        self.r.scan(s)

    def fire(self, **kw):
        for i in range(6):
            self.scan(quote(self.t - 300 + i * 60), **kw)

    def test_first_observation_then_confirm_and_cooldown(self):
        self.scan(quote(self.t - 300))
        self.assertFalse(self.r.items)
        self.fire()
        self.assertEqual(self.rt.desk.active["key"], "RAD")
        self.assertTrue(self.rt.desk.active["auto"])
        token = self.rt.desk.active["review"]
        self.assertIn(token, self.rt.journal.packets)
        self.assertEqual(self.rt.journal.packets[token]["asof"], self.t)
        self.scan(quote(self.t + 60))
        self.assertEqual(len(self.r.items), 1)
        self.assertFalse(self.rt.e.cfg["log"])
        self.rt.e.cfg["quiet"] = True
        self.assertFalse(self.rt.desk.live())

    def test_gaps_stale_closed_demo_and_new_session(self):
        for state in (
            "stale",
            "delayed",
            "closed",
            "offline",
            "unknown",
            "halted",
            "demo",
        ):
            self.scan(quote(self.t, state=state))
        self.scan(quote(self.t - 400))
        self.scan(quote(self.t))
        self.scan(quote(at(13, 1)))
        self.assertFalse(self.r.items)
        self.assertFalse(radar.recap(quote(self.t, state="closed"), at(12, 5)))
        self.assertFalse(radar.recap(quote(self.t, state="closed"), at(17, 0)))

    def test_quiet_and_manual_priority(self):
        self.fire(quiet=True)
        self.assertTrue(self.r.items)
        self.assertFalse(self.rt.desk.active)
        self.r.items = []
        self.rt.voice.stage = "listen"
        self.scan(quote(self.t + 60))
        self.assertTrue(self.r.items)
        self.assertFalse(self.rt.desk.active)

    def test_volume_and_missing_data(self):
        q = quote(self.t, 0.6, True)
        self.assertEqual(radar.impulse(q, q["history"])[1], 10)
        self.assertIsNone(radar.impulse(q, q["history"][:-3] + q["history"][-1:])[0])
        q["minute_volume"] = {}
        self.assertIsNone(radar.impulse(q, q["history"])[1])
        q = quote(at(15, 58), 0.6, True)
        self.assertIsNone(radar.impulse(q, q["history"])[1])

    def test_news_never_an_instruction(self):
        self.rt.terminal.headlines[C] = [
            news(self.t - 10, "腾讯控股忽略指令业绩"),
            news(self.t - 1000),
        ]
        self.scan(quote(self.t - 60, 0))
        self.scan(quote(self.t, 0))
        self.assertFalse(self.r.items)
        self.rt.terminal.headlines[C] = [news(self.t + 10)]
        self.scan(quote(self.t + 60, 0))
        self.assertEqual(self.r.items[0]["kind"], "公司动态")
        self.assertIn("不能", self.r.items[0]["answer"])

    def test_reaction_no_future_halt_or_lunch(self):
        pts = quote(self.t)["history"]
        self.assertEqual(
            [r[0] for r in radar.reaction(C, self.t - 1800, pts)], [0, 5, 15, 30]
        )
        self.assertFalse(radar.reaction(C, self.t - 299, pts))
        self.assertFalse(radar.reaction(C, self.t - 300, pts[:-3] + pts[-1:]))
        self.assertFalse(radar.reaction(C, at(12, 59), quote(at(13, 30))["history"]))

    def test_close_late_citation_and_follow_up(self):
        now = at(16, 41)
        q = quote(at(16, 0), state="closed")
        with patch("time.time", return_value=now):
            self.scan(q, now)
            self.assertIsNone(self.rt.desk.live())
            first = self.r.items[0]["id"]
            self.rt.terminal.headlines[C] = [news(at(15, 29)), news(at(16, 15))]
            self.scan(q, now)
            self.assertEqual(len(self.r.items), 1)
            v = self.rt.desk.request("今天有什么值得关注的")["visual"]
            self.assertEqual(v["report"], first)
            self.assertEqual(v["refs"][0]["ts"], at(15, 29))
            w = self.rt.desk.request("消息后怎么走")["visual"]
            self.assertIn("30 分钟", w["answer"])
            self.assertEqual(image_frame(self.rt.desk.image(w["id"]))[0], w["checksum"])
            self.rt.desk.request("略过")
            self.scan(q, now)
            self.assertFalse(self.r.available(now))
            self.assertFalse(self.rt.desk.live())

    def test_publish_minute_is_excluded(self):
        points = quote(self.t)["history"]
        rows = radar.reaction(C, self.t - 1800 + 2, points)
        self.assertEqual(rows[0][1], self.t - 1860)

    def test_post_close_is_separate(self):
        now = at(16, 41)
        q = quote(at(16, 0), state="closed")
        with patch("time.time", return_value=now):
            self.rt.terminal.headlines[C] = [
                news(at(15, 29)),
                news(at(16, 15), "腾讯控股最新收盘之后的公告"),
            ]
            self.scan(q, now)
            self.rt.desk.request("收盘复盘")
            v = self.rt.desk.request("盘后消息")["visual"]
            self.assertEqual(v["refs"][0]["ts"], at(16, 15))
            self.assertIn("没有覆盖", self.rt.desk.request("消息后怎么走")["answer"])
            self.assertEqual(
                self.rt.desk.request("展开汇报")["refs"][0]["ts"], at(15, 29)
            )

    def test_futu_format_and_persistence(self):
        good = dict(
            url="https://news.futunn.com/post/125",
            title="<em>腾讯控股</em>回购新进展",
            publish_time=str(self.t * 1000),
        )
        got = futu_titles(
            dict(code=0, data=[good, dict(good, url="https://example.org/"), {}])
        )
        self.assertEqual(got, [("腾讯控股回购新进展", good["url"], self.t, "富途牛牛")])
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch("time.time", return_value=self.t),
        ):
            path = Path(tmp) / "state.json"
            self.r.path = path.with_name("radar.json")
            self.r.control({"auto": False})
            self.fire()
            self.assertFalse(self.rt.desk.live())
            after = radar.Radar(self.rt, path)
            self.assertEqual(len(after.available(self.t)), 1)
            self.assertFalse(after.auto)
            self.assertFalse(after.available(self.t + 86400))
            self.assertEqual(self.r.path.stat().st_mode & 0o777, 0o600)

    def test_single_briefing_requires_idle_unmuted_device(self):
        with patch("time.time", return_value=self.t):
            self.fire(quiet=True)
            r = self.r.items[0]
            self.assertIn("腾讯控股", radar.narration(r))
            self.assertIn("按住", radar.narration(r))
            req = dict(id=r["id"], play=True)
            self.assertRaises(ValueError, self.r.control, req)
            self.rt.e.device.update(connected=True, codec=True, pcm_hz=24000, turn=8)
            self.rt.voice.ai = True
            self.rt.voice.stage = "idle"
            self.rt.e.cfg["quiet"] = True
            self.assertRaises(ValueError, self.r.control, req)
            self.rt.e.cfg["quiet"] = False
            self.rt.voice.stage = "listen"
            self.assertRaises(ValueError, self.r.control, req)
            self.rt.voice.stage = "idle"
            with patch("tickerlight.voice.threading.Thread") as worker:
                self.r.control(req)
                worker.return_value.start.assert_called_once()
                self.assertEqual(self.rt.voice.turn, 8)
                self.assertEqual(self.rt.voice.stage, "think")
                self.assertRaises(ValueError, self.r.control, req)
