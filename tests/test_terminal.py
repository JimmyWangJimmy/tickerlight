import base64
import time
import unittest
import zlib
from unittest.mock import Mock

from tickerlight import terminal as t, research, market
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
