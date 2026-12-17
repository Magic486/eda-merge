import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from eda_merge.__main__ import main
from eda_merge.core import load
from eda_merge.report import render

EX = Path(__file__).resolve().parents[1] / "examples"


class CommandTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.out = Path(d.name) / "result"

    def run_case(self, case):
        args = [str(EX/f) for f in ("base.enet","left.enet",case,"rules.json")]
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            return main(args + ["--out",str(self.out)])

    def test_example_combination_and_verified_alternatives(self):
        self.assertEqual(self.run_case("right.enet"), 1)
        report = load(self.out/"report.json")
        self.assertEqual(report["issues"], [{"stage":"merged","kind":"combination","check":0}])
        self.assertEqual({a["ref"] for a in report["alternatives"]}, {"W1","W2"})
        self.assertIsNone(report["projection"])
        self.assertIn("暂停合并", (self.out/"report.html").read_text(encoding="utf-8"))

    def test_direct_conflict(self):
        self.assertEqual(self.run_case("divergent.enet"), 1)
        report = load(self.out/"report.json")
        self.assertEqual(report["issues"][0]["values"], ["1k","2k","3k"])
        self.assertEqual(report["alternatives"], [])

    def test_independent_edits_preserved(self):
        self.assertEqual(self.run_case("independent.enet"), 0)
        data = load(self.out/"report.json")["projection"]
        self.assertNotIn("a", data)
        self.assertEqual(data["target"]["props"]["Designator"], "P3")
        self.assertEqual(data["tag"]["props"]["Value"], "2k")

    def test_invalid_input_no_report(self):
        self.assertEqual(self.run_case("missing.enet"), 2)
        self.assertFalse(self.out.exists())

    def test_no_overwrite(self):
        self.assertEqual(self.run_case("right.enet"), 1)
        before = (self.out/"report.json").read_bytes()
        self.assertEqual(self.run_case("independent.enet"), 2)
        self.assertEqual(before, (self.out/"report.json").read_bytes())

    def test_escape_input(self):
        self.run_case("right.enet")
        data = load(self.out/"report.json")
        data["changes"]["left"][0]["ref"] = "<script>alert(1)</script>"
        self.assertNotIn("<script>",render(data))
