import base64
import tempfile
import time
import unittest
import zlib
from pathlib import Path
from unittest.mock import Mock, patch

from tickerlight import terminal as t, research, market, intraday
from tickerlight.__main__ import Runtime
from tickerlight.device import Board
from tickerlight.dialogue import Dialogue


class TerminalTests(unittest.TestCase):
    def setUp(self):
        self.rt = Runtime(None)
        self.e = self.rt.e
        self.terminal = self.rt.terminal

    def test_all_pages_and_frame_transport(self):
        s, o, pages = self.terminal.snapshot()
        self.assertEqual(len(pages), 17)
        for page in pages.values():
            data = t.paint(tuple(page.ops))
            self.assertTrue(page.note)
            self.assertTrue(data.startswith(b"\x89PNG"))
        checksum, chunks = t.image_frame(data)
        decoded = b"".join(map(base64.b64decode, chunks))
        self.assertEqual(len(decoded), 240 * 135)
        self.assertEqual(zlib.adler32(decoded), checksum)
        board = Board(Mock())
        board.info = {"bitmap": 1}
        board.request = Mock(side_effect=[[str(checksum), str(i)] for i in range(18)])
        board.bitmap((checksum, chunks))
        board.bitmap((checksum, chunks))
        self.assertEqual(board.request.call_count, 18)

    def test_quote_guide_and_gap(self):
        chart = t.Scene("QTE")
        chart.quote(
            {"last": 106, "prev": 100, "change": 6}, [(0, 100), (600, 106)], t.U
        )
        labels = [op[3] for op in chart.ops if op[0] == "t"]
        for text in ("昨收", "100.00", "+6.00", "+6.00%"):
            self.assertIn(text, labels)
        self.assertFalse(any(op[0] == "l" and op[5] == t.U for op in chart.ops))

    def test_minute_backfill_is_display_only(self):
        code = "sh600519"
        self.e.configure("source", {"value": "mixed"}, time.time())
        now = (
            market.local(code, time.time())
            .replace(year=2026, month=6, day=22, hour=9, minute=32, second=5)
            .timestamp()
        )
        q = market.snapshot(code, "样本", 110, 100, now, 130)
        q["history"].insert(0, [now - 120, 100, 30])
        self.e.quotes[code] = q
        self.e.cfg["selected"] = code
        self.terminal.intraday["opend", code] = ("1分K", [[now - 60, 999, 200]])
        self.terminal.intraday["tencent", code] = (
            "分时",
            [
                [now - 86400, 999, 300],
                [now - 125, 99, 10],
                [now - 65, 105, 100],
                [now - 5, 108, 120],
                [now + 55, 999, 140],
            ],
        )
        s, _, pages = self.terminal.snapshot()
        r = next(x for x in s["rows"] if x["code"] == code)
        self.assertEqual([x[1] for x in r["history"]], [99, 105, 110])
        self.assertEqual(list(r["minute_volume"].values()), [90, 20])
        self.assertEqual(r["missing"], 0)
        self.assertIn("3 个", pages["DD"].note)
        # The desktop plot must use the same enriched series, but not
        # guess a volume for the first point or across missing minutes.
        view = self.terminal.view()
        self.assertEqual(
            [v[1:3] for v in view["graph"]], [[99, None], [105, 90], [110, 20]]
        )
        self.terminal.intraday["tencent", code][1].pop(2)
        gap = self.terminal.view()["graph"]
        self.assertEqual(gap[-1][3] - gap[0][3], 2)
        self.assertIsNone(gap[-1][2])
        self.assertEqual(len(q["history"]), 2)
        self.assertNotIn("minute_volume", q)
        self.assertFalse(self.e.alerts)
        self.assertFalse(self.e.prev)

    def test_chart_cache_survives_restart_outside_alert_history(self):
        code = "usNVDA"
        now = (
            market.local(code, time.time())
            .replace(hour=11, minute=5, second=0)
            .timestamp()
        )
        bars = [[now - 120, 99, 100], [now - 60, 111, 200]]
        quote = market.snapshot(code, "Test", 103, 100, now, 300)

        def read(*_):
            return {code: dict(quote)}, {}

        with (
            tempfile.TemporaryDirectory() as folder,
            patch("tickerlight.opend.read", read),
        ):
            path = Path(folder) / "state.json"
            for first in (True, False):
                rt = Runtime(path)
                rt.e.configure("source", {"value": "opend"}, now)
                if first:
                    rt.terminal.intraday["opend", code] = ("1分K", bars)
                rt.refresh()
                self.assertEqual(rt.terminal.intraday["opend", code], ("1分K", bars))
                self.assertEqual(len(rt.e.quotes[code]["history"]), 1)
                self.assertFalse(rt.e.alerts)
                self.assertEqual(rt.chart_path.stat().st_mode & 0o777, 0o600)
        for bad in (
            None,
            [],
            ["分时", bars[::-1]],
            ["分时", [[now + 60, 1, 1]]],
            ["分时", [[now - 86400, 1, 1]]],
        ):
            self.assertIsNone(intraday.restore(quote, bad))

    def test_desktop_bars_are_explicit_and_read_only(self):
        self.rt.hand.charts.get = load = Mock(return_value=None)
        code = self.e.cfg["selected"]
        args = {"code": code, "period": "week"}
        with self.assertRaises(ValueError):
            self.rt.action("bars", args)
        self.e.configure("source", {"value": "mixed"}, time.time())
        for bad in ({"code": "usOTHER"}, {"period": "month"}):
            with self.assertRaises(ValueError):
                self.rt.action("bars", {**args, **bad})
        load.assert_not_called()
        self.assertTrue(self.rt.action("bars", args)["pending"])
        load.assert_called_once_with(code)
        bars = [
            ["2026-06-22", 110, 102, 111, 100, 5],
            ["2026-06-23", 103, 110, 114, 101, 10],
        ]
        load.return_value = (bars, "前复权")
        self.assertEqual(
            self.rt.action("bars", args)["rows"],
            [["2026-06-23", 110, 110, 114, 100, 15]],
        )
        self.assertEqual(
            self.rt.action("bars", {**args, "period": "day"})["rows"], bars
        )
        self.assertFalse(self.e.quotes or self.e.alerts or self.e.prev)

    def test_open_d_close_and_lunch(self):
        code = "usQQQ"
        base = {"code": "US.QQQ", "close": 100, "volume": 180}
        bars = intraday.bars(
            code,
            [
                dict(base, time_key="2026-06-19 16:00:00"),
                dict(base, time_key="2026-06-22 15:59:00"),
                dict(base, time_key="2026-06-22 16:00:00", volume=120),
                dict(base, time_key="2026-06-22 16:01:00", is_blank=True),
            ],
        )
        self.assertEqual(len(bars), 2)
        self.assertFalse(intraday.coverage(code, bars, bars[-1][0]))
        q = market.snapshot(code, "QQQ", 100, 99, bars[-1][0] + 18000, 900)
        intraday.enrich(q, bars, "1分K")
        self.assertEqual(q["history"], bars)
        self.assertEqual(list(q["minute_volume"].values()), [120])
        self.assertGreater(q["missing"], 0)
        c = "hk00700"
        noon = int(
            market.local(c, time.time())
            .replace(year=2026, month=6, day=22, hour=12, minute=0, second=0)
            .timestamp()
        )
        axis = intraday.axis(
            c, [noon // 60 - 1, noon // 60, noon // 60 + 60, noon // 60 + 61]
        )
        self.assertEqual([i - axis[0] for i in axis], [0, 1, 4, 5])
        self.assertFalse(intraday.regular(c, market.local(c, noon + 60)))
        self.assertTrue(intraday.regular(c, market.local(c, noon)))

    def test_navigation(self):
        self.rt.voice.event(["PAGE", "1"])
        self.assertEqual(self.terminal.options()["page"], "MAP")
        self.rt.voice.event(["PAGE", "s"])
        self.assertEqual(self.terminal.options()["page"], "REL")
        self.rt.voice.event(["PAGE", "9"])
        old = self.e.cfg["selected"]
        self.rt.voice.event(["NAV", "1"])
        self.assertEqual(self.e.cfg["selected"], old)
        self.assertEqual(self.terminal.offset, 1)
        self.rt.voice.event(["PAGE", "0"])
        self.assertEqual(self.terminal.options()["page"], "QTE")
        self.assertRaises(ValueError, self.terminal.set, dict(page="invalid"))
        self.assertRaises(ValueError, self.terminal.set, dict(weight=200))

    def test_context_uses_screen(self):
        self.terminal.set(dict(page="RSK", weight=30, shock=-10))
        answer = Dialogue(self.rt, Mock()).answer("解释一下这一屏")
        self.assertIn("-3.00%", answer["answer"])
        self.assertIn("非实际持仓", answer["spoken"])

    def test_dwell(self):
        self.e.configure("source", dict(value="opend"), time.time())
        now = (
            market.local("hk00700", time.time())
            .replace(year=2026, month=6, day=22, hour=10, minute=0, second=0)
            .timestamp()
        )
        self.e.configure(
            "rule",
            dict(
                kind="price",
                field="last",
                value=100,
                side="up",
                code="hk00700",
                dwell=3,
            ),
            now,
        )

        def send(sec, price):
            self.e.accept(
                {
                    "hk00700": market.snapshot(
                        "hk00700", "样本", price, 99, now + sec, 50
                    )
                },
                now + sec,
            )

        for sec, price in [
            (0, 99),
            (60, 101),
            (120, 98),
            (180, 101),
            (400, 102),
            (460, 99),
            (520, 100),
            (580, 102),
            (640, 103),
        ]:
            send(sec, price)
        self.assertFalse(self.e.cfg["log"])
        send(700, 102)
        send(700, 102)
        send(760, 104)
        self.assertEqual(len(self.e.cfg["log"]), 1)
        self.assertEqual(self.e.cfg["log"][0]["published"], int(now) + 700)

    def test_reports_and_yield(self):
        a = research.reports(
            dict(
                report_list=[
                    dict(
                        period_text="2025/Q1",
                        date_time_str="2025-03-31",
                        item_list=[
                            dict(field_id=5007, yoy=12),
                            dict(field_id=5011, data=26),
                        ],
                    )
                ]
            )
        )
        self.assertEqual(a[0]["sales"], 12)
        self.assertIsNone(a[0]["cash"])
        xml = (
            "<feed><properties><NEW_DATE>2026-01-03</NEW_DATE>"
            + "".join(f"<BC_{k}>4.0</BC_{k}>" for k in research.TENORS)
            + "</properties></feed>"
        )
        self.assertEqual(research.rates_xml(xml.encode())[0][1][3], 4)

    def test_event_zoom(self):
        q = self.e.view(time.time())["rows"][0]
        pin = {"ts": q["history"][-8][0], "title": "样本", "site": "演示", "link": ""}
        sc = t.Scene("EVT")
        t.draw_events(sc, q, [pin], 5, 0, True, "demo")
        self.assertEqual(sc.refs, [pin])
        self.assertIn("—", str(sc.ops))
