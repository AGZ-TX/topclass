import hashlib
import json
import lzma
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import mit_ocw_historical_materials as historical
import mit_online_subject_materials as subject


class MitOnlineAndHistoricalMaterialsTests(unittest.TestCase):
    def test_no_textbook_information_is_an_information_gap(self):
        block = {
            "heading": "21L.017 The Art of the Probable",
            "text": "No textbook information available",
            "term_icons": ["Fall"],
            "links": [],
        }
        row = subject.classify_entry(
            block,
            "https://student.mit.edu/catalog/m21La.html",
            "Fall 2026 Course 21L: Literature",
            "mit:d3e471c54175",
            {"course_record_id": "MIT:21L.017", "title": "The Art of the Probable"},
        )
        self.assertEqual(row["status"], "ambiguous")
        self.assertEqual(row["materials"], [])
        self.assertEqual(row["catalog_statements"][0]["statement_type"], "subject-listing textbook-info gap")
        self.assertNotIn("no textbook", row["catalog_statements"][0]["claim_scope"].casefold())

    def test_popup_table_preserves_table_roles_raw_isbn_and_format(self):
        html = """
        <h1>Textbooks for subject 15.269 (Fall 2026)</h1>
        <h2>Required Textbooks</h2>
        <table><tr><th>Author</th><th>Title</th><th>Edition/Publisher</th><th>ISBN Number</th></tr>
        <tr><td>Author One</td><td>Novel One</td><td>Publisher</td><td>9780000000001</td></tr></table>
        <h2>Unspecified Textbooks</h2>
        <table><tr><th>Author</th><th>Title</th><th>Edition/Publisher</th><th>ISBN Number</th></tr>
        <tr><td>Author Two</td><td>Ebk Novel Two</td><td>Vst</td><td>8220150035130</td></tr></table>
        """
        result = subject.parse_textbook_popup(
            "http://eduapps.mit.edu/textbook/books.html?Term=2027FA&Subject=15.269",
            {"http_status": 200, "body": html.encode("utf-8")},
            "mit:ddde37ed86ed", "15.269", "Leadership Stories",
        )
        self.assertEqual(result["status"], "found")
        self.assertEqual([item["assignment_role"] for item in result["items"]], ["Required", "Unspecified"])
        self.assertEqual(result["items"][1]["resource_type"], "e-book")
        self.assertEqual(result["items"][1]["isbn"], "8220150035130")
        self.assertEqual(result["items"][1]["course_key"], "mit:ddde37ed86ed")

    def test_saved_subject_ledger_matches_all_exact_catalog_keys_and_popup(self):
        folder = ROOT / "data/expansion/mit-cmu-materials-2026-27/mit-online-subject-listing-fall-2026"
        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        path = folder / "subject-listing-materials.json.xz"
        packed = path.read_bytes()
        self.assertEqual(hashlib.sha256(packed).hexdigest(), manifest["files"][0]["compressed_sha256"])
        payload = json.loads(lzma.decompress(packed))
        courses = payload["courses"]
        self.assertEqual(len(courses), 3168)
        self.assertEqual(len({row["course_key"] for row in courses}), 3168)
        self.assertEqual(manifest["summary"]["listing_page_count_attempted"], 48)
        self.assertEqual(manifest["summary"]["catalog_course_key_count"], 6004)
        self.assertEqual(manifest["summary"]["catalog_course_keys_without_fall_listing_match"], 2836)
        self.assertEqual(manifest["summary"]["no_textbook_info_statements"], 1110)
        self.assertEqual(manifest["summary"]["textbook_popup_requests_sent"], 0)
        course_15_269 = next(row for row in courses if row["course_key"] == "mit:ddde37ed86ed")
        self.assertEqual(course_15_269["status"], "found")
        self.assertEqual(len(course_15_269["materials"]), 7)
        self.assertEqual(sum(item["assignment_role"] == "Required" for item in course_15_269["materials"]), 3)
        self.assertEqual(sum(item["assignment_role"] == "Unspecified" for item in course_15_269["materials"]), 4)
        course_21l_017 = next(row for row in courses if row["course_key"] == "mit:d3e471c54175")
        self.assertEqual(course_21l_017["status"], "ambiguous")
        self.assertEqual(course_21l_017["materials"], [])
        self.assertTrue(any(s["statement_type"] == "subject-listing textbook-info gap"
                            for s in course_21l_017["catalog_statements"]))

    def test_historical_ocw_items_are_separate_from_current_adoptions(self):
        payload = historical.build_ledger()
        self.assertEqual(len(payload["courses"]), 1)
        course = payload["courses"][0]
        self.assertEqual(course["course_key"], "mit:d3e471c54175")
        self.assertEqual(course["source_term"], "Spring 2008")
        self.assertTrue(course["is_historical"])
        self.assertFalse(course["applies_to_2026_27_current_adoption"])
        self.assertEqual(len(course["materials"]), 44)
        self.assertEqual(sum(
            occurrence["assignment_role"].startswith("text to be purchased")
            for item in course["materials"] for occurrence in item["occurrences"]), 9)
        self.assertEqual(sum(
            occurrence["assignment_role"] == "optional reading"
            for item in course["materials"] for occurrence in item["occurrences"]), 3)
        self.assertTrue(all(item["recurrence_eligible"] for item in course["materials"]))
        self.assertTrue(any(source["source_url"] == historical.CURRENT_LISTING_URL
                            for source in course["sources_checked"]))

    def test_root_manifest_exposes_both_supplemental_ledgers(self):
        folder = ROOT / "data/expansion/mit-cmu-materials-2026-27"
        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        entries = {row["file"]: row for row in manifest["files"] if row.get("collection") == "materials"}
        for relative in (
            "mit-online-subject-listing-fall-2026/subject-listing-materials.json.xz",
            "mit-ocw-21l017-spring-2008/historical-materials.json.xz",
        ):
            self.assertIn(relative, entries)
            source = (folder / relative).read_bytes()
            self.assertEqual(hashlib.sha256(source).hexdigest(), entries[relative]["compressed_sha256"])
        history = next(row for row in manifest["supplemental_material_collections"]
                       if row["name"].startswith("MIT OpenCourseWare"))
        self.assertEqual(history["source_term"], "Spring 2008")
        self.assertFalse(history.get("applies_to_2026_27_current_adoption", False))


if __name__ == "__main__":
    unittest.main()
