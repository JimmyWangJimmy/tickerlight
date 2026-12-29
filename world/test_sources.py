import unittest

from sources import comext, taiwan


class DataTests(unittest.TestCase):
    def test_calendar(self):
        rows = ["年月,港口別,總計"] + [f"2024{m:02},國際商港,1" for m in range(1, 13)]
        self.assertEqual(taiwan("\n".join(rows[:-1]), "ports"), {})
        self.assertEqual(
            taiwan("\n".join([*rows, "202401,高雄港,5"]), "ports"), {"2024": 12}
        )
        trade = ["年月,總計,出口,進口", "113年,99,88,11"] + [
            f"113年 {m}月,3,1,2" for m in range(1, 13)
        ]
        self.assertEqual(taiwan("\n".join(trade), "imports"), {"2024": 24000000})

    def test_sparse_index(self):
        dims = {
            "freq": ["M"],
            "reporter": ["EU27_2020"],
            "partner": ["CN", "WORLD", "US"],
            "product": ["8542"],
            "flow": ["2", "1"],
            "indicators": ["VALUE_IN_EUROS"],
            "time": ["2025-01", "2025-02"],
        }
        raw = {
            "id": list(dims),
            "dimension": {
                k: {"category": {"index": {a: i for i, a in enumerate(v)}}}
                for k, v in dims.items()
            },
            "value": {"0": 12, "2": 0, "5": 8, "11": 34},
        }
        data = dict(comext(raw, ["8542"]))
        self.assertEqual(
            data["hs8542_in"], {"CN": {"2025-01": 0}, "US": {"2025-02": 34}}
        )
        self.assertEqual(data["hs8542_out"], {"CN": {"2025-01": 12}})
