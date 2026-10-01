import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import dartmouth_catalog as dc


class DartmouthCatalogTests(unittest.TestCase):
    def test_tree_lists_only_leaf_course_pages_and_keeps_school_level(self):
        tree = {
            "Children": [
                {"Path": "/current/orc/Departments-Programs-Undergraduate", "Name": "Undergraduate", "Children": [
                    {"Path": "/current/orc/Departments-Programs-Undergraduate/Computer-Science", "Name": "Computer Science", "Children": [
                        {"Path": "/current/orc/Departments-Programs-Undergraduate/Computer-Science/COSC-Computer-Science", "Name": "COSC Courses", "Children": [
                            {"Path": "/current/orc/Departments-Programs-Undergraduate/Computer-Science/COSC-Computer-Science/COSC-1", "Name": "COSC 1"},
                        ]},
                    ]},
                ]},
                {"Path": "/current/orc/Departments-Programs-Graduate", "Name": "Graduate", "Children": [
                    {"Path": "/current/orc/Departments-Programs-Graduate/Computer-Science", "Name": "Computer Science - Graduate", "Children": [
                        {"Path": "/current/orc/Departments-Programs-Graduate/Computer-Science/100", "Name": "100", "Children": [
                            {"Path": "/current/orc/Departments-Programs-Graduate/Computer-Science/100/COSC-149", "Name": "COSC-149"},
                        ]},
                    ]},
                ]},
            ]
        }
        pages = dc.course_pages_from_tree(tree)
        self.assertEqual(len(pages), 2)
        self.assertEqual({row["career"] for row in pages}, {"undergraduate", "graduate"})
        self.assertEqual({row["catalog_department"] for row in pages}, {"Computer Science", "Computer Science - Graduate"})
        self.assertTrue(all(row["url"].startswith(dc.ORC_ROOT) for row in pages))

    def test_course_description_is_extracted_after_title_and_attributes_are_separate(self):
        html = """<html><body><div id='main'><p>Catalog controls</p>
        <h1>COSC 1 Introduction to Programming</h1>
        <div class='desc'><p>This course introduces computation and programming.</p></div>
        <div class='offered'><h2>Offered</h2><ul><li>Fall</li><li>Winter</li></ul></div>
        <h3>Degree Requirement Attributes</h3><p>Dist:TLA</p>
        <p>The Courses@Dartmouth contains current term information.</p>
        </div></body></html>"""
        page = {"url": "https://example.test/course", "catalog_department": "Computer Science",
                "source_index_url": dc.ORC_UG_INDEX}
        row = dc.parse_orc_course(html, page, "undergraduate", "2026-09-27")
        self.assertEqual(row["code"], "COSC 1")
        self.assertEqual(row["title"], "Introduction to Programming")
        self.assertEqual(row["description"], "This course introduces computation and programming.")
        self.assertEqual(row["degree_requirement_attributes_text"], "Dist:TLA")
        self.assertEqual(row["catalog_term_labels"], ["Fall", "Winter"])
        self.assertEqual(row["offering_status"], "catalog-term-labels-listed")
        self.assertEqual(row["course_key"], "dartmouth:cosc 1")

    def test_canonical_identity_normalizes_zero_padding_but_keeps_display_code(self):
        self.assertEqual(dc.canonical_course_code("COSC 001"), "COSC 1")
        self.assertEqual(dc.canonical_course_code("AAAS 010"), "AAAS 10")
        self.assertEqual(dc.canonical_course_code("COSC 19.02"), "COSC 19.02")

    def test_tree_code_survives_broken_catalog_page_without_inventing_title(self):
        row = dc.parse_orc_course(
            "",
            {"url": "https://example.test/ecs-114", "catalog_department": "Engineering Sciences",
             "source_index_url": dc.ORC_UG_INDEX, "tree_name": "ECS-114",
             "page_fetch_status": "source-page-unavailable"},
            "undergraduate", "2026-09-27")
        self.assertEqual(row["code"], "ECS 114")
        self.assertEqual(row["course_key"], "dartmouth:ecs 114")
        self.assertEqual(row["parse_status"], "source-page-unavailable")
        self.assertTrue(row["title"].startswith("Official catalog page unavailable"))
        self.assertEqual(row["description"], "")

    def test_fall_materials_ledger_preserves_required_field_and_empty_status(self):
        sections = [
            {"code": "COSC 001", "title": "Programming", "crn": "10", "no": "01", "instr": "A. Person"},
            {"code": "COSC 001", "title": "Programming", "crn": "11", "no": "02", "instr": "A. Person"},
            {"code": "MATH 010", "title": "Calculus", "crn": "12", "no": "01", "instr": "B. Person"},
        ]
        details = {
            "COSC 001": {"srcdb": dc.TIMETABLE_TERM, "code": "COSC 001", "title": "Programming",
                         "description": "<p>Course description</p>",
                         "required_materials": "Required: Sample Text, 2nd edition.\nRecommended: Lecture notes."},
            "MATH 010": {"srcdb": dc.TIMETABLE_TERM, "code": "MATH 010", "title": "Calculus",
                         "description": "<p>Math description</p>", "required_materials": "  \n"},
        }
        with tempfile.TemporaryDirectory() as temp:
            with patch.object(dc, "search_term", return_value=sections), \
                    patch.object(dc, "course_detail", side_effect=lambda code: details[code]):
                payload, ledger, manifest = dc.import_fall_timetable(
                    workers=2, delay=0, checked_on="2026-09-27", cache_dir=Path(temp))
        self.assertEqual(len(payload["courses"]), 2)
        self.assertEqual(manifest["sections"], 3)
        self.assertEqual(manifest["unique_course_codes"], 2)
        found = next(row for row in ledger["courses"] if row["course_code"] == "COSC 001")
        empty = next(row for row in ledger["courses"] if row["course_code"] == "MATH 010")
        self.assertEqual(found["status"], "found")
        self.assertEqual(found["course_key"], "dartmouth:cosc 1")
        self.assertEqual(found["materials"][0]["source_title_or_citation"], details["COSC 001"]["required_materials"].strip())
        self.assertEqual(found["materials"][0]["assigned_vs_suggested_wording"].split(";")[0],
                         "The source field is labeled Required Materials")
        self.assertEqual(empty["status"], "searched-no-public-material")
        self.assertIn("not evidence that the course uses no books", empty["status_note"])


if __name__ == "__main__":
    unittest.main()
