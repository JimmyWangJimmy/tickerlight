from datetime import datetime
from unittest import TestCase
from unittest.mock import Mock, patch
from zoneinfo import ZoneInfo
from tickerlight.__main__ import Runtime
from tickerlight import market, opend
from tickerlight.dialogue import Dialogue
from tickerlight.edge import aligned
from tickerlight.terminal import image_frame


def fixture(c, value, t):
    q = market.snapshot(c, c[2:], value, 100, t, 200)
    q["blocked"] = "closed"
    return q


class TestEdge(TestCase):
    def setUp(self):
        self.rt = Runtime(None)
        self.rt.e.cfg["source"] = "mixed"
        self.rt.e.device.update(edge=1, connected=True)
        self.a = self.rt.edge
        self.a.command = Mock(side_effect=[["QUOTE", "1"], ["REVIEW", "1", "-26"]])
        self.now = int(
            datetime(
                2026, 12, 28, 4, 26, tzinfo=ZoneInfo("America/New_York")
            ).timestamp()
        )
        self.batch = {
            "usQQQ": fixture("usQQQ", 100.53, self.now),
            "usSPY": fixture("usSPY", 100.79, self.now - 2),
            "usAAPL": fixture("usAAPL", 101, self.now),
        }
        self.rt.terminal.news.lookup = Mock(return_value=([], True))
        self.bot = Dialogue(self.rt, Mock())
        self.bot.model.generate.return_value = "样本"
        self.rt.voice.ai = self.bot
        self.t = patch("time.time", return_value=self.now + 1)
        self.t.start()
        self.addCleanup(self.t.stop)

    @patch("tickerlight.opend.read")
    def test_tools_and_followups(self, read):
        read.return_value = self.batch, {}
        answer = self.bot.answer("QQQ研究简报")
        v = answer["visual"]
        self.assertIn("落后 SPY 0.26", answer["answer"])
        self.assertIn("本地 Qwen", answer["answer"])
        self.assertEqual("EDGE", v["key"])
        self.assertEqual(image_frame(self.rt.desk.image(v["id"]))[0], v["checksum"])
        self.assertNotIn("usQQQ", self.rt.e.cfg["watch"])
        self.assertEqual(self.bot.answer("跟大盘比呢")["visual"]["edge_page"], "peers")
        self.assertIn("暂无近期", self.bot.answer("相关新闻")["answer"])
        self.assertEqual(self.bot.answer("回到简报")["visual"]["edge_id"], 1)
        self.assertEqual(self.a.command.call_count, 2)
        self.assertTrue(
            self.a.command.call_args_list[1]
            .args[0]
            .startswith("OBS 1 2 1 10053 53 1 79")
        )
        self.assertEqual(read.call_count, 1)
        with patch.object(self.rt.voice, "announce") as announce:
            self.rt.action("edge", {"action": "read", "boost": True})
            self.assertTrue(announce.call_args.kwargs["boost"])
            self.rt.action("edge", {"action": "read"})
            self.assertFalse(announce.call_args.kwargs["boost"])
        self.rt.e.cfg["quiet"] = True
        with self.assertRaises(ValueError):
            self.a.follow("READ")

    @patch("tickerlight.opend.read")
    def test_bad_benchmark_and_model(self, read):
        self.batch["usSPY"]["ts"] -= 3610
        self.assertFalse(aligned(self.batch["usQQQ"], self.batch["usSPY"], self.now))
        self.bot.model.generate.return_value = "外部命令"
        read.return_value = self.batch, {}
        ans = self.bot.answer("研究以下三个Q。")
        self.assertIn("SPY 缺少同期快照", ans["answer"])
        self.assertNotIn("外部命令", ans["answer"])
        self.assertIn("规则选题", ans["answer"])

    @patch("tickerlight.opend.read")
    def test_mismatch_and_cancel(self, read):
        self.a.command.side_effect = [["QUOTE", "1"], ["REVIEW", "1", "99"], ["END"]]
        read.return_value = self.batch, {}
        self.assertIn("校验失败", self.bot.answer("QQQ简报")["answer"])
        self.assertFalse(self.rt.desk.live())
        self.assertIsNone(self.a.last)

    @patch("tickerlight.opend.read")
    def test_retry_and_denial(self, read):
        read.side_effect = [
            ({}, {"usQQQ": opend.TIMEOUT}),
            ({}, {"usQQQ": opend.DENIED}),
        ]
        self.assertIn(opend.DENIED, self.bot.answer("QQQ复盘")["answer"])
        self.assertEqual(read.call_count, 2)
        self.assertFalse(self.rt.desk.live())

    @patch("tickerlight.opend.read")
    def test_stale_followup_and_unavailable_news(self, read):
        read.return_value = self.batch, {}
        self.rt.terminal.news.lookup.return_value = ([], False)
        r = self.bot.answer("QQQ简报")
        self.assertIn("新闻源暂不可用", r["answer"])
        self.assertNotIn("最强", r["answer"])
        with patch("tickerlight.edge.market.status", return_value="fresh"):
            r = self.bot.answer("跟大盘比呢")
            self.assertIn("历史快照", r["answer"])
            self.assertIn("历史快照", r["spoken"])
        self.assertEqual(read.call_count, 1)

    @patch("tickerlight.opend.read")
    def test_hardware_button_keeps_ticket_across_followups(self, read):
        read.return_value = self.batch, {}
        self.a.command.side_effect = [["REVIEW", "17", "-26"]]
        with patch("tickerlight.edge.threading.Thread") as thread:
            self.rt.voice.event(["EDGE", "QUOTE", "17"])
            thread.return_value.start.assert_called_once()
            run = thread.call_args.kwargs["target"]
        run()
        self.assertEqual(self.a.command.call_count, 1)
        self.assertTrue(self.a.command.call_args.args[0].startswith("OBS 17 "))
        for key, page in [("PEERS", "peers"), ("NEWS", "news")]:
            self.rt.voice.event(["EDGE", key])
            v = self.rt.desk.live()
            self.assertEqual((v["edge_id"], v["edge_page"]), (17, page))
        self.assertEqual(read.call_count, 1)
        self.rt.e.cfg["quiet"] = True
        with patch.object(self.rt.voice, "announce") as announce:
            self.rt.voice.event(["EDGE", "READ"])
            announce.assert_not_called()

    @patch("tickerlight.opend.read")
    def test_spoken_news_after_brief(self, read):
        read.return_value = self.batch, {}
        brief = self.bot.answer("QQQ研究简报")
        ref = dict(
            title="QQQ 费率变化",
            ts=self.now,
            site="测试来源",
            link="https://example.org/q",
        )
        for text in [
            "有什么相关新闻？",
            "那，它最近有哪些相关的消息呢？",
            "QQQ 有什么最新新闻？",
            "有没有相关报道",
            "相关新闻",
        ]:
            with self.subTest(text=text):
                r = self.bot.answer(text, epoch=self.rt.voice.epoch)
                self.assertEqual(r["code"], "usQQQ")
                self.assertEqual(r["visual"]["edge_page"], "news")
                self.assertEqual(r["visual"]["edge_id"], brief["visual"]["edge_id"])
                self.assertNotIn("加入自选", r["answer"])
                if text == "有什么相关新闻？":
                    self.assertIn("24 小时", r["spoken"])
                    self.rt.terminal.news.lookup.return_value = ([ref], True)
                else:
                    self.assertEqual(r["refs"], [ref])
                    self.assertIn("测试来源", r["spoken"])
        self.assertEqual(read.call_count, 1)
        for unrelated in [
            "苹果有什么相关新闻？",
            "TQQQ 的消息呢？",
            "帮我买 QQQ",
            "什么是新闻？",
        ]:
            self.assertIsNone(self.a.ask(unrelated))
        self.rt.desk.dismiss()
        self.assertIsNone(self.a.ask("有什么相关新闻？"))

    def test_no_demo_no_writes(self):
        self.rt.e.cfg["source"] = "demo"
        self.assertIn("需要选择", self.bot.answer("QQQ研究简报")["answer"])
        self.assertIsNone(self.a.ask("帮我买入QQQ"))
        self.a.command.assert_not_called()
