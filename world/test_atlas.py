import json
import unittest

from atlas import company


class IssuerTests(unittest.TestCase):
    def test_january_and_missing_comparatives(self):
        row = {
            "資料年月": "11501",
            "公司代號": "2330",
            "公司名稱": "台積電",
            "營業收入-當月營收": "100",
            "營業收入-上月營收": "0",
            "營業收入-去年當月營收": "80",
            "累計營業收入-當月累計營收": "100",
            "累計營業收入-去年累計營收": "--",
        }
        sales, ytd, names = company(json.dumps([row]))
        self.assertEqual(sales["2330"], {"2026-01": 100, "2025-12": 0, "2025-01": 80})
        self.assertEqual(ytd["2330"], {"2026-01": 100})
        self.assertEqual(names["2330"], "台積電")
