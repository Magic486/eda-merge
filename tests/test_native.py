import copy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from eda_merge.core import InputError
from eda_merge.native import export_signature, normalized_page, plan, record, run
from eda_merge.native_report import STAGES, render


def fixture():
    p = {"device":"d","symbol":"s","footprint":"f","designator":"R1"}
    c = {"props":{"Device":"d","Symbol":"s","Footprint":"f","Designator":"R1"},
         "pinInfoMap":{"1":{"number":"1","net":""},"2":{"number":"2","net":"GND"}}}
    return {"parts":{"a":p},"net":{"components":{"g1":c}},
            "bom":"No.\tDesignator\tQuantity\tComment\n1\tR1\t1\t10k\n"}


class NativeTests(unittest.TestCase):
    def setUp(self):
        self.base = {"a":"R1","b":"C1"}
        self.left = {**self.base,"a":"R11"}
        self.right = {**self.base,"b":"C11"}

    def test_plan_different_objects(self):
        self.assertEqual(plan(self.base,self.left,self.right),{"a":"R11","b":"C11"})

    def test_direct_rename_conflict_is_not_delete_edit(self):
        with self.assertRaisesRegex(InputError, "divergent"):
            plan(self.base,self.left,{"a":"R12","b":"C1"})

    def test_plan_rejects_unsafe_changes(self):
        for r in ({"a":"R22","b":"C1"},{"a":"R1","b":"R11"},{"b":"C1"},
                  {"a":"R1","b":"C?"},{"a":"C1","b":"R1"}):
            with self.subTest(r=r), self.assertRaises(InputError):
                plan(self.base,self.left,r)

    def test_renamed_export_stable_blank_pins_do_not_alias(self):
        d = fixture()
        sig = export_signature(d,{"a":"R1"})
        d["parts"]["a"]["designator"]="R11"
        d["net"]["components"]["g1"]["props"]["Designator"]="R11"
        d["bom"]=d["bom"].replace("R1","R11")
        self.assertEqual(sig,export_signature(d,{"a":"R11"}))
        self.assertEqual(sig[2],{("a","1"):"",("a","2"):"GND"})

    def test_reject_stale_bom_and_changed_binding(self):
        for k in ("bom","binding"):
            d=fixture()
            if k=="bom":
                d["bom"]=d["bom"].replace("R1","R2")
            else:
                d["parts"]["a"]["device"]="d2"
            with self.assertRaises(InputError):
                export_signature(d,{"a":"R1"})

    def test_rewire_and_other_bom_changes_detected(self):
        a=fixture()
        for k in ("net","bom"):
            d=copy.deepcopy(a)
            if k=="net":
                d["net"]["components"]["g1"]["pinInfoMap"]["1"]["net"]="GND"
            else:
                d["bom"]=d["bom"].replace("10k","20k")
            self.assertNotEqual(export_signature(a,{"a":"R1"}),export_signature(d,{"a":"R1"}))

    def test_only_designator_value_and_metadata_ignored(self):
        a = ('{"type":"DOCHEAD","ticket":1}||{"docType":"SCH_PAGE","version":"1"}|\n'
             '{"type":"ATTR"}||{"parentId":"a","key":"Designator","value":"R1","x":5}|')
        self.assertEqual(normalized_page(a),normalized_page(a.replace("R1","R2")))
        self.assertNotEqual(normalized_page(a),normalized_page(a.replace('"x":5','"x":6')))
        self.assertNotEqual(normalized_page(a),normalized_page(a.replace("Designator","Value")))

    def test_output_never_nested_in_input(self):
        with TemporaryDirectory() as d:
            path=Path(d)/"x.eprj3"
            path.touch()
            with self.assertRaises(InputError):
                run([path]*3,Path(d)/"out","S","P")
            self.assertFalse((Path(d)/"out").exists())

    def test_report_rechecks_exports_and_rejects_stale_bom(self):
        with TemporaryDirectory() as d:
            folder = Path(d)
            summary = {"status":"verified", "source_unchanged":True, "components":1,
                       "pins":2, "unnamed_pins":1, "bom_rows":1, "format_summary":{"error":0}}
            fmt = {"summary":{"error":0}, "records":15, "problems":[]}
            (folder/"verified.json").write_text(json.dumps(summary),encoding="utf8")
            (folder/"validation.json").write_text(json.dumps({"base":fmt,"reopen":fmt}),encoding="utf8")
            for stage in STAGES:
                data = fixture()
                data.update(disk={"ok":True},sync={"ok":True})
                if stage in ("left","write","reopen"):
                    data = json.loads(json.dumps(data).replace("R1","R11"))
                record(folder,stage+"-export",data)
            self.assertIn("R11",render(folder))
            (folder/"reopen-export"/"bom.csv").write_text(fixture()["bom"],encoding="utf8")
            with self.assertRaises(InputError):
                render(folder)
