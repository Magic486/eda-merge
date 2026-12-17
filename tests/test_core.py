import copy
import tempfile
import unittest
from pathlib import Path

from eda_merge.core import InputError, load, merge, project, review


def part(ref, a, b):
    return {"props": {"Designator": ref, "Unique ID": ref, "Value": "0"},
            "pins": {"1": a, "2": b}}


class Cases(unittest.TestCase):
    def setUp(self):
        self.b = {"J1": part("J1", "IN", "GND"), "J2": part("J2", "OUT", "GND"),
                  "JP1": part("JP1", "IN", "OUT"), "JP2": part("JP2", "IN", "OUT")}
        self.l, self.r = copy.deepcopy(self.b), copy.deepcopy(self.b)
        self.rules = {"bridges": [["JP1.1", "JP1.2"], ["JP2.1", "JP2.2"]],
                      "checks": [{"from": "J1.1", "to": "J2.1", "expect": "connected"}]}

    def report(self):
        return review(self.b, self.l, self.r, self.rules)

    def assert_block(self, kind):
        report = self.report()
        self.assertIsNone(report["projection"])
        self.assertEqual(report["status"], "blocked")
        self.assertIn(kind, [x["kind"] for x in report["issues"]])

    def test_independent_fields_and_symmetry(self):
        self.l["J1"]["props"]["Value"] = "10"
        self.r["J1"]["props"]["Designator"] = "P1"
        result = self.report()["projection"]
        self.assertEqual(result["J1"]["props"],
                         {"Value":"10", "Designator":"P1", "Unique ID":"J1"})
        self.assertEqual(result, review(self.b,self.r,self.l,self.rules)["projection"])
        self.assertEqual(self.b["J1"]["props"]["Value"], "0")

    def test_same_edit(self):
        del self.l["JP1"], self.r["JP1"]
        self.assertNotIn("JP1", self.report()["projection"])

    def test_divergent(self):
        self.l["J1"]["props"]["Value"] = "10"
        self.r["J1"]["props"]["Value"] = "20"
        self.assert_block("divergent")
        self.assertNotIn("merged", self.report()["checks"])

    def test_delete_edit(self):
        del self.l["JP1"]
        self.r["JP1"]["props"]["Designator"] = "JP7"
        self.assert_block("delete_edit")

    def test_duplicate(self):
        self.l["J1"]["props"]["Designator"] = "P1"
        self.r["J2"]["props"]["Designator"] = "p1"
        self.assert_block("duplicate_ref")

    def test_parallel_removal(self):
        del self.l["JP2"], self.r["JP1"]
        self.assert_block("combination")
        checks = self.report()["checks"]
        self.assertEqual(checks["left"][0]["path"], ["IN", "JP1", "OUT"])
        self.assertEqual(checks["right"][0]["path"], ["IN", "JP2", "OUT"])
        self.assertEqual(checks["merged"][0]["status"], "fail")

    def test_combined_short(self):
        self.rules = {"bridges": [], "checks": [{"from":"J1.1","to":"J2.1","expect":"isolated"}]}
        self.l["J1"]["pins"]["1"] = "BUS"
        self.r["J2"]["pins"]["1"] = "BUS"
        self.assert_block("combination")

    def test_no_implicit_bridge(self):
        self.rules["bridges"] = []
        self.assert_block("fail")

    def test_missing_endpoint_not_isolation(self):
        self.rules["checks"][0].update(to="J2.2", expect="isolated")
        del self.l["J2"]
        self.assert_block("unknown")

    def test_bridge_rename_retains_identity(self):
        self.l["JP1"]["props"]["Designator"] = "SW7"
        del self.r["JP2"]
        self.assertIn("SW7", self.report()["checks"]["merged"][0]["path"])

    def test_stale_bridge_permission(self):
        self.l["JP2"]["props"]["Value"] = "1k"
        self.assert_block("unknown")

    def test_changed_pin_set_invalidates_bridge(self):
        self.l["JP2"]["pins"]["3"] = "IN"
        self.assert_block("unknown")

    def test_reidentified_parts(self):
        self.l["X"] = self.l.pop("JP1")
        self.l["X"]["props"]["Unique ID"] = "X"
        self.assert_block("ambiguous_identity")

    def test_multi_hop(self):
        for s in (self.b, self.l, self.r):
            s["JP1"]["pins"]["2"] = "MID"
            s["JP2"]["pins"]["1"] = "MID"
        path = self.report()["checks"]["merged"][0]["path"]
        self.assertEqual(path, ["IN","JP1","MID","JP2","OUT"])

    def test_wrong_bridge_pair(self):
        self.rules["bridges"] = [["JP1.1", "JP2.2"]]
        with self.assertRaises(InputError):
            self.report()

    def test_unbound_rules(self):
        self.rules["checks"] = []
        with self.assertRaises(InputError):
            self.report()

    def test_projection_rejects_unknown_id_and_pin(self):
        for broken in ({}, {"components":{"x":{"props":{}}}},
                       {"components":{"x":{"props":self.b["J1"]["props"],"pinInfoMap":{}}}}):
            with self.assertRaises(InputError):
                project(broken)

    def test_duplicate_json_keys(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/"bad.enet"
            path.write_text('{"a":1,"a":2}', encoding="utf-8")
            with self.assertRaises(InputError):
                load(path)

    def test_merge_laws_for_simple_values(self):
        for a in ("1","2","3"):
            for b in ("1","2","3"):
                for c in ("1","2","3"):
                    result, problems = merge({"K":a},{"K":b},{"K":c})
                    if len({a,b,c}) == 3:
                        self.assertTrue(problems)
                    else:
                        self.assertEqual(result["K"], c if a == b else b)
