import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import columbia_catalog


class ColumbiaCatalogTests(unittest.TestCase):
    def test_dual_letter_division_prefix_and_current_term_parse(self):
        page = {
            "url": "https://bulletin.columbia.edu/columbia-engineering/academic-departments-programs/biomedical-engineering/",
            "department": "Biomedical Engineering",
        }
        block = {
            "title": "BINF\u00a0GU4001\u00a0Introduction to Computational Biomedicine and Health. 3.00 points .",
            "description": "A test course description.",
            "all_text": "BINF GU4001 Fall\u00a02026: BINF GU4001 Course Number 001/12345",
        }
        row = columbia_catalog.parse_course_block(block, page, "2026-09-27")
        self.assertEqual(row["code"], "BINF GU4001")
        self.assertEqual(row["title"], "Introduction to Computational Biomedicine and Health")
        self.assertEqual(row["credits"]["catalog_points"], "3.00")
        self.assertEqual(row["term_offerings"], ["Fall 2026"])
        self.assertEqual(row["parse_status"], "parsed")

    def test_exact_course_duplicates_merge_urls_and_term_rows(self):
        blocks = [{
            "title": "COMS\u00a0W1001\u00a0INTRO TO INFORMATION SCIENCE. 3.00 points .",
            "description": "Intro to information science.",
            "all_text": f"Fall\u00a0{term}: section",
        } for term in ("2026", "2027")]
        pages = [
            {"url": f"https://bulletin.columbia.edu/department-{i}/", "department": f"Department {i}",
             "blocks": [block]}
            for i, block in enumerate(blocks, 1)
        ]
        payload, manifest = columbia_catalog.import_pages(pages, "2026-09-27")
        self.assertEqual(manifest["source_course_blocks"], 2)
        self.assertEqual(manifest["deduplicated_course_records"], 1)
        row = payload["courses"][0]
        self.assertEqual(row["source_urls"], [p["url"] for p in pages])
        self.assertEqual(row["term_offerings"], ["Fall 2026", "Fall 2027"])
        self.assertEqual(len(row["departments"]), 2)

    def test_missing_term_row_is_not_labeled_not_offered(self):
        page = {"url": "https://bulletin.columbia.edu/department/", "department": "Test"}
        block = {
            "title": "COMS W9999 TEST COURSE. 3.00 points .",
            "description": "A test description.",
            "all_text": "Course details with no current schedule row.",
        }
        row = columbia_catalog.parse_course_block(block, page, "2026-09-27")
        self.assertEqual(row["offering_status"], "no-2026-27-term-row-observed")
        self.assertIn("not evidence that the course is not offered", row["offering_status_note"])


if __name__ == "__main__":
    unittest.main()
