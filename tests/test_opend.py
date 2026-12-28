import subprocess
import unittest
from unittest.mock import Mock, patch

from tickerlight import assistant, market, opend
from tickerlight.__main__ import Runtime


class Records(list):
    def to_dict(self, orient):
        assert orient == "records"
        return self


def row(code="HK.00700", ts="2025-06-03 10:00:00.321", price=101):
    return dict(
        code=code,
        last_price=price,
        prev_close_price=100,
        update_time=ts,
        volume=5000,
        suspension=False,
        sec_status="NORMAL",
    )


class OpenD(unittest.TestCase):
    def test_exchange_and_state(self):
        codes = ["US.AAPL", "HK.00700", "SH.600519", "SZ.300750"]
        for code in codes:
            c = market.symbol(code)
            self.assertEqual(opend.futu_code(c), code)
            q = opend.decode(row(code), "MORNING")
            self.assertEqual(market.local(c, q["ts"]).hour, 10)
            self.assertEqual(q["change"], 1)
            self.assertEqual(market.status(q, q["ts"]), "fresh")
            self.assertEqual(market.status(q, q["ts"] + 121), "stale")
            self.assertEqual(market.status(q, q["ts"] + 901, True), "delayed")
            self.assertEqual(market.status(q, q["ts"] + 1201, True), "stale")
        for session in ("REST", "CLOSED", "OVERNIGHT", "PRE_MARKET_BEGIN"):
            self.assertEqual(opend.decode(row(), session)["blocked"], "closed")
        self.assertEqual(opend.decode(row(), None)["blocked"], "unknown")
        self.assertEqual(
            opend.decode(dict(row(), suspension=True), "MORNING")["blocked"], "halted"
        )

    def test_split_permission_and_invalid(self):
        ctx = Mock()
        ctx.get_market_state.side_effect = lambda codes: (
            0,
            Records(dict(code=c, market_state="MORNING") for c in codes),
        )

        def get(codes):
            if "US.BAD" in codes or "SH.600519" in codes:
                return -1, "permission denied"
            return 0, Records(row(c) for c in codes)

        ctx.get_market_snapshot.side_effect = get
        qs, errors = opend.query(ctx, ["usAAPL", "usBAD", "sh600519", "hk00700"])
        self.assertEqual(set(qs), {"usAAPL", "hk00700"})
        self.assertEqual(errors, {"usBAD": opend.DENIED, "sh600519": opend.DENIED})
        ctx.get_market_state.side_effect = OSError()
        qs, _ = opend.query(ctx, ["hk00700"])
        self.assertEqual(qs["hk00700"]["blocked"], "unknown")

    def test_timeout(self):
        with patch(
            "subprocess.run", side_effect=subprocess.TimeoutExpired("worker", 55)
        ):
            self.assertEqual(opend.read(["usAAPL"])[1]["usAAPL"], opend.TIMEOUT)

    @patch("tickerlight.market.minutes", return_value=[])
    @patch("tickerlight.market.quotes")
    @patch("tickerlight.opend.read")
    def test_routing(self, sdk, public, minutes):
        rt = Runtime(None)
        rt.e.configure("source", {"value": "mixed"}, 0)
        sdk.return_value = {}, {"hk00700": opend.DENIED}
        public.return_value = {}
        rt.refresh()
        self.assertEqual(sdk.call_args.args[0], ["usNVDA", "usAAPL", "hk00700"])
        public.assert_called_once_with(["sh600519", "sz300750"])
        self.assertIn(opend.DENIED, assistant.answer(rt.e, "腾讯控股股价", 0))
        rt.e.configure("source", {"value": "opend"}, 0)
        rt.next_opend = 0
        rt.refresh()
        public.assert_called_once()
        minutes.assert_not_called()

    def test_alert_attribution_and_reset(self):
        e = Runtime(None).e
        e.configure("source", {"value": "mixed"}, 0)
        e.configure(
            "rule",
            dict(kind="price", code="hk00700", field="last", side="up", value=102),
            0,
        )
        for i in range(2):
            q = opend.decode(row(ts=f"2025-06-03 10:0{i}:00", price=101 + i), "MORNING")
            market.merge(q, e.quotes.get(q["code"]))
            e.accept({q["code"]: q}, q["ts"])
        self.assertEqual(len(q["history"]), 2)
        self.assertIn("OpenD", assistant.answer(e, "HK.00700 股价", q["ts"]))
        self.assertIn("OpenD", e.active(q["ts"])["source"])
        e.configure("source", {"value": "tencent"}, q["ts"])
        self.assertFalse(e.prev or e.quotes or e.active(q["ts"]))
