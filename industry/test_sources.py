import json
import unittest
from concurrent.futures import Future
from pathlib import Path

from industry.sources import hk, merge, put, validate


class ImportChecks(unittest.TestCase):
    def test_port(self):
        source = b"Year,month,Kwai Tsing terminals,Other,Total ( '000 TEUs)\n2025,All,30,30,60\n2025,Jan,30,20,50\n"
        self.assertEqual(hk(source, "port")["2025-01"]["total"], 50)
        with self.assertRaises(ValueError):
            hk(source.replace(b",50", b",9"), "port")
        with self.assertRaises(ValueError):
            put({}, "2025-13", "total", 42)

    def test_fault_isolation(self):
        old = json.loads(Path("edge/industry.json").read_text())
        jobs = {k: Future() for k in old}
        jobs["trade"].set_exception(ValueError("offline"))
        power = json.loads(json.dumps(old["power"]))
        del power["rows"][sorted(power["rows"])[5]]
        jobs["power"].set_result(power)
        port = json.loads(json.dumps(old["port"]))
        del port["rows"][max(port["rows"])]
        jobs["port"].set_result(port)
        fresh = {**old["chips"], "checked": "2099-01-01T00:00:00Z"}
        jobs["chips"].set_result(fresh)
        out, errors = merge(old, jobs)
        self.assertEqual(set(errors), {"trade", "port", "power"})
        self.assertEqual(out, {**old, "chips": fresh})
        for key, obj in old.items():
            validate(key, obj["rows"])
