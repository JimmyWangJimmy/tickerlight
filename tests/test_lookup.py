import copy
import time
import unittest
from unittest.mock import Mock, patch
from tickerlight.__main__ import Runtime
from tickerlight import market, opend
from tickerlight.dialogue import Dialogue
from tickerlight.lookup import code_for


class LookupTests(unittest.TestCase):
    def setUp(self):
        self.rt = Runtime(None)
        self.rt.e.cfg["source"] = "mixed"
        self.q = market.snapshot("usQQQ", "纳指100ETF", 401, 400, time.time(), 100)
        self.q["blocked"] = "closed"

    def test_code(self):
        for text in [
            "qqq",
            "QQQ",
            "US.QQQ",
            "查一下QQQ的价格。",
            "三个 Q 现在多少钱？",
            "Q Q Q",
            "看看纳指一百ETF",
            "QQQ QTE",
        ]:
            self.assertEqual(code_for(text), "usQQQ", text)
        for text, code in [
            ("TQQQ", "usTQQQ"),
            ("sqqq", "usSQQQ"),
            ("QQQM", "usQQQM"),
            ("SPY", "usSPY"),
            ("HK.00700", "hk00700"),
            ("600519", "sh600519"),
            ("300750", "sz300750"),
        ]:
            self.assertEqual(code_for(text), code)
        for text in [
            "REL",
            "QTE",
            "帮我买QQQ",
            "QQQ和苹果比较",
            "https://example.com",
            "看看" * 210 + "你好",
            "下一条",
        ]:
            self.assertIsNone(code_for(text))

    @patch("tickerlight.intraday.fetch")
    @patch("tickerlight.opend.read")
    def test_intraday_preview_reuses_rth_only(self, read, minutes):
        c = "usQQQ"
        t = int(
            market.local(c, time.time())
            .replace(year=2026, month=6, day=22, hour=16, minute=0, second=0)
            .timestamp()
        )
        q = market.snapshot(c, "QQQ", 101, 100, t + 5 * 3600, 150)
        q["blocked"] = "closed"
        read.return_value = {c: q}, {}
        minutes.return_value = (
            {},
            {c: ("1分K", [[t - i * 60, 101, 400 - i] for i in range(389, -1, -1)])},
        )
        for _ in range(2):
            answer = self.rt.action("ask", dict(text="QQQ分时"))["answer"]
            self.assertIn("390 点", answer)
            self.assertIn("09:31–16:00", answer)
        minutes.assert_called_once()
        self.assertEqual(len(q["history"]), 1)
        self.assertNotIn(c, self.rt.e.cfg["watch"])

    @patch("tickerlight.opend.read")
    def test_detached(self, read):
        read.return_value = {"usQQQ": self.q}, {}
        cfg = copy.deepcopy(self.rt.e.cfg)
        r = self.rt.action("ask", dict(text="qqq"))
        self.assertIn("休市", r["answer"])
        self.assertIn("401.00", r["answer"])
        self.assertTrue(r["visual"]["preview"])
        self.assertEqual(self.rt.desk.focus(), cfg["selected"])
        bot = Dialogue(self.rt, Mock())
        self.assertEqual(bot.answer("三个 Q 现在多少钱？", epoch=0)["code"], "usQQQ")
        prev = bot.answer("昨收呢")
        self.assertEqual(prev["code"], "usQQQ")
        self.assertIn("400.00", prev["spoken"])
        self.assertNotIn("401.00", prev["spoken"])
        self.assertEqual(prev["spoken"], bot.answer("QQQ昨天收盘价是多少")["spoken"])
        self.assertNotEqual(prev["visual"]["checksum"], r["visual"]["checksum"])
        self.assertEqual(read.call_count, 1)
        self.assertNotIn("usQQQ", self.rt.e.quotes)
        self.assertEqual(cfg, self.rt.e.cfg)
        self.assertIn("加入自选", bot.answer("那回撤呢")["answer"])
        self.rt.action("add", dict(code="qqq"))
        self.assertEqual(self.rt.e.cfg["selected"], "usQQQ")
        self.assertFalse(self.rt.desk.live())

    @patch("tickerlight.opend.read")
    def test_preview_failures(self, read):
        read.return_value = {}, {"usQQQ": opend.DENIED}
        self.assertIn(opend.DENIED, self.rt.action("ask", dict(text="QQQ"))["answer"])
        self.assertFalse(self.rt.desk.live())
        self.rt.e.cfg["source"] = "demo"
        self.assertIn("演示", self.rt.action("ask", dict(text="QQQ"))["answer"])
        self.assertEqual(read.call_count, 1)

    @patch("tickerlight.opend.read")
    def test_one_timeout_retry(self, read):
        read.side_effect = [({}, {"usQQQ": opend.TIMEOUT}), ({"usQQQ": self.q}, {})]
        reply = self.rt.action("ask", dict(text="qqq"))
        self.assertEqual(reply["visual"]["code"], "usQQQ")
        self.assertEqual(read.call_count, 2)

    @patch("tickerlight.opend.read")
    def test_cancel_stops_retry(self, read):
        def interrupted(*args, **kwargs):
            self.rt.desk.dismiss()
            return {}, {"usQQQ": opend.TIMEOUT}

        read.side_effect = interrupted
        reply = self.rt.action("ask", dict(text="qqq"))
        self.assertIsNone(reply["visual"])
        self.assertEqual(read.call_count, 1)
