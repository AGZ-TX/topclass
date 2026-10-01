import json
import hashlib
import lzma
import unittest
from pathlib import Path

from scripts.brown_additional_terms_materials import (
    API_URL,
    BOOKSTORE_URL,
    OPTIONS_PATH,
    PUBLIC_MATERIALS_PATH,
    ROOT,
    build_ledger,
)


class BrownAdditionalTermsMaterialsTests(unittest.TestCase):
    def test_supplement_covers_every_winter_and_spring_course_without_no_material_claims(self):
        inventory = json.loads(lzma.decompress(
            (ROOT / "data/expansion/brown-cab-2026-27/brown-courses.json.xz").read_bytes()
        ).decode("utf-8"))
        evidence = json.loads(OPTIONS_PATH.read_text(encoding="utf-8"))
        rows, summary = build_ledger(inventory, evidence)

        expected = {}
        for course in inventory["courses"]:
            terms = {str(offering.get("term_code")) for offering in course.get("term_offerings", [])}
            if terms & {"202615", "202620"}:
                expected[course["course_key"]] = terms & {"202615", "202620"}

        self.assertEqual({row["course_key"] for row in rows}, set(expected))
        self.assertEqual(len(rows), 1446)
        self.assertEqual(summary["course_term_rows_by_term"], {"202615": 14, "202620": 1435})
        self.assertEqual(summary["section_rows_by_term"], {"202615": 14, "202620": 5001})
        self.assertEqual(summary["named_material_links_added"], 0)
        for row in rows:
            self.assertEqual(row["status"], "source-access-limited")
            self.assertEqual(
                {check["term_code"] for check in row["term_checks"]}, expected[row["course_key"]]
            )
            for check in row["term_checks"]:
                self.assertEqual(check["status"], "source-access-limited")
                self.assertFalse(check["actual_materials_search_performed"])
                self.assertEqual(check["materials"], [])
                self.assertIn("does not mean the course has no books", check["gap"])
                self.assertEqual(check["checked_source"]["source_url"], BOOKSTORE_URL)
                self.assertEqual(check["checked_source"]["source_api_url"], API_URL)

    def test_saved_term_options_are_only_fall_and_not_a_material_search(self):
        evidence = json.loads(OPTIONS_PATH.read_text(encoding="utf-8"))
        names = [option["name"] for option in evidence["observed_options"]]
        self.assertEqual(names, ["2026 Fall Brown"])
        self.assertEqual(evidence["request_params"]["school"], "1")
        self.assertEqual(evidence["request_params"]["term"], "")
        self.assertIn("not a search result", evidence["scope_note"])

    def test_public_current_course_pages_have_cited_materials_and_explicit_gaps(self):
        public = json.loads(PUBLIC_MATERIALS_PATH.read_text(encoding="utf-8"))
        rows = public["materials"]
        by_code = {row["course_code"]: row for row in rows}
        all_materials = [material for row in rows for material in row["materials"]]
        books = [material for material in all_materials if material["is_book"]]

        self.assertEqual(len(rows), 10)
        self.assertEqual(public["summary"]["public_material_records"], 66)
        self.assertEqual(len(all_materials), 66)
        self.assertEqual(len(books), 6)
        self.assertEqual(len({material["recurrence_key"] for material in books}), 5)
        self.assertEqual(len({material["course_key"] for material in books}), 6)
        probability_book = next(material for material in books
                                if material["course_key"] == by_code["CSCI 1550"]["course_key"])
        self.assertEqual(probability_book["isbn"], "110715488X")
        self.assertIn("/dp/110715488X", probability_book["isbn_source_url"])
        self.assertEqual(sum(material["assignment_role"].startswith("Scheduled reading")
                             for material in all_materials), 22)
        self.assertEqual(sum(material["assignment_role"] == "Suplemental reading"
                             for material in all_materials), 26)

        dcic_rows = [material for material in books if material["exact_source_title_or_citation"]
                     == "A Data-Centric Introduction to Computing"]
        self.assertEqual({material["course_key"] for material in dcic_rows},
                         {"brown:CSCI 0111E:f948e461cd", "brown:CSCI 0190:d356d056c8"})
        self.assertEqual(by_code["CSCI 2952C"]["textbook_statement"], "Textbook: None")
        self.assertEqual(by_code["CSCI 2952C"]["textbook_status"], "searched-no-book-evidence")
        self.assertEqual(sum(material["course_key"] == by_code["CSCI 2952C"]["course_key"]
                             for material in all_materials), 48)

        kit = next(material for material in by_code["CSCI 1951R"]["materials"]
                   if material["resource_type"] == "equipment")
        self.assertFalse(kit["is_book"])
        self.assertIn("Course-provided", kit["assignment_role"])
        self.assertEqual(by_code["CSCI 1800"]["status"], "source-access-limited")
        self.assertEqual(by_code["CSCI 1800"]["term_code"], "202620")
        self.assertEqual(by_code["CSCI 1360"]["status"], "searched-no-book-evidence")

        for row in rows:
            for material in row["materials"]:
                self.assertEqual(material["course_key"], row["course_key"])
                self.assertEqual(material["term_code"], row["term_code"])
                self.assertEqual(material["checked_on"], "2026-09-28")
                self.assertTrue(material["source_url"])
                self.assertTrue(material["evidence_excerpt"])
                self.assertTrue(material["evidence_location"])
                self.assertIn("item_type", material)

    def test_manifest_hashes_the_separate_public_materials_file(self):
        manifest = json.loads((ROOT / "data/expansion/brown-additional-terms-materials-2026-27/manifest.json")
                              .read_text(encoding="utf-8"))
        public_entry = next(entry for entry in manifest["files"]
                            if entry["file"] == PUBLIC_MATERIALS_PATH.name)
        self.assertEqual(public_entry["sha256"], hashlib.sha256(PUBLIC_MATERIALS_PATH.read_bytes()).hexdigest())
        self.assertEqual(public_entry["material_records"], 66)
        self.assertEqual(manifest["public_course_materials_summary"]["named_book_course_links"], 6)
        self.assertEqual(manifest["public_course_materials_summary"]["unique_named_books_by_recurrence_key"], 5)


if __name__ == "__main__":
    unittest.main()
