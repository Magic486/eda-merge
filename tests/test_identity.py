import unittest
from eda_merge.identity import compare, extract

PAGE = """{"type":"DOCHEAD"}||{"docType":"SCH_PAGE","uuid":"pg"}|
{"type":"COMPONENT","id":"1"}||{"partId":"res"}|
{"type":"ATTR","id":"2"}||{"parentId":"1","key":"Unique ID","value":""}|
{"type":"ATTR","id":"3"}||{"parentId":"1","key":"Designator","value":"R1"}"""


class IdentityTests(unittest.TestCase):
    def test_empty_unique_id_still_tracks_rename(self):
        result = compare(PAGE,PAGE.replace("R1","R2"))
        self.assertEqual(result["before"]["empty_uid"],1)
        self.assertEqual(result["changes"][0]["after"]["ref"],"R2")

    def test_page_identity_is_required(self):
        self.assertEqual(compare(PAGE,PAGE.replace("pg","pg2"))["shared_page_object_ids"],0)

    def test_tombstone(self):
        removed = PAGE.replace('{"partId":"res"}','')
        self.assertEqual(compare(PAGE,removed)["only_before"],["R1"])

    def test_library_symbols_are_not_schematic_parts(self):
        library = PAGE.replace("SCH_PAGE","SYMBOL")
        self.assertEqual(len(extract(library+"\n"+PAGE)[0]),1)
        with self.assertRaises(ValueError):
            extract(library)
