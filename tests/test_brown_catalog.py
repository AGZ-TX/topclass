import json
import sys
import unittest
from pathlib import Path
from urllib.parse import unquote

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from brown_catalog import (
    BrownClient,
    canonical_course_key,
    group_offerings,
    materials_status,
    normalize_detail_evidence,
    parse_source_options,
)


class BrownCatalogTests(unittest.TestCase):
    def test_reads_subjects_and_any_term_from_official_search_page(self):
        subjects, terms = parse_source_options(
            '<select id="crit-subject"><option value="CSCI">Computer Science (CSCI)</option></select>'
            '<select id="crit-srcdb"><option value="999999">Any Term (2026-27)</option>'
            '<option value="202610">Fall 2026</option></select>'
        )
        self.assertEqual(subjects, {"CSCI": "Computer Science"})
        self.assertEqual(terms["202610"], "Fall 2026")

    def test_rejects_changed_or_missing_any_term_scope(self):
        with self.assertRaisesRegex(ValueError, "Any Term"):
            parse_source_options(
                '<select id="crit-subject"><option value="CSCI">CSCI</option></select>'
                '<select id="crit-srcdb"><option value="999999">Any Term (2025-26)</option></select>'
            )

    def test_course_identity_is_code_and_normalized_title(self):
        first = canonical_course_key("CSCI 0111", "Computing Foundations: Data")
        self.assertEqual(first, canonical_course_key("CSCI 0111", "  Computing Foundations:   Data "))
        self.assertNotEqual(first, canonical_course_key("CSCI 0150", "Computing Foundations: Data"))
        self.assertNotEqual(first, canonical_course_key("CSCI 0111", "Another title"))

    def test_groups_section_rows_by_course_and_term_without_losing_crns(self):
        subjects = {"CSCI": "Computer Science"}
        terms = {"202610": "Fall 2026", "202620": "Spring 2027", "999999": "Any Term (2026-27)"}
        rows = [
            {"code": "CSCI 0111", "title": "Computing Foundations: Data", "crn": "13666",
             "no": "S01", "srcdb": "202610", "key": "1", "isCancelled": "", "meetingTimes": "[]"},
            {"code": "CSCI 0111", "title": "Computing Foundations: Data", "crn": "15883",
             "no": "L01", "srcdb": "202610", "key": "2", "isCancelled": "0", "meetingTimes": "[]"},
            {"code": "CSCI 0111", "title": "Computing Foundations: Data", "crn": "24573",
             "no": "S01", "srcdb": "202620", "key": "3", "isCancelled": "1", "meetingTimes": "[]"},
        ]
        courses, details = group_offerings(rows, subjects, terms, "2026-09-27")
        self.assertEqual(len(courses), 1)
        self.assertEqual(len(details), 2)
        self.assertEqual([x["term_code"] for x in courses[0]["term_offerings"]], ["202610", "202620"])
        self.assertEqual({s["crn"] for s in courses[0]["term_offerings"][0]["sections"]}, {"13666", "15883"})
        self.assertFalse(courses[0]["term_offerings"][0]["sections"][1]["cancelled"])
        self.assertTrue(courses[0]["term_offerings"][1]["sections"][0]["cancelled"])

    def test_actual_material_excerpt_is_recorded_without_inventing_assignment_status(self):
        detail = {
            "code": "CSCI 0111",
            "title": "Computing Foundations: Data",
            "description": "<p>Course description.</p>",
            "resources_materials_html": '<p><a href="https://example.edu/reading">Reading list</a>: Suggested: Data Feminism by D’Ignazio and Klein.</p>',
            "resources_syllabus_html": "",
            "bookstore_button": "",
            "varyFields": {},
        }
        evidence, normalized = normalize_detail_evidence("brown:CSCI 0111:abc", "202610", ["13666"], detail,
                                                         "2026-09-27")
        self.assertIn("Data Feminism", evidence["materials_field_excerpt"])
        self.assertEqual(normalized["materials"][0]["assigned_vs_suggested_wording"], ["Suggested"])
        self.assertEqual(materials_status([evidence], normalized["materials"]), "found")

    def test_empty_material_field_with_a_login_syllabus_is_access_limited(self):
        detail = {
            "code": "HIST 2982C",
            "title": "Women and the History of Sexuality",
            "description": "Course description.",
            "resources_materials_html": "",
            "resources_syllabus_html": '<a href="#" data-action="login,fetch-syllabus">Class Syllabus</a>',
            "bookstore_button": '<a href="https://www.shopbrown.com/#adoption-search-adapter?crn=14841&tc=202610&schid=1">Purchase Books</a>',
            "varyFields": {},
        }
        evidence, normalized = normalize_detail_evidence("brown:HIST 2982C:abc", "202610", ["14841"], detail,
                                                         "2026-09-27")
        self.assertEqual(evidence["syllabus_link"]["access"], "Brown login required by the site action")
        self.assertEqual(materials_status([evidence], normalized["materials"]), "source-access-limited")

    def test_section_resource_variation_is_ambiguous_not_a_no_material_finding(self):
        status = materials_status([{"detail_status": "ok", "resource_fields_vary": ["resources_syllabus_html"]}], [])
        self.assertEqual(status, "ambiguous")
        self.assertEqual(materials_status([{"detail_status": "ok", "section_crns": ["1", "2"]}], []), "ambiguous")
        self.assertEqual(materials_status([], []), "not-researched")
        self.assertEqual(materials_status([{"detail_status": "ok"}], []), "searched-no-public-material")

    def test_api_uses_browns_url_encoded_json_request_contract(self):
        class Response:
            def __enter__(self):
                return self
            def __exit__(self, *_):
                return False
            def read(self, _limit):
                return b'{"ok":true}'

        captured = {}
        def opener(request, timeout):
            captured["url"] = request.full_url
            captured["body"] = request.data.decode("ascii")
            captured["headers"] = dict(request.header_items())
            return Response()

        payload = {"other": {"srcdb": "999999"}, "criteria": []}
        response = BrownClient(opener=opener).api("search", payload)
        self.assertEqual(response, {"ok": True})
        self.assertIn("route=search", captured["url"])
        self.assertEqual(json.loads(unquote(captured["body"])), payload)
        self.assertEqual(captured["headers"]["X-requested-with"], "XMLHttpRequest")


if __name__ == "__main__":
    unittest.main()
