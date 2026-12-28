import json
import tempfile
import unittest
import time
from pathlib import Path
from unittest.mock import Mock
import sys

from tickerlight import wifi, wifi_tls, intraday, market
from tickerlight.terminal import scenes, DEFAULTS


class WifiTests(unittest.TestCase):
    def test_radio_diagnosis(self):
        self.assertIn("网络", wifi.diagnosis(-1201))
        self.assertIn("认证", wifi.diagnosis(-1202))
        self.assertIn("握手", wifi.diagnosis(-1204))
        self.assertIn("DHCP", wifi.diagnosis(-3))
        self.assertIn("通过", wifi.diagnosis(5))
        self.assertFalse(wifi.diagnosis(4))
        pair = wifi.Pairing(None)
        pair.message = "旧消息"
        self.assertIn("认证", pair.view({"radio": -1202})["message"])
        self.assertFalse(pair.view({"radio": 4, "linked": True, "shown": 1})["shown"])

    def test_partial_status(self):
        port = Mock()
        port.read_until.side_effect = [b"TL2 IN", b"FO 12 ", b"34\n"]
        self.assertEqual(
            wifi.Board(port).request("TL2 ?", ["TL2", "INFO"]), ["12", "34"]
        )
        port.write.assert_called_once_with(b"TL2 ?\n")

    def test_local(self):
        for ip in ("127.0.0.1", "224.0.0.1", "8.8.8.8", "169.254.169.254"):
            self.assertFalse(wifi_tls.local(ip))
        self.assertTrue(wifi_tls.local("192.168.1.10"))

    def test_credentials(self):
        with tempfile.TemporaryDirectory() as root:
            w = wifi.Pairing(Path(root) / "state.json")
            w.python = sys.executable
            w.usb = "fixture"
            data = {"action": "join", "ssid": "网络 X", "password": "dummy.password"}
            self.assertRaises(ValueError, w.action, dict(data, password=""))
            w.action(data)
            self.assertEqual(w.path.stat().st_mode & 0o777, 0o600)
            self.assertNotIn(data["password"], w.path.read_text())
            self.assertNotIn(data["ssid"], w.path.read_text())
            self.assertNotIn(w.pair["key"], json.dumps(w.view({})))
            board = Mock(wireless=False, identity="fixture", info={"radio": 0})
            board.request.return_value = ["OK"]
            w.provision(board)
            self.assertIsNone(w.job)
            self.assertTrue(board.request.call_args.args[0].startswith("TL3 JOIN "))
            w.action({"action": "clear"})
            board.identity = "other"
            w.provision(board)
            self.assertEqual(board.request.call_count, 1)
            self.assertTrue(w.path.exists())

    def test_intraday_filters(self):
        row = dict(
            code="HK.00700",
            time="2026-06-22 10:30:00",
            is_blank=False,
            volume=10,
            cur_price=12.0,
        )
        series = intraday.minutes(
            "hk00700",
            [
                row,
                dict(row, time="2026-06-22 10:31:00", volume=17),
                dict(row, time="2026-06-22 10:32:00", is_blank=True),
            ],
        )
        self.assertEqual(len(series), 2)
        self.assertEqual(series[-1][-1], 27)
        q = market.snapshot("hk00700", "样本", 11, 10, series[-1][0] + 60, 55)
        intraday.enrich(q, series)
        self.assertEqual(len(q["history"]), 3)
        self.assertEqual(list(q["minute_volume"].values()), [17])
        q = market.snapshot("hk00700", "样本", 11, 10, series[-1][0] + 86400, 55)
        intraday.enrich(q, series)
        self.assertEqual(len(q["history"]), 1)

    def test_closed_review(self):
        now = time.time()
        q = market.snapshot("hk00700", "样本", 11, 10, now, 55)
        proxy = market.snapshot("hk800000", "恒生指数", 10, 10, now, 0)
        q["state"] = proxy["state"] = "closed"
        state = dict(
            now=now,
            rows=[q],
            selected=q["code"],
            source="opend",
            invert=False,
            proxy=proxy,
            rules=[],
            log=[],
        )
        out = scenes(state, DEFAULTS, [], [], [])
        self.assertIn("1 只有效", out["MAP"].note)
        self.assertIn("恒生指数", out["REL"].note)
        self.assertNotIn("恒生指数", out["PNL"].note)
        proxy["state"] = "stale"
        out = scenes(state, DEFAULTS, [], [], [])
        self.assertNotIn("恒生指数", out["REL"].note)
